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
from decimal import ROUND_DOWN, Decimal
from typing import Optional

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
    MerchantInfo,
    OfferInfo,
    ProgramInfo,
    RuleInfo,
    recommend,
)
from backend.rate_limit import RateLimiter
from backend.savings import monthly_saving, purchase_saving
from backend.schemas import (
    OfferIn,
    OfferOut,
    OfferStatusIn,
    StaleCardOut,
    ExtractedOfferOut,
    ExtractRequest,
    UsageIn,
    UsageOut,
    BankOut,
    CardDetailOut,
    CardOut,
    CompareResponse,
    CompareResult,
    CardExclusionOut,
    CashbackRuleOut,
    CategoryOut,
    CategorySavingOut,
    CorrectionRequest,
    CorrectionResponse,
    ErrorOut,
    MerchantOut,
    MerchantSearchResult,
    PointProgramOut,
    RecommendationOut,
    RecommendationRequest,
    RecommendationResponse,
    SavingsRequest,
    SavingsResponse,
    SingleCardTotalOut,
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
    return JSONResponse(status_code=503, content={"detail": "الخدمة متوقفة لحظات. حاول بعد قليل."})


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


def to_rule_info(rule: CashbackRule, category_codes: dict[int, str]) -> RuleInfo:
    tiers = json.loads(rule.tiers_json) if rule.tiers_json else []
    merchants = json.loads(rule.merchants_json) if rule.merchants_json else []
    return RuleInfo(
        category=category_codes[rule.category_id] if rule.category_id else None,
        rate_percent=rule.rate_percent,
        monthly_cap_sar=rule.monthly_cap_sar,
        per_transaction_cap_sar=rule.per_transaction_cap_sar,
        min_transaction_sar=rule.min_transaction_sar,
        cap_group=rule.cap_group,
        tiers=tuple(tuple(Decimal(value) for value in tier) for tier in tiers),
        merchants=frozenset(name.strip().lower() for name in merchants),
        points_per_sar=rule.points_per_sar,
    )


def to_program_info(program: PointProgram) -> ProgramInfo:
    return ProgramInfo(
        name_ar=program.name_ar,
        name_en=program.name_en,
        unit=program.unit,
        value_sar=program.value_sar,
        is_estimate=program.basis == "estimate",
    )


def to_card_info(card: Card, category_codes: dict[int, str]) -> CardInfo:
    return CardInfo(
        id=card.id,
        name=card.name_ar,
        rules=[to_rule_info(rule, category_codes) for rule in card.cashback_rules],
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
            (fee.amount for fee in card.fees
             if fee.fee_type == "foreign_transaction" and fee.unit == "percent"),
            Decimal("0"),
        ),
        min_monthly_spend_sar=max(
            (
                limit.amount_sar
                for limit in card.spending_limits
                if limit.limit_type == "min_monthly_spend"
            ),
            default=None,
        ),
    )


def annual_fee_sar(card: Card) -> Optional[Decimal]:
    """The card's annual fee in SAR. None when the bank does not state one:
    not knowing a fee is not the same as having none."""
    fees = [f.amount for f in card.fees if f.fee_type == "annual" and f.unit == "SAR"]
    return sum(fees, Decimal("0")) if fees else None


def shown_rate(rate: Decimal) -> Decimal:
    """A rate as people read it: at most two decimals, rounded down.
    The calculations keep every digit; only what is displayed is shortened."""
    short = Decimal(rate).quantize(Decimal("0.01"), rounding=ROUND_DOWN)
    # normalize() alone turns 10 into "1E+1"; format "f" keeps plain digits.
    return Decimal(format(short.normalize(), "f"))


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


@app.get("/api/banks", response_model=list[BankOut], summary="Banks and their cards")
def list_banks(session: Session = Depends(get_session)):
    """Every bank with its cards, for the home page carousel and "My cards"."""
    banks = session.scalars(
        select(Bank)
        .options(
            selectinload(Bank.cards).selectinload(Card.cashback_rules),
            selectinload(Bank.cards).selectinload(Card.fees),
            selectinload(Bank.cards).selectinload(Card.point_program),
        )
        .order_by(Bank.name_en)
    ).all()
    category_names = {c.id: c.name_ar for c in session.scalars(select(Category)).all()}
    result = []
    for bank in banks:
        cards = sorted(bank.cards, key=lambda card: card.name_en)
        result.append(
            BankOut(
                id=bank.id,
                code=bank.code,
                name_ar=bank.name_ar,
                name_en=bank.name_en,
                cards=[to_card_out(card, category_names) for card in cards],
            )
        )
    return result


# Events counted by /api/usage and by the endpoints themselves.
PAGE_EVENTS = {
    "home", "compare", "pay", "my-cards", "cards", "card", "points", "offers",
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


def to_card_out(card: Card, category_names: dict[int, str]) -> CardOut:
    """A card for lists, with its headline numbers: annual fee and best rate."""
    best_rate = Decimal("0")
    best_rule: Optional[CashbackRule] = None
    for rule in card.cashback_rules:
        tiers = json.loads(rule.tiers_json) if rule.tiers_json else []
        # A tier is [min spend, rate] or [min spend, rate, cap].
        rate = max([Decimal(rule.rate_percent)] + [Decimal(str(tier[1])) for tier in tiers])
        if rate > best_rate:
            best_rate, best_rule = rate, rule
    best_category: Optional[str] = None
    if best_rule is not None:
        merchants = json.loads(best_rule.merchants_json) if best_rule.merchants_json else []
        if merchants:  # a rule for named shops only, such as Noon
            best_category = " و".join(merchants)
        elif best_rule.category_id:
            best_category = category_names.get(best_rule.category_id)
    return CardOut(
        id=card.id,
        name_ar=card.name_ar,
        name_en=card.name_en,
        card_type=card.card_type,
        reward_type=card.reward_type,
        image=card.image,
        source_url=card.source_url,
        verified_at=card.verified_at,
        annual_fee_sar=annual_fee_sar(card),
        best_rate_percent=shown_rate(best_rate),
        best_rate_category_ar=best_category,
        best_points_per_sar=(
            Decimal(format(best_rule.points_per_sar.normalize(), "f"))
            if best_rule is not None and best_rule.points_per_sar is not None
            else None
        ),
        program_code=card.point_program.code if card.point_program else None,
    )


@app.get(
    "/api/compare",
    response_model=CompareResponse,
    summary="Rank every card for a monthly spend in one category",
    responses={404: {"model": ErrorOut}},
)
def compare_cards(
    category: str = Query(min_length=1, max_length=40, description="Category code, e.g. travel."),
    monthly_sar: Decimal = Query(default=Decimal("2000"), gt=0, le=1000000),
    session: Session = Depends(get_session),
    today: date = Depends(get_today),
):
    """Which card in the whole database pays back the most for this spending?

    Ranked by the yearly net: what the card returns over twelve months of this
    spending, minus its annual fee. Offers are left out on purpose: they belong
    to one merchant and a few weeks, not to a monthly budget.
    """
    categories = session.scalars(select(Category)).all()
    category_codes = {c.id: c.code for c in categories}
    chosen = next((c for c in categories if c.code == category), None)
    if chosen is None:
        raise HTTPException(status_code=404, detail="الفئة غير موجودة")

    all_ids = list(session.scalars(select(Card.id)).all())
    cards = load_cards_or_404(session, all_ids) if all_ids else []
    merchant = MerchantInfo(id=0, category=chosen.code, mcc=None,
                            classification_source="official")
    infos = [to_card_info(card, category_codes) for card in cards]
    results = recommend(
        merchant=merchant,
        amount_sar=monthly_sar,
        cards=infos,
        offers=[],
        spent_this_month={},
        today=today,
        tier_basis_sar=monthly_sar,
    ) if infos else []

    cards_by_id = {card.id: card for card in cards}
    rows = []
    for result in results:
        card = cards_by_id[result.card_id]
        fee = annual_fee_sar(card)
        rows.append(
            CompareResult(
                card_id=card.id,
                card_name_ar=card.name_ar,
                bank_name_ar=card.bank.name_ar,
                bank_code=card.bank.code,
                card_type=card.card_type,
                reward_type=card.reward_type,
                monthly_return_sar=result.amount_returned_sar,
                annual_fee_sar=fee,
                yearly_net_sar=result.amount_returned_sar * 12 - (fee or 0),
                reason=result.reason,
                conditions=list(result.conditions),
            )
        )
    # A card whose fee we do not know cannot be called the best: it goes last.
    rows.sort(key=lambda row: (row.annual_fee_sar is None, -row.yearly_net_sar,
                               row.annual_fee_sar or 0, row.card_id))
    return CompareResponse(
        category_code=chosen.code,
        category_name_ar=chosen.name_ar,
        monthly_spend_sar=monthly_sar,
        results=rows,
    )


def to_rule_out(rule: CashbackRule, program: Optional[PointProgram]) -> CashbackRuleOut:
    def in_points(cap: Optional[Decimal]) -> Optional[Decimal]:
        """The cap as the bank wrote it: points were turned into riyals on loading."""
        return None if cap is None or program is None else round(cap / program.value_sar)

    def in_sar(cap: Optional[Decimal]) -> Optional[Decimal]:
        return None if cap is None else cap.quantize(Decimal("0.01"), rounding=ROUND_DOWN)

    return CashbackRuleOut(
        category_code=rule.category.code if rule.category else None,
        category_name_ar=rule.category.name_ar if rule.category else None,
        rate_percent=shown_rate(rule.rate_percent),
        points_per_sar=rule.points_per_sar,
        monthly_cap_sar=in_sar(rule.monthly_cap_sar),
        monthly_cap_points=in_points(rule.monthly_cap_sar),
        per_transaction_cap_sar=in_sar(rule.per_transaction_cap_sar),
        per_transaction_cap_points=in_points(rule.per_transaction_cap_sar),
        min_transaction_sar=rule.min_transaction_sar,
        cap_group=rule.cap_group,
        tiers=[[Decimal(v) for v in tier] for tier in json.loads(rule.tiers_json or "[]")],
        merchants=json.loads(rule.merchants_json or "[]"),
        source_url=rule.source_url,
        verified_at=rule.verified_at,
    )


@app.get(
    "/api/cards/{card_id}",
    response_model=CardDetailOut,
    summary="Everything we know about one card, with sources",
    responses={404: {"model": ErrorOut, "description": "No such card."}},
)
def card_details(
    card_id: int, session: Session = Depends(get_session), today: date = Depends(get_today)
):
    """Rates, caps, fees, limits and exclusions of one card.

    Each fact comes with its own source link and the date we last checked it.
    """
    card = session.scalar(
        select(Card)
        .where(Card.id == card_id)
        .options(
            selectinload(Card.bank),
            selectinload(Card.cashback_rules).selectinload(CashbackRule.category),
            selectinload(Card.fees),
            selectinload(Card.spending_limits),
            selectinload(Card.exclusions),
            selectinload(Card.notes),
            selectinload(Card.point_program),
        )
    )
    if card is None:
        raise HTTPException(status_code=404, detail="البطاقة غير موجودة")

    category_names = {
        category.id: category.name_ar for category in session.scalars(select(Category))
    }
    # Base rate (no category) first, then the highest rates.
    rules = sorted(
        card.cashback_rules,
        key=lambda rule: (rule.category_id is not None, -rule.rate_percent),
    )
    notes = sorted(card.notes, key=lambda note: (note.sort_order, note.id))

    return CardDetailOut(
        id=card.id,
        oldest_verified_at=oldest_verified(card),
        needs_verification=is_stale(card, today),
        name_ar=card.name_ar,
        name_en=card.name_en,
        card_type=card.card_type,
        image=card.image,
        reward_type=card.reward_type,
        program=card.point_program,
        bank_name_ar=card.bank.name_ar,
        bank_code=card.bank.code,
        total_monthly_cap_sar=card.total_monthly_cap_sar,
        total_cap_tiers=[[Decimal(v) for v in t] for t in json.loads(card.total_cap_tiers_json or "[]")],
        source_url=card.source_url,
        verified_at=card.verified_at,
        cashback_rules=[to_rule_out(rule, card.point_program) for rule in rules],
        fees=card.fees,
        spending_limits=card.spending_limits,
        exclusions=[
            CardExclusionOut(
                description_ar=exclusion.description_ar,
                mcc=exclusion.mcc,
                category_name_ar=category_names.get(exclusion.category_id),
                source_url=exclusion.source_url,
                verified_at=exclusion.verified_at,
            )
            for exclusion in card.exclusions
        ],
        pros=[note.text_ar for note in notes if note.kind == "pro"],
        cons=[note.text_ar for note in notes if note.kind == "con"],
    )


@app.get(
    "/api/point-programs",
    response_model=list[PointProgramOut],
    summary="What a point of each rewards programme is worth",
)
def list_point_programs(session: Session = Depends(get_session)):
    return session.scalars(select(PointProgram).order_by(PointProgram.id)).all()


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
    results = recommend(
        merchant=known_merchant,
        amount_sar=body.amount_sar,
        cards=[to_card_info(card, category_codes) for card in cards],
        offers=[to_offer_info(offer) for offer in offers],
        spent_this_month=body.spent_this_month,
        today=today,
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


@app.get("/api/categories", response_model=list[CategoryOut], summary="All categories")
def list_categories(session: Session = Depends(get_session)):
    """For the "correct this category" list and the savings form."""
    return session.scalars(select(Category).order_by(Category.id)).all()


@app.post(
    "/api/merchants/{merchant_id}/corrections",
    response_model=CorrectionResponse,
    summary="Report the category your bank statement showed",
    responses={404: {"model": ErrorOut}, 422: {"model": ErrorOut}, 429: {"model": ErrorOut}},
)
def create_correction(
    merchant_id: int,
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


@app.post(
    "/api/savings",
    response_model=SavingsResponse,
    summary="Monthly saving from always using the best card",
    responses={404: {"model": ErrorOut}, 422: {"model": ErrorOut}},
)
def calculate_savings(body: SavingsRequest, session: Session = Depends(get_session)):
    """Cashback only. Time-limited offers are not counted, because a monthly
    budget per category does not say which merchant or which week."""
    categories = session.scalars(select(Category)).all()
    category_codes = {category.id: category.code for category in categories}
    category_names = {category.code: category.name_ar for category in categories}

    for code, amount in body.monthly_spending.items():
        if code not in category_names:
            raise HTTPException(status_code=422, detail=f"فئة غير معروفة: {code}")
        if amount < 0:
            raise HTTPException(status_code=422, detail="الصرف الشهري لا يمكن أن يكون سالباً")

    cards = load_cards_or_404(session, body.card_ids)
    card_names = {card.id: card.name_ar for card in cards}
    annual_fees = {card.id: annual_fee_sar(card) for card in cards}

    result = monthly_saving(
        [to_card_info(card, category_codes) for card in cards], body.monthly_spending
    )
    return SavingsResponse(
        optimized_sar=result.optimized_sar,
        baseline_sar=result.baseline_sar,
        saving_sar=result.saving_sar,
        yearly_saving_sar=result.yearly_saving_sar,
        by_category=[
            CategorySavingOut(
                category_code=item.category,
                category_name_ar=category_names[item.category],
                spending_sar=item.spending_sar,
                best_card_id=item.best_card_id,
                best_card_name_ar=card_names.get(item.best_card_id),
                returned_sar=item.returned_sar,
            )
            for item in result.by_category
        ],
        single_card_totals=[
            SingleCardTotalOut(
                card_id=card_id,
                card_name_ar=card_names[card_id],
                returned_sar=total,
                annual_fee_sar=annual_fees[card_id],
                yearly_net_sar=total * 12 - (annual_fees[card_id] or 0),
            )
            for card_id, total in result.single_card_totals.items()
        ],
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


@app.get("/api/offers", response_model=list[OfferOut], summary="Approved offers running today")
def list_offers(
    card_ids: str = Query(default="", max_length=2000, description="Comma-separated card ids; empty = all."),
    session: Session = Depends(get_session),
    today: date = Depends(get_today),
):
    wanted = {int(part) for part in card_ids.split(",") if part.strip().isdigit()}
    offers = session.scalars(
        _offer_query().where(
            Offer.status == "approved", Offer.end_date >= today, Offer.start_date <= today
        ).order_by(Offer.end_date)
    ).all()
    if wanted:
        offers = [o for o in offers if any(card.id in wanted for card in o.cards)]
    return [offer_out(offer) for offer in offers]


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
    offer_id: int, body: OfferStatusIn, request: Request, session: Session = Depends(get_session)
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
