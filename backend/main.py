"""The FastAPI application.

Run from the project root:
    uvicorn backend.main:app --reload

Then open http://127.0.0.1:8000/docs to try every endpoint in the browser.

This file is deliberately thin. It reads from the database, converts rows into
the plain objects the engine expects, calls the Day 5 search and the Day 6
recommendation function, and shapes the answer. No business rule lives here.
"""

from datetime import date
from typing import Iterator, Optional

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from backend.database import SessionLocal
from backend.models import Bank, Card, Category, Merchant, Offer
from backend.recommend import CardInfo, MerchantInfo, OfferInfo, RuleInfo, recommend
from backend.schemas import (
    BankOut,
    ErrorOut,
    MerchantOut,
    MerchantSearchResult,
    RecommendationOut,
    RecommendationRequest,
    RecommendationResponse,
)
from backend.search import search_merchants

app = FastAPI(
    title="Card Optimizer API",
    description="Which of the cards you own should you use at this merchant?",
    version="0.1.0",
)


# ---------------------------------------------------------------------------
# Dependencies: things an endpoint needs, handed to it by FastAPI.
# Tests replace them (a test database, a fixed date) without touching the code.
# ---------------------------------------------------------------------------


def get_session() -> Iterator[Session]:
    """One database session per request, always closed afterwards."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def get_today() -> date:
    return date.today()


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
    )


def to_card_info(card: Card, category_codes: dict[int, str]) -> CardInfo:
    return CardInfo(
        id=card.id,
        name=card.name_ar,
        rules=[
            RuleInfo(
                category=category_codes[rule.category_id] if rule.category_id else None,
                rate_percent=rule.rate_percent,
                monthly_cap_sar=rule.monthly_cap_sar,
            )
            for rule in card.cashback_rules
        ],
        total_monthly_cap_sar=card.total_monthly_cap_sar,
        excluded_mccs=frozenset(e.mcc for e in card.exclusions if e.mcc),
        excluded_categories=frozenset(
            category_codes[e.category_id] for e in card.exclusions if e.category_id
        ),
    )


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


@app.get("/api/banks", response_model=list[BankOut], summary="Banks and their cards")
def list_banks(session: Session = Depends(get_session)):
    """Every bank with its cards, for the "My cards" page."""
    banks = session.scalars(
        select(Bank).options(selectinload(Bank.cards)).order_by(Bank.name_en)
    ).all()
    for bank in banks:
        bank.cards.sort(key=lambda card: card.name_en)
    return banks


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
    categories = session.scalars(select(Category)).all()
    category_codes = {category.id: category.code for category in categories}

    # --- merchant (optional) ---
    merchant: Optional[Merchant] = None
    if body.merchant_id is not None:
        merchant = session.get(Merchant, body.merchant_id)
        if merchant is None:
            raise HTTPException(status_code=404, detail="التاجر غير موجود")

    # --- cards ---
    wanted_ids = list(dict.fromkeys(body.card_ids))  # drop duplicates, keep order
    cards = session.scalars(
        select(Card)
        .where(Card.id.in_(wanted_ids))
        .options(
            selectinload(Card.cashback_rules),
            selectinload(Card.exclusions),
            selectinload(Card.bank),
        )
    ).all()
    missing = sorted(set(wanted_ids) - {card.id for card in cards})
    if missing:
        raise HTTPException(
            status_code=404,
            detail="بطاقات غير موجودة: " + "، ".join(str(card_id) for card_id in missing),
        )

    # --- spending already made this month ---
    known_codes = set(category_codes.values())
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
    results = recommend(
        merchant=to_merchant_info(merchant) if merchant else None,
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
        is_estimated=merchant is None or merchant.classification_source == "estimated",
        results=[
            RecommendationOut(
                card_id=result.card_id,
                card_name_ar=cards_by_id[result.card_id].name_ar,
                card_name_en=cards_by_id[result.card_id].name_en,
                bank_name_ar=cards_by_id[result.card_id].bank.name_ar,
                amount_returned_sar=result.amount_returned_sar,
                cashback_sar=result.cashback_sar,
                discount_sar=result.discount_sar,
                reason=result.reason,
                applied_rule=result.applied_rule,
                applied_offer_id=result.applied_offer_id,
                offer_title=offer_titles.get(result.applied_offer_id),
                offer_end_date=result.offer_end_date,
                promo_code=result.promo_code,
            )
            for result in results
        ],
    )
