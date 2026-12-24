"""Pydantic models: the exact shape of what the API accepts and returns.

FastAPI uses these classes three ways: to validate incoming JSON (a wrong type
or a missing field is rejected before our code runs), to convert our Python
objects into JSON on the way out, and to generate the /docs page.

Money is Decimal and travels in JSON as a string such as "30.00", so no
precision is lost on the way to the browser.
"""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

# ---------------------------------------------------------------- banks/cards


class PointProgramOut(BaseModel):
    """A rewards programme and what one of its points is worth."""

    model_config = ConfigDict(from_attributes=True)

    code: str = Field(examples=["mokafaa"])
    name_ar: str
    name_en: str
    unit: str = Field(description='"point", "mile", or "riyal" for credit in a shop\'s wallet.')
    value_sar: Decimal = Field(description="What one of them is worth in riyals.")
    basis: str = Field(
        description='Who says so: "bank", "partner" (a shop that takes the points) or "estimate" (us).'
    )
    note_ar: str
    note_en: str
    source_url: str
    verified_at: date


class CardOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)  # can be built from a Card row

    id: int
    name_ar: str
    name_en: str
    card_type: str = Field(examples=["credit"])
    reward_type: Optional[str] = Field(
        default=None, description='"points", "none" (no rewards) or null for cashback.'
    )
    image: Optional[str] = Field(default=None, description="File in /img/cards, or null.")
    source_url: str
    verified_at: date
    annual_fee_sar: Optional[Decimal] = Field(
        default=None, description="0 when the card is free, null when the bank does not say."
    )
    best_rate_percent: Decimal = Field(
        default=Decimal("0"),
        description="Highest cashback rate (or value of the points) in any category or tier.",
    )
    best_rate_category_ar: Optional[str] = Field(
        default=None, description="Where the best rate applies; null for the base rate."
    )
    best_points_per_sar: Optional[Decimal] = Field(
        default=None, description="Points per riyal behind the best rate, on points cards."
    )
    program_code: Optional[str] = Field(
        default=None, description="See /api/point-programs. null when the card gives no points."
    )


class BankOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name_ar: str
    name_en: str
    cards: list[CardOut]


class CompareResult(BaseModel):
    card_id: int
    card_name_ar: str
    bank_name_ar: str
    bank_code: str
    card_type: str
    reward_type: Optional[str]
    monthly_return_sar: Decimal = Field(description="Cashback (or points value) on the monthly spend, after foreign fees.")
    annual_fee_sar: Optional[Decimal] = Field(description="null when the bank does not say.")
    yearly_net_sar: Decimal = Field(
        description="12 x monthly return - annual fee. An unknown fee is not subtracted."
    )
    reason: str
    conditions: list[str]


class CompareResponse(BaseModel):
    category_code: str
    category_name_ar: str
    monthly_spend_sar: Decimal
    results: list[CompareResult]


# --------------------------------------------------------------- card details
#
# Every fact below carries its own source_url and verified_at, so the page can
# show "where this number came from and when we last checked it" next to it.


class CashbackRuleOut(BaseModel):
    category_code: Optional[str] = Field(description="null for the card's base rate.")
    category_name_ar: Optional[str]
    rate_percent: Decimal = Field(description="On points cards: what the points are worth.")
    points_per_sar: Optional[Decimal] = Field(default=None, description="On points cards only.")
    monthly_cap_sar: Optional[Decimal]
    monthly_cap_points: Optional[Decimal] = None
    per_transaction_cap_sar: Optional[Decimal] = None
    per_transaction_cap_points: Optional[Decimal] = None
    min_transaction_sar: Optional[Decimal] = None
    cap_group: Optional[str] = None
    tiers: list[list[Decimal]] = Field(
        default_factory=list,
        description="[min monthly spend, rate] or [min spend, rate, monthly cap]; empty if flat.",
    )
    merchants: list[str] = Field(
        default_factory=list, description="Set when the rule is for named merchants only."
    )
    source_url: str
    verified_at: date


class CardFeeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    fee_type: str = Field(examples=["annual"])
    amount: Decimal
    unit: str = Field(examples=["SAR"])
    source_url: str
    verified_at: date


class CardLimitOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    limit_type: str = Field(examples=["min_monthly_spend"])
    amount_sar: Decimal
    source_url: str
    verified_at: date


class CardExclusionOut(BaseModel):
    description_ar: str
    mcc: Optional[str]
    category_name_ar: Optional[str]
    source_url: str
    verified_at: date


class CardDetailOut(BaseModel):
    id: int
    oldest_verified_at: date = Field(description="Oldest verified date among all its facts.")
    needs_verification: bool = Field(description="True when that date is over 60 days old.")
    name_ar: str
    name_en: str
    card_type: str
    image: Optional[str] = Field(default=None, description="File in /img/cards, or null.")
    reward_type: Optional[str] = None
    program: Optional[PointProgramOut] = Field(default=None, description="Points cards only.")
    bank_name_ar: str
    bank_code: str
    total_monthly_cap_sar: Optional[Decimal]
    total_cap_tiers: list[list[Decimal]] = Field(
        default_factory=list,
        description="[min monthly spend, total cap] pairs when the total cap rises with spending.",
    )
    source_url: str
    verified_at: date
    cashback_rules: list[CashbackRuleOut] = Field(description="Base rate first.")
    fees: list[CardFeeOut]
    spending_limits: list[CardLimitOut]
    exclusions: list[CardExclusionOut]
    pros: list[str] = Field(description="Our opinion, not a bank fact, so no source.")
    cons: list[str]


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
    category_code: Optional[str] = Field(
        default=None,
        max_length=30,
        description="What the shop sells, when it is not listed. Ignored with a merchant_id.",
        examples=["dining"],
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
    is_international: bool = Field(
        default=False,
        description=(
            "True for a purchase abroad or in a foreign currency. Cards then use "
            "their international rate instead of the merchant's category."
        ),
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
    bank_code: str
    image: Optional[str] = Field(default=None, description="File in /img/cards, or null.")
    amount_returned_sar: Decimal
    cashback_sar: Decimal
    discount_sar: Decimal
    reason: str
    reason_en: str
    applied_rule: Optional[str]
    applied_offer_id: Optional[int]
    offer_title: Optional[str]
    offer_end_date: Optional[date]
    promo_code: Optional[str]
    conditions: list[str] = Field(
        default_factory=list,
        description="Conditions for the cashback to be paid, such as a minimum monthly spend.",
    )
    conditions_en: list[str] = Field(default_factory=list)
    points_earned: Optional[Decimal] = Field(
        default=None, description="Points, miles or wallet riyals earned, on points cards."
    )
    program: Optional[PointProgramOut] = Field(default=None, description="Points cards only.")


class RecommendationResponse(BaseModel):
    merchant: Optional[MerchantOut]
    amount_sar: Decimal
    saving_vs_other_cards_sar: Optional[Decimal] = Field(
        description=(
            "Best card's return minus the average of the user's other cards. "
            "null when the user has fewer than two cards."
        )
    )
    is_estimated: bool = Field(
        description="True when the merchant's category is a guess or the merchant is unknown."
    )
    is_international: bool = False
    results: list[RecommendationOut] = Field(description="Best card first.")


# ---------------------------------------------------------------- corrections


class CorrectionRequest(BaseModel):
    category_code: str = Field(
        description="The category shown on the user's bank statement.",
        examples=["dining"],
    )
    device_id: str = Field(
        min_length=16,
        max_length=100,
        description="A random id the browser created once and keeps in localStorage.",
        examples=["3f2b8c1e-7a4d-4e9b-9c55-0d1a2b3c4d5e"],
    )


class CorrectionResponse(BaseModel):
    merchant: MerchantOut
    message: str
    votes_for_category: int
    votes_needed: int = Field(
        description="More agreeing votes needed before a reviewer looks at it. 0 if enough."
    )
    became_confirmed: bool = Field(
        description="Always false since votes no longer confirm a merchant on their own."
    )


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    name_ar: str
    name_en: str


# -------------------------------------------------------------------- savings


class SavingsRequest(BaseModel):
    card_ids: list[int] = Field(min_length=1, max_length=50, examples=[[1, 2]])
    monthly_spending: dict[str, Decimal] = Field(
        min_length=1,
        description="Category code -> SAR spent in a typical month.",
        examples=[{"dining": "1500", "groceries": "2000", "fuel": "400"}],
    )


class CategorySavingOut(BaseModel):
    category_code: str
    category_name_ar: str
    spending_sar: Decimal
    best_card_id: Optional[int]
    best_card_name_ar: Optional[str]
    returned_sar: Decimal


class SingleCardTotalOut(BaseModel):
    card_id: int
    card_name_ar: str
    returned_sar: Decimal
    annual_fee_sar: Optional[Decimal] = Field(description="null when the bank does not say.")
    yearly_net_sar: Decimal = Field(
        description=(
            "12 x returned_sar minus the annual fee: is this card worth its fee? "
            "An unknown fee is not subtracted."
        )
    )


class SavingsResponse(BaseModel):
    optimized_sar: Decimal = Field(description="Monthly return using the best card each time.")
    baseline_sar: Decimal = Field(
        description="Average monthly return of using one single card for everything."
    )
    saving_sar: Decimal
    yearly_saving_sar: Decimal
    by_category: list[CategorySavingOut]
    single_card_totals: list[SingleCardTotalOut]


# --------------------------------------------------------------------- errors


class ErrorOut(BaseModel):
    detail: str = Field(description="What went wrong, in Arabic.")


# ---------------------------------------------------------------- offers


class OfferOut(BaseModel):
    id: int
    title_ar: str
    bank_name_ar: str
    bank_code: str
    merchant_id: int
    merchant_name_ar: str
    discount_percent: Decimal
    max_discount_sar: Optional[Decimal]
    min_spend_sar: Optional[Decimal]
    start_date: date
    end_date: date
    promo_code: Optional[str]
    stacks_with_cashback: bool
    status: str
    card_ids: list[int]
    source_url: str
    verified_at: date


class OfferIn(BaseModel):
    bank_id: int
    merchant_id: int
    card_ids: list[int] = Field(min_length=1, max_length=50)
    title_ar: str = Field(min_length=3, max_length=200)
    discount_percent: Decimal = Field(gt=0, le=100)
    max_discount_sar: Optional[Decimal] = Field(default=None, ge=0)
    min_spend_sar: Optional[Decimal] = Field(default=None, ge=0)
    start_date: date
    end_date: date
    promo_code: Optional[str] = Field(default=None, max_length=50)
    stacks_with_cashback: bool = False
    source_url: str = Field(
        min_length=10, max_length=500, pattern=r"^https://",
        description="The bank's official page for this offer.",
    )


class OfferStatusIn(BaseModel):
    status: Literal["approved", "rejected", "pending_review"]


class StaleCardOut(BaseModel):
    id: int
    name_ar: str
    bank_name_ar: str
    oldest_verified_at: date
    source_url: str


class UsageIn(BaseModel):
    page: str = Field(max_length=20, description="A page name such as \"banks\". Nothing else is sent.")


class UsageOut(BaseModel):
    day: date
    event: str
    count: int


class ExtractRequest(BaseModel):
    bank_id: int
    text: str = Field(min_length=10, max_length=20000, description="The offer text, pasted.")


class UnclearFieldOut(BaseModel):
    field: str
    reason: str


class ExtractedOfferOut(BaseModel):
    """What the agent read. Not saved: the admin checks it, then submits the form."""

    title_ar: Optional[str]
    merchant_name: Optional[str]
    card_names: list[str]
    discount_percent: Optional[Decimal]
    max_discount_sar: Optional[Decimal]
    min_spend_sar: Optional[Decimal]
    start_date: Optional[date]
    end_date: Optional[date]
    promo_code: Optional[str]
    stacks_with_cashback: Optional[bool]
    unclear: list[UnclearFieldOut]
    suggested_merchant_id: Optional[int]
    suggested_card_ids: list[int]


# --------------------------------------------------------------- accounts


Riyals = Annotated[Decimal, Field(ge=0, le=1_000_000, decimal_places=2)]
CategoryCode = Annotated[str, Field(min_length=1, max_length=30)]
MonthlySpending = Annotated[
    dict[CategoryCode, Riyals],
    Field(max_length=50, description="Category code -> SAR in a usual month."),
]
CardIds = Annotated[list[int], Field(max_length=50, description="Cards the person owns.")]


class AccountErrorOut(BaseModel):
    model_config = ConfigDict(extra="allow")

    code: str = Field(description="What went wrong, as a name.", examples=["wrong_code"])
    detail: str = Field(description="The same in Arabic.")


class SignInOptionsOut(BaseModel):
    email: bool
    phone: bool


class CodeRequest(BaseModel):
    contact: str = Field(
        min_length=1,
        max_length=300,
        description="An email or a Saudi mobile number, in any common way of writing it.",
        examples=["0551234567"],
    )
    language: Literal["ar", "en"] = "ar"


class CodeSentOut(BaseModel):
    challenge: str = Field(description="Send it back with the code. Belongs to this browser.")
    kind: str = Field(examples=["phone"])
    sent_to: str = Field(examples=["+966551234567"])
    expires_in_seconds: int
    resend_in_seconds: int


class SignInRequest(BaseModel):
    challenge: str = Field(min_length=16, max_length=100)
    code: str = Field(min_length=1, max_length=20)


class PurchaseIn(BaseModel):
    bought_on: date
    card_id: Optional[int] = None
    merchant_id: Optional[int] = Field(default=None, description="null for a shop we do not list.")
    category_code: CategoryCode
    is_international: bool = False
    amount_sar: Decimal = Field(gt=0, le=1_000_000, decimal_places=2)
    returned_sar: Decimal = Field(
        ge=-1_000_000,
        le=1_000_000,
        decimal_places=2,
        description="What it paid back; below zero when a foreign fee took more.",
    )


class DevicePurchaseIn(PurchaseIn):
    id: UUID


class PurchaseOut(DevicePurchaseIn):
    model_config = ConfigDict(from_attributes=True)

    shop: Optional[tuple[str, str]] = Field(description="The shop's name in Arabic and in English.")


class CardsIn(BaseModel):
    card_ids: CardIds


class MixIn(BaseModel):
    monthly_spending: MonthlySpending


class DeviceIn(BaseModel):
    """What a browser had saved before its owner signed in."""

    card_ids: CardIds = []
    monthly_spending: MonthlySpending = {}
    purchases: list[DevicePurchaseIn] = Field(default=[], max_length=5000)


class AccountOut(BaseModel):
    email: Optional[str]
    phone: Optional[str]
    card_ids: list[int]
    monthly_spending: dict[str, Decimal]
    purchases: list[PurchaseOut] = Field(description="Newest first.")
