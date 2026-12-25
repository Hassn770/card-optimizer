"""The FastAPI application.

Run from the project root:
    uvicorn backend.main:app --reload

Then open http://127.0.0.1:8000/docs to try every endpoint in the browser.

This file is deliberately thin. It reads from the database, converts rows into
the plain objects the engine expects, calls the Day 5 search and the Day 6
recommendation function, and shapes the answer. No business rule lives here.
"""

import hmac
import json
import logging
import os
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Mapping, Optional

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.exception_handlers import http_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload
from starlette.exceptions import HTTPException as StarletteHTTPException

from backend import account_api, accounts, pages
from backend.body_limit import BodyLimit
from backend.card_facts import is_stale, oldest_verified
from backend.catalog import Catalog, get_catalog
from backend.corrections import record_correction
from backend.database import PROJECT_ROOT, SessionLocal
from backend.deps import client_ip, get_session, get_today
from backend.headers import SecurityHeaders
from backend.models import (
    Bank,
    Card,
    CashbackRule,
    Category,
    Merchant,
    Offer,
    PointProgram,
    UsageCount,
)
from backend.recommend import (
    CardInfo,
    ChoiceInfo,
    MerchantInfo,
    OfferInfo,
    ProgramInfo,
    RuleInfo,
    arranged,
    recommend,
)
from backend.rate_limit import RateLimiter
from backend.savings import purchase_saving
from backend.schemas import (
    AdminBankOut,
    Id,
    OfferIn,
    OfferOut,
    OfferStatusIn,
    StaleCardOut,
    ExtractedOfferOut,
    ExtractRequest,
    UsageIn,
    UsageOut,
    CorrectionRequest,
    CorrectionResponse,
    ErrorOut,
    MerchantOut,
    MerchantSearchResult,
    RecommendationOut,
    RecommendationRequest,
    RecommendationResponse,
)
from backend.offer_agent import AgentUnavailable, extract_offers
from backend.search import search_merchants
from rapidfuzz import fuzz

log = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """On every start, throw away yesterday's sign-in codes. The free server
    starts several times a day, so nothing else has to remember to do it."""
    try:
        with SessionLocal() as session:
            accounts.forget_old(session, datetime.now(timezone.utc))
    except SQLAlchemyError:  # the site still works; the health check will tell
        log.exception("could not delete old sign-in codes")
    yield


app = FastAPI(
    title="Card Optimizer API",
    description="Which of the cards you own should you use at this merchant?",
    version="0.1.0",
    lifespan=lifespan,
)
app.include_router(account_api.router)
app.include_router(pages.router)
app.add_exception_handler(accounts.AccountError, account_api.account_error)
app.add_middleware(BodyLimit)
app.add_middleware(SecurityHeaders)


def is_for_a_person(request: Request) -> bool:
    """Someone opening an address, as opposed to a script asking the API."""
    return not request.url.path.startswith("/api/") and "text/html" in request.headers.get("accept", "")


@app.exception_handler(StarletteHTTPException)
async def no_such_page(request: Request, error: StarletteHTTPException):
    if error.status_code == 404 and is_for_a_person(request):
        return pages.not_found(request)
    return await http_exception_handler(request, error)


@app.exception_handler(SQLAlchemyError)
async def database_does_not_answer(request: Request, error: SQLAlchemyError):
    log.error("database error on %s", request.url.path, exc_info=error)
    if is_for_a_person(request):
        return pages.not_working(request)
    return JSONResponse(status_code=503, content={"detail": "الموقع لا يعمل الآن. حاول مرة أخرى بعد قليل."})


# At most 10 corrections per IP address per hour. See rate_limit.py for what
# this does and does not protect against.
correction_limiter = RateLimiter(max_events=10, window_seconds=3600)


def load_cards_or_404(session: Session, card_ids: list[int]) -> list[Card]:
    """The requested cards with their rules, or a 404 naming the missing ids."""
    wanted_ids = list(dict.fromkeys(card_ids))  # drop duplicates, keep order
    cards = session.scalars(
        select(Card)
        .where(Card.id.in_(wanted_ids))
        .options(
            selectinload(Card.cashback_rules),
            selectinload(Card.exclusions),
            selectinload(Card.spending_limits),
            selectinload(Card.fees),
            selectinload(Card.bank),
            selectinload(Card.point_program),
        )
    ).all()
    missing = sorted(set(wanted_ids) - {card.id for card in cards})
    if missing:
        raise HTTPException(
            status_code=404,
            detail="بطاقات غير موجودة: " + "، ".join(str(card_id) for card_id in missing),
        )
    return sorted(cards, key=lambda card: card.id)


# ---------------------------------------------------------------------------
# Validation errors in Arabic
# ---------------------------------------------------------------------------

_FIELD_NAMES_AR = {
    "amount_sar": "المبلغ",
    "card_ids": "البطاقات",
    "merchant_id": "التاجر",
    "spent_this_month": "الصرف هذا الشهر",
    "q": "نص البحث",
    "limit": "عدد النتائج",
    "category_code": "الفئة",
    "device_id": "معرّف الجهاز",
    "monthly_spending": "الصرف الشهري",
    "credit_limit_sar": "الحد الائتماني",
    "chosen_rates": "نسب الفئات",
}

_ERROR_MESSAGES_AR = {
    "missing": "حقل مطلوب",
    "greater_than": "يجب أن يكون أكبر من {gt}",
    "greater_than_equal": "يجب ألا يقل عن {ge}",
    "less_than_equal": "يجب ألا يزيد على {le}",
    "too_short": "يجب أن يحتوي على عنصر واحد على الأقل",
    "too_long": "عدد العناصر أكثر من المسموح",
    "string_too_short": "النص أقصر من المطلوب",
    "string_too_long": "النص أطول من المسموح",
    "decimal_parsing": "يجب أن يكون رقماً",
    "decimal_type": "يجب أن يكون رقماً",
    "int_parsing": "يجب أن يكون رقماً صحيحاً",
    "int_type": "يجب أن يكون رقماً صحيحاً",
    "list_type": "يجب أن يكون قائمة",
    "dict_type": "يجب أن يكون كائناً",
    "json_invalid": "صيغة JSON غير صحيحة",
}


@app.exception_handler(RequestValidationError)
async def validation_error_in_arabic(request: Request, error: RequestValidationError):
    """Turn Pydantic's English errors into one Arabic sentence per field.

    Status 422 means: the request arrived and was understood, but its content
    breaks the rules.
    """
    errors = []
    for item in error.errors():
        # loc looks like ("body", "amount_sar"); the first part is where it came from.
        path = [str(part) for part in item["loc"][1:]]
        if item["type"] == "json_invalid":
            path = []  # its "location" is a character position, not a field
        field = path[0] if path else ""
        template = _ERROR_MESSAGES_AR.get(item["type"], "قيمة غير صحيحة")
        try:
            message = template.format(**item.get("ctx", {}))
        except (KeyError, IndexError):
            message = template
        errors.append(
            {
                "field": ".".join(path),
                "message": f"{_FIELD_NAMES_AR.get(field, field)}: {message}".strip(": "),
            }
        )
    detail = "البيانات المرسلة غير صحيحة: " + "؛ ".join(e["message"] for e in errors)
    return JSONResponse(status_code=422, content={"detail": detail, "errors": errors})


# ---------------------------------------------------------------------------
# Converting database rows into the engine's plain objects
# ---------------------------------------------------------------------------


def to_merchant_out(merchant: Merchant) -> MerchantOut:
    return MerchantOut(
        id=merchant.id,
        name_ar=merchant.name_ar,
        name_en=merchant.name_en,
        category_code=merchant.category.code,
        category_name_ar=merchant.category.name_ar,
        classification_source=merchant.classification_source,
        is_estimated=merchant.classification_source == "estimated",
    )


def to_merchant_info(merchant: Merchant) -> MerchantInfo:
    return MerchantInfo(
        id=merchant.id,
        category=merchant.category.code,
        mcc=merchant.mcc,
        classification_source=merchant.classification_source,
        name=merchant.name_en,
    )


def engine_merchant(
    merchant: Optional[Merchant], category_code: Optional[str], is_international: bool
) -> Optional[MerchantInfo]:
    """The merchant as the engine sees it for this purchase.

    A foreign purchase earns each card's international rate whatever the
    shop sells, so its category becomes "international". Its MCC is kept, so
    an excluded MCC (cash, government) stays excluded abroad too.
    """
    if merchant is None:
        # Not in our list: the person may say what it sells.
        category = "international" if is_international else category_code
        if category is None:
            return None
        return MerchantInfo(id=0, category=category, mcc=None, classification_source="official")
    info = to_merchant_info(merchant)
    if not is_international:
        return info
    return replace(info, category="international", classification_source="official")


def to_rule_info(rule: CashbackRule, category_codes: dict[int, str], day: date) -> RuleInfo:
    tiers = json.loads(rule.tiers_json) if rule.tiers_json else []
    merchants = json.loads(rule.merchants_json) if rule.merchants_json else []
    rate, points = rule.rate_on(day)
    return RuleInfo(
        category=category_codes[rule.category_id] if rule.category_id else None,
        rate_percent=rate,
        monthly_cap_sar=rule.monthly_cap_sar,
        per_transaction_cap_sar=rule.per_transaction_cap_sar,
        min_transaction_sar=rule.min_transaction_sar,
        cap_group=rule.cap_group,
        tiers=tuple(tuple(Decimal(value) for value in tier) for tier in tiers),
        merchants=frozenset(name.strip().lower() for name in merchants),
        points_per_sar=points,
    )


def to_program_info(program: PointProgram) -> ProgramInfo:
    return ProgramInfo(
        name_ar=program.name_ar,
        name_en=program.name_en,
        unit=program.unit,
        value_sar=program.value_sar,
        is_estimate=program.basis == "estimate",
    )


def to_choice_info(text: Optional[str]) -> Optional[ChoiceInfo]:
    choice = json.loads(text or "null")
    return choice and ChoiceInfo(
        rates=tuple(Decimal(str(rate)) for rate in choice["rates"]),
        categories=tuple(choice["categories"]),
    )


def to_card_info(card: Card, category_codes: dict[int, str], day: date) -> CardInfo:
    """The card as it is on that day: a bank may have announced a new rate."""
    return CardInfo(
        id=card.id,
        name=card.name_ar,
        rules=[to_rule_info(rule, category_codes, day) for rule in card.cashback_rules],
        total_monthly_cap_sar=card.total_monthly_cap_sar,
        total_cap_tiers=tuple(
            (Decimal(minimum), Decimal(cap))
            for minimum, cap in json.loads(card.total_cap_tiers_json or "[]")
        ),
        excluded_mccs=frozenset(e.mcc for e in card.exclusions if e.mcc),
        excluded_categories=frozenset(
            category_codes[e.category_id] for e in card.exclusions if e.category_id
        ),
        reward_type=card.reward_type or "cashback",
        program=to_program_info(card.point_program) if card.point_program else None,
        foreign_fee_percent=sum(
            (fee.charged for fee in card.fees
             if fee.fee_type == "foreign_transaction" and fee.unit == "percent"),
            Decimal("0"),
        ),
        stops_at_limit=json.loads(card.credit_limit_rule_json or "{}").get("applies_to"),
        choice=to_choice_info(card.choice_json),
        min_monthly_spend_sar=max(
            (
                limit.amount_sar
                for limit in card.spending_limits
                if limit.limit_type == "min_monthly_spend"
            ),
            default=None,
        ),
    )


def owner_rates(card: CardInfo, sent: Mapping[str, Decimal]) -> dict[str, Decimal]:
    """The rates the owner set on a card that lets them choose. What the card
    does not offer is dropped, so the answer never promises more than it pays."""
    if card.choice is None:
        return {}
    left, rates = list(card.choice.rates), {}
    for category, rate in sent.items():
        if category in card.choice.categories and rate in left:
            left.remove(rate)
            rates[category] = rate
    return rates


def to_offer_info(offer: Offer) -> OfferInfo:
    return OfferInfo(
        id=offer.id,
        title=offer.title_ar,
        merchant_id=offer.merchant_id,
        card_ids=frozenset(card.id for card in offer.cards),
        discount_percent=offer.discount_percent,
        start_date=offer.start_date,
        end_date=offer.end_date,
        stacks_with_cashback=offer.stacks_with_cashback,
        max_discount_sar=offer.max_discount_sar,
        min_spend_sar=offer.min_spend_sar,
        promo_code=offer.promo_code,
        status=offer.status,
    )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@app.get("/api/health", summary="Is the app up and can it reach the database?")
def health(session: Session = Depends(get_session)):
    """The hosting platform calls this to decide whether the app is alive."""
    session.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.get("/api/catalog", summary="Every card, for comparing them in the browser")
def catalog(
    request: Request,
    v: str = Query(default="", max_length=40, description="The version a page was made with."),
    catalog: Catalog = Depends(get_catalog),
):
    """See backend/catalog.py for what is in it."""
    headers = {
        "ETag": f'"{catalog.tag}"',
        # The pages ask for the version they were made with. That one never
        # changes, so a browser keeps it and never asks again.
        "Cache-Control": "public, max-age=31536000, immutable" if v == catalog.tag else "no-cache",
    }
    if headers["ETag"] in request.headers.get("if-none-match", ""):
        return Response(status_code=304, headers=headers)
    return Response(catalog.content, media_type="application/json", headers=headers)


# Events counted by /api/usage and by the endpoints themselves.
PAGE_EVENTS = {
    "home", "get-card", "offers", "compare", "pay", "my-cards", "cards", "card", "points",
    "account", "about", "privacy",
}


def count_usage(session: Session, event: str, today: date) -> None:
    """Add one to today's counter for this event. Never fails the request."""
    try:
        row = session.scalar(
            select(UsageCount).where(UsageCount.day == today, UsageCount.event == event)
        )
        if row is None:
            session.add(UsageCount(day=today, event=event, count=1))
        else:
            row.count += 1
        session.commit()
    except Exception:  # a counter must never break the page
        session.rollback()


@app.get(
    "/api/merchants/search",
    response_model=list[MerchantSearchResult],
    summary="Search merchants by name",
)
def search(
    q: str = Query(min_length=1, max_length=100, description="Arabic or English, typos tolerated."),
    limit: int = Query(default=5, ge=1, le=20),
    session: Session = Depends(get_session),
):
    """Best matches first. An empty list means nothing matched; that is not an error."""
    merchants = session.scalars(
        select(Merchant).options(selectinload(Merchant.category))
    ).all()
    return [
        MerchantSearchResult(**to_merchant_out(result.merchant).model_dump(), score=result.score)
        for result in search_merchants(q, merchants, limit=limit)
    ]


@app.post(
    "/api/recommendations",
    response_model=RecommendationResponse,
    summary="Rank the user's cards for one purchase",
    responses={404: {"model": ErrorOut}, 422: {"model": ErrorOut}},
)
def create_recommendation(
    body: RecommendationRequest,
    session: Session = Depends(get_session),
    today: date = Depends(get_today),
):
    """POST, not GET: the request carries a body (the user's cards and
    spending), and that does not belong in a URL."""
    count_usage(session, "recommendation", today)
    categories = session.scalars(select(Category)).all()
    category_codes = {category.id: category.code for category in categories}

    # --- merchant (optional) ---
    merchant: Optional[Merchant] = None
    if body.merchant_id is not None:
        merchant = session.get(Merchant, body.merchant_id)
        if merchant is None:
            raise HTTPException(status_code=404, detail="التاجر غير موجود")

    cards = load_cards_or_404(session, body.card_ids)

    known_codes = set(category_codes.values())
    if body.category_code is not None and body.category_code not in known_codes:
        raise HTTPException(status_code=422, detail=f"فئة غير معروفة: {body.category_code}")

    # --- spending already made this month ---
    for card_id, by_category in body.spent_this_month.items():
        for code, amount in by_category.items():
            if code not in known_codes:
                raise HTTPException(status_code=422, detail=f"فئة غير معروفة: {code}")
            if amount < 0:
                raise HTTPException(
                    status_code=422, detail="الصرف هذا الشهر لا يمكن أن يكون سالباً"
                )

    # --- offers for this merchant ---
    offers: list[Offer] = []
    if merchant is not None:
        offers = session.scalars(
            select(Offer)
            .where(Offer.merchant_id == merchant.id, Offer.status == "approved")
            .options(selectinload(Offer.cards))
        ).all()

    # --- the engine ---
    known_merchant = engine_merchant(merchant, body.category_code, body.is_international)
    infos = [to_card_info(card, category_codes, today) for card in cards]
    results = recommend(
        merchant=known_merchant,
        amount_sar=body.amount_sar,
        cards=[
            arranged(info, owner_rates(info, body.chosen_rates.get(info.id, {}))) for info in infos
        ],
        offers=[to_offer_info(offer) for offer in offers],
        spent_this_month=body.spent_this_month,
        today=today,
        credit_limit_sar=body.credit_limit_sar,
    )

    cards_by_id = {card.id: card for card in cards}
    offer_titles = {offer.id: offer.title_ar for offer in offers}
    return RecommendationResponse(
        merchant=to_merchant_out(merchant) if merchant else None,
        amount_sar=body.amount_sar,
        saving_vs_other_cards_sar=purchase_saving(results),
        # Abroad the category does not matter, so a guessed one is no risk.
        is_estimated=known_merchant is None
        or known_merchant.classification_source == "estimated",
        is_international=body.is_international,
        results=[
            RecommendationOut(
                card_id=result.card_id,
                card_name_ar=cards_by_id[result.card_id].name_ar,
                card_name_en=cards_by_id[result.card_id].name_en,
                bank_name_ar=cards_by_id[result.card_id].bank.name_ar,
                bank_code=cards_by_id[result.card_id].bank.code,
                image=cards_by_id[result.card_id].image,
                amount_returned_sar=result.amount_returned_sar,
                cashback_sar=result.cashback_sar,
                discount_sar=result.discount_sar,
                reason=result.reason,
                reason_en=result.reason_en,
                applied_rule=result.applied_rule,
                applied_offer_id=result.applied_offer_id,
                offer_title=offer_titles.get(result.applied_offer_id),
                offer_end_date=result.offer_end_date,
                promo_code=result.promo_code,
                conditions=list(result.conditions),
                conditions_en=list(result.conditions_en),
                points_earned=result.points_earned,
                program=cards_by_id[result.card_id].point_program,
            )
            for result in results
        ],
    )


@app.post(
    "/api/merchants/{merchant_id}/corrections",
    response_model=CorrectionResponse,
    summary="Report the category your bank statement showed",
    responses={404: {"model": ErrorOut}, 422: {"model": ErrorOut}, 429: {"model": ErrorOut}},
)
def create_correction(
    merchant_id: Id,
    body: CorrectionRequest,
    request: Request,
    session: Session = Depends(get_session),
    today: date = Depends(get_today),
):
    """One vote per device per merchant; a repeat vote replaces the earlier one.

    Votes never change the merchant: a person reviews them with
    python -m backend.review_corrections.
    """
    if not correction_limiter.allow(client_ip(request)):
        # 429 = Too Many Requests
        raise HTTPException(
            status_code=429,
            detail="أرسلت تصحيحات كثيرة خلال وقت قصير. حاول مرة أخرى بعد ساعة.",
        )

    merchant = session.get(Merchant, merchant_id)
    if merchant is None:
        raise HTTPException(status_code=404, detail="التاجر غير موجود")
    category = session.scalar(select(Category).where(Category.code == body.category_code))
    if category is None:
        raise HTTPException(status_code=422, detail=f"فئة غير معروفة: {body.category_code}")

    result = record_correction(session, merchant, category.id, body.device_id)
    count_usage(session, "correction", today)

    message = "شكراً لك. سجّلنا تصحيحك، وسنراجعه قبل تغيير تصنيف التاجر."
    return CorrectionResponse(
        merchant=to_merchant_out(result.merchant),
        message=message,
        votes_for_category=result.votes_for_category,
        votes_needed=result.votes_needed,
        became_confirmed=result.became_confirmed,
    )


# ---------------------------------------------------------------------------
# Offers
#
# Offers reach the site only through the admin page: a person pastes the
# bank's offer text, fills the form from it with the offer's official URL, and
# approves it. Only approved offers are shown or used by the engine. The admin
# password lives in the ADMIN_PASSWORD environment variable; without it the
# admin endpoints are switched off.
# ---------------------------------------------------------------------------

ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")
admin_failure_limiter = RateLimiter(max_events=10, window_seconds=900)


def offer_out(offer: Offer) -> OfferOut:
    return OfferOut(
        id=offer.id,
        title_ar=offer.title_ar,
        bank_name_ar=offer.bank.name_ar,
        bank_code=offer.bank.code,
        merchant_id=offer.merchant_id,
        merchant_name_ar=offer.merchant.name_ar,
        discount_percent=offer.discount_percent,
        max_discount_sar=offer.max_discount_sar,
        min_spend_sar=offer.min_spend_sar,
        start_date=offer.start_date,
        end_date=offer.end_date,
        promo_code=offer.promo_code,
        stacks_with_cashback=offer.stacks_with_cashback,
        status=offer.status,
        card_ids=sorted(card.id for card in offer.cards),
        source_url=offer.source_url,
        verified_at=offer.verified_at,
    )


def _offer_query():
    return select(Offer).options(
        selectinload(Offer.cards), selectinload(Offer.bank), selectinload(Offer.merchant)
    )


def require_admin(request: Request) -> None:
    if not ADMIN_PASSWORD:
        raise HTTPException(status_code=503, detail="صفحة الإدارة غير مفعّلة على هذا الخادم.")
    ip = client_ip(request)
    given = request.headers.get("x-admin-password", "")
    if hmac.compare_digest(given.encode("utf-8"), ADMIN_PASSWORD.encode("utf-8")):
        return
    if not admin_failure_limiter.allow(ip):
        raise HTTPException(status_code=429, detail="محاولات كثيرة. حاول بعد ربع ساعة.")
    raise HTTPException(status_code=401, detail="كلمة المرور غير صحيحة.")


@app.get("/api/admin/offers", response_model=list[OfferOut], summary="All offers, newest first")
def admin_list_offers(request: Request, session: Session = Depends(get_session)):
    require_admin(request)
    offers = session.scalars(_offer_query().order_by(Offer.id.desc())).all()
    return [offer_out(offer) for offer in offers]


@app.get("/api/admin/banks", response_model=list[AdminBankOut], summary="Whose offer, for which cards?")
def admin_list_banks(request: Request, session: Session = Depends(get_session)):
    """What the form for a new offer chooses from."""
    require_admin(request)
    return session.scalars(
        select(Bank).where(Bank.cards.any()).options(selectinload(Bank.cards)).order_by(Bank.name_ar)
    ).all()


@app.post("/api/usage", status_code=204, summary="Count one page view (no personal data)")
def record_page_view(
    body: UsageIn, session: Session = Depends(get_session), today: date = Depends(get_today)
):
    if body.page in PAGE_EVENTS:
        count_usage(session, "view:" + body.page, today)


@app.get("/api/admin/usage", response_model=list[UsageOut], summary="Daily counters")
def admin_usage(request: Request, session: Session = Depends(get_session)):
    require_admin(request)
    rows = session.scalars(select(UsageCount).order_by(UsageCount.day.desc(), UsageCount.event)).all()
    return [UsageOut(day=row.day, event=row.event, count=row.count) for row in rows]


@app.get("/api/admin/stale-cards", response_model=list[StaleCardOut], summary="Cards to re-check")
def admin_stale_cards(
    request: Request, session: Session = Depends(get_session), today: date = Depends(get_today)
):
    """Cards whose oldest fact was verified more than 60 days ago, oldest first."""
    require_admin(request)
    cards = session.scalars(
        select(Card).options(
            selectinload(Card.bank),
            selectinload(Card.cashback_rules),
            selectinload(Card.fees),
            selectinload(Card.spending_limits),
            selectinload(Card.exclusions),
        )
    ).all()
    stale = [card for card in cards if is_stale(card, today)]
    stale.sort(key=oldest_verified)
    return [
        StaleCardOut(
            id=card.id, name_ar=card.name_ar, bank_name_ar=card.bank.name_ar,
            oldest_verified_at=oldest_verified(card), source_url=card.source_url,
        )
        for card in stale
    ]


@app.post(
    "/api/admin/offers/extract",
    response_model=list[ExtractedOfferOut],
    summary="Read pasted offer text with the agent; saves nothing",
)
def admin_extract_offers(
    body: ExtractRequest,
    request: Request,
    session: Session = Depends(get_session),
    today: date = Depends(get_today),
):
    require_admin(request)
    bank = session.scalar(select(Bank).where(Bank.id == body.bank_id).options(selectinload(Bank.cards)))
    if bank is None:
        raise HTTPException(status_code=404, detail="البنك غير موجود.")
    try:
        extraction = extract_offers(body.text, bank.name_en, today)
    except AgentUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error))

    merchants = session.scalars(select(Merchant).options(selectinload(Merchant.category))).all()
    results = []
    for offer in extraction.offers:
        # Suggestions only: the admin picks the merchant and cards in the form.
        merchant_id = None
        if offer.merchant_name:
            found = search_merchants(offer.merchant_name, merchants, limit=1)
            merchant_id = found[0].merchant.id if found else None
        card_ids = sorted({
            card.id
            for name in offer.card_names
            for card in bank.cards
            if fuzz.token_set_ratio(name.lower(), (card.name_en + " " + card.name_ar).lower()) >= 80
        })
        results.append(ExtractedOfferOut(
            **offer.model_dump(), suggested_merchant_id=merchant_id, suggested_card_ids=card_ids
        ))
    return results


@app.post("/api/admin/offers", response_model=OfferOut, status_code=201, summary="Add an offer for review")
def admin_create_offer(
    body: OfferIn,
    request: Request,
    session: Session = Depends(get_session),
    today: date = Depends(get_today),
):
    require_admin(request)
    bank = session.get(Bank, body.bank_id)
    merchant = session.get(Merchant, body.merchant_id)
    if bank is None or merchant is None:
        raise HTTPException(status_code=404, detail="البنك أو المتجر غير موجود.")
    if body.end_date < body.start_date:
        raise HTTPException(status_code=422, detail="تاريخ النهاية قبل تاريخ البداية.")
    cards = session.scalars(select(Card).where(Card.id.in_(body.card_ids))).all()
    if not cards or any(card.bank_id != bank.id for card in cards):
        raise HTTPException(status_code=422, detail="اختر بطاقة واحدة على الأقل من نفس البنك.")
    offer = Offer(
        bank=bank,
        merchant=merchant,
        title_ar=body.title_ar.strip(),
        discount_percent=body.discount_percent,
        max_discount_sar=body.max_discount_sar,
        min_spend_sar=body.min_spend_sar,
        start_date=body.start_date,
        end_date=body.end_date,
        promo_code=(body.promo_code or "").strip() or None,
        stacks_with_cashback=body.stacks_with_cashback,
        status="pending_review",
        source_url=body.source_url,
        verified_at=today,
        cards=list(cards),
    )
    session.add(offer)
    session.commit()
    session.refresh(offer)
    return offer_out(offer)


@app.post("/api/admin/offers/{offer_id}/status", response_model=OfferOut, summary="Approve or reject an offer")
def admin_set_offer_status(
    offer_id: Id, body: OfferStatusIn, request: Request, session: Session = Depends(get_session)
):
    require_admin(request)
    offer = session.get(Offer, offer_id)
    if offer is None:
        raise HTTPException(status_code=404, detail="العرض غير موجود.")
    offer.status = body.status
    session.commit()
    session.refresh(offer)
    return offer_out(offer)


# ---------------------------------------------------------------------------
# Everything else: scripts, styles, pictures and fonts, from frontend/.
# Mounted last, so every route above is matched first. One address for the
# pages and the API means the browser needs no CORS setup.
# ---------------------------------------------------------------------------

FRONTEND_DIR = PROJECT_ROOT / "frontend"


class VersionedFiles(StaticFiles):
    """/v/4f1c09.../js/site.js is frontend/js/site.js. The address changes
    whenever a file does (see pages.py), so a browser may keep it for good."""

    def get_path(self, scope):
        version, _, path = super().get_path(scope).partition(os.sep)
        scope["is_current"] = version == pages.files_version()
        return path

    def file_response(self, full_path, stat_result, scope, status_code=200):
        response = super().file_response(full_path, stat_result, scope, status_code)
        # A page opened before the last deployment asks for its old version. It
        # gets the file as it is now, but must not keep it at that address.
        response.headers["Cache-Control"] = (
            "public, max-age=31536000, immutable" if scope["is_current"] else "no-cache"
        )
        return response


class FrontendFiles(StaticFiles):
    """Pictures and fonts rarely change and may be reused for a day. Anything
    else is checked with the server on every visit (a short 304 if unchanged)."""

    def file_response(self, full_path, *args, **kwargs):
        response = super().file_response(full_path, *args, **kwargs)
        is_asset = str(full_path).endswith((".webp", ".svg", ".png", ".jpg", ".woff2"))
        response.headers["Cache-Control"] = "public, max-age=86400" if is_asset else "no-cache"
        return response


app.mount("/v", VersionedFiles(directory=FRONTEND_DIR))
app.mount("/", FrontendFiles(directory=FRONTEND_DIR), name="frontend")
