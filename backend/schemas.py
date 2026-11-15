"""Pydantic models: the exact shape of what the API accepts and returns.

FastAPI uses these classes three ways: to validate incoming JSON (a wrong type
or a missing field is rejected before our code runs), to convert our Python
objects into JSON on the way out, and to generate the /docs page.

Money is Decimal and travels in JSON as a string such as "30.00", so no
precision is lost on the way to the browser.
"""

from datetime import date
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

# ---------------------------------------------------------------- banks/cards


class CardOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)  # can be built from a Card row

    id: int
    name_ar: str
    name_en: str
    card_type: str = Field(examples=["credit"])
    source_url: str
    verified_at: date


class BankOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name_ar: str
    name_en: str
    cards: list[CardOut]


# ------------------------------------------------------------------ merchants


class MerchantOut(BaseModel):
    id: int
    name_ar: str
    name_en: str
    category_code: str
    category_name_ar: str
    classification_source: str = Field(examples=["estimated"])
    is_estimated: bool


class MerchantSearchResult(MerchantOut):
    score: float = Field(description="Match quality, 0 to 100.")


# ------------------------------------------------------------ recommendations


class RecommendationRequest(BaseModel):
    merchant_id: Optional[int] = Field(
        default=None,
        description="Id from the merchant search. null if the merchant is not listed.",
        examples=[1],
    )
    amount_sar: Decimal = Field(
        gt=0,
        le=Decimal("1000000"),
        description="Purchase amount in SAR.",
        examples=["250"],
    )
    card_ids: list[int] = Field(
        min_length=1,
        max_length=50,
        description="Ids of the cards the user owns.",
        examples=[[1]],
    )
    spent_this_month: dict[int, dict[str, Decimal]] = Field(
        default_factory=dict,
        description=(
            "Optional. Card id -> category code -> SAR already spent this month. "
            "Used to work out how much of each monthly cap is left."
        ),
        examples=[{"1": {"dining": "1400"}}],
    )


class RecommendationOut(BaseModel):
    card_id: int
    card_name_ar: str
    card_name_en: str
    bank_name_ar: str
    amount_returned_sar: Decimal
    cashback_sar: Decimal
    discount_sar: Decimal
    reason: str
    applied_rule: Optional[str]
    applied_offer_id: Optional[int]
    offer_title: Optional[str]
    offer_end_date: Optional[date]
    promo_code: Optional[str]


class RecommendationResponse(BaseModel):
    merchant: Optional[MerchantOut]
    amount_sar: Decimal
    is_estimated: bool = Field(
        description="True when the merchant's category is a guess or the merchant is unknown."
    )
    results: list[RecommendationOut] = Field(description="Best card first.")


# --------------------------------------------------------------------- errors


class ErrorOut(BaseModel):
    detail: str = Field(description="What went wrong, in Arabic.")
