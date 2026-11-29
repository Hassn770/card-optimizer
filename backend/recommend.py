"""Recommendation engine: rank the user's cards for one purchase.

recommend() is a pure function. Everything it needs is passed in as plain
data objects, it never touches the database or the clock, and the same input
always gives the same output. That is what makes it easy to test.

All money is Decimal. Amounts shown to the user are rounded DOWN to the
halala, so the app never promises more than the bank pays.
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_DOWN, Decimal
from typing import Mapping, Optional, Sequence

HALALA = Decimal("0.01")
ZERO = Decimal("0")
HUNDRED = Decimal("100")


# --------------------------------------------------------------------------
# Input data
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class MerchantInfo:
    id: int
    category: str  # category code, e.g. "dining"
    mcc: Optional[str]
    classification_source: str  # "official", "estimated" or "confirmed"


@dataclass(frozen=True)
class RuleInfo:
    category: Optional[str]  # None = the card's base rate
    rate_percent: Decimal
    monthly_cap_sar: Optional[Decimal] = None  # None = no cap on this rule


@dataclass(frozen=True)
class CardInfo:
    id: int
    name: str
    rules: Sequence[RuleInfo] = ()
    total_monthly_cap_sar: Optional[Decimal] = None  # None = no card-level cap
    excluded_mccs: frozenset = frozenset()
    excluded_categories: frozenset = frozenset()
    # Cashback is paid only if the card's total spending this month reaches
    # this amount. None = no such condition.
    min_monthly_spend_sar: Optional[Decimal] = None


@dataclass(frozen=True)
class OfferInfo:
    id: int
    title: str
    merchant_id: int
    card_ids: frozenset
    discount_percent: Decimal
    start_date: date
    end_date: date
    stacks_with_cashback: bool
    max_discount_sar: Optional[Decimal] = None
    min_spend_sar: Optional[Decimal] = None
    promo_code: Optional[str] = None
    status: str = "approved"


# --------------------------------------------------------------------------
# Output data
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Recommendation:
    card_id: int
    card_name: str
    amount_returned_sar: Decimal  # cashback_sar + discount_sar
    cashback_sar: Decimal
    discount_sar: Decimal
    reason: str  # shown to the user, in Arabic
    applied_rule: Optional[str]  # category code, "base", or None if no cashback rule
    applied_offer_id: Optional[int]
    offer_end_date: Optional[date]
    promo_code: Optional[str]
    is_estimated: bool  # the merchant's category is a guess
    merchant_known: bool
    # Conditions the user must meet for the cashback to be paid, in Arabic.
    # The engine cannot know the month's final spending, so it does not drop
    # the cashback; it states the condition instead.
    conditions: tuple = ()


# --------------------------------------------------------------------------
# The function
# --------------------------------------------------------------------------


def recommend(
    merchant: Optional[MerchantInfo],
    amount_sar: Decimal,
    cards: Sequence[CardInfo],
    offers: Sequence[OfferInfo],
    spent_this_month: Mapping[int, Mapping[str, Decimal]],
    today: date,
) -> list[Recommendation]:
    """Rank cards by the amount returned on this purchase, best first.

    merchant          None when the merchant is not in our list.
    spent_this_month  card id -> {category code -> SAR already spent this
                      month}. A missing card or category counts as zero.
    today             passed in, not read from the clock, so tests can pick
                      any date.
    """
    amount_sar = Decimal(amount_sar)
    if amount_sar <= ZERO:
        raise ValueError("amount_sar must be greater than zero")

    results = []
    for card in cards:
        spent = spent_this_month.get(card.id, {})
        results.append(_evaluate_card(card, merchant, amount_sar, offers, spent, today))

    # Deterministic order: highest return first; on a tie the card that needs
    # no offer (simpler for the user); then the lowest card id.
    results.sort(
        key=lambda r: (-r.amount_returned_sar, r.applied_offer_id is not None, r.card_id)
    )
    return results


def _evaluate_card(
    card: CardInfo,
    merchant: Optional[MerchantInfo],
    amount: Decimal,
    offers: Sequence[OfferInfo],
    spent: Mapping[str, Decimal],
    today: date,
) -> Recommendation:
    """Work out the best outcome for one card."""
    cashback_plan = _CashbackPlan(card, merchant, spent)

    # Option 0: pay with the card and use no offer.
    best = _Outcome(
        cashback=cashback_plan.cashback_for(amount),
        discount=_round_down(ZERO),
        offer=None,
    )

    # Options 1..n: each valid offer on its own. Only one offer per purchase.
    for offer in sorted(offers, key=lambda o: o.id):
        if not _offer_is_valid(offer, card, merchant, amount, today):
            continue
        discount = _round_down(amount * offer.discount_percent / HUNDRED)
        if offer.max_discount_sar is not None:
            discount = _round_down(min(discount, offer.max_discount_sar))

        if offer.stacks_with_cashback:
            # Cashback is earned on what is actually charged after the discount.
            outcome = _Outcome(
                cashback=cashback_plan.cashback_for(amount - discount),
                discount=discount,
                offer=offer,
            )
        else:
            # The offer replaces cashback: it is worth taking only if the
            # discount alone beats the cashback alone, which Option 0 covers.
            outcome = _Outcome(cashback=_round_down(ZERO), discount=discount, offer=offer)

        # Strictly greater: on a tie keep the earlier option (no offer, or the
        # offer with the lower id).
        if outcome.total > best.total:
            best = outcome

    return Recommendation(
        card_id=card.id,
        card_name=card.name,
        amount_returned_sar=best.total,
        cashback_sar=best.cashback,
        discount_sar=best.discount,
        reason=_build_reason(best, cashback_plan, amount),
        applied_rule=cashback_plan.rule_label if best.cashback > ZERO else None,
        applied_offer_id=best.offer.id if best.offer else None,
        offer_end_date=best.offer.end_date if best.offer else None,
        promo_code=best.offer.promo_code if best.offer else None,
        is_estimated=merchant is None or merchant.classification_source == "estimated",
        merchant_known=merchant is not None,
        conditions=_conditions(card, spent, amount) if best.cashback > ZERO else (),
    )


def _conditions(card: CardInfo, spent: Mapping[str, Decimal], amount: Decimal) -> tuple:
    """The minimum-monthly-spend condition, with how far the user still is."""
    minimum = card.min_monthly_spend_sar
    if minimum is None or minimum <= ZERO:
        return ()
    total = sum((Decimal(v) for v in spent.values()), ZERO) + amount
    text = f"الكاش باك مشروط بصرف {_format_money(minimum)} ريال على البطاقة خلال الشهر"
    if total >= minimum:
        return (f"{text}، وصرفك المسجّل مع هذه العملية يحقق الشرط",)
    left = _round_down(minimum - total)
    return (f"{text}. باقي {_format_money(left)} ريال لتحقيق الشرط",)


def _format_money(value: Decimal) -> str:
    """Decimal("1000.00") -> "1000", Decimal("12.50") -> "12.50"."""
    value = _round_down(Decimal(value))
    return str(value.to_integral_value()) if value == value.to_integral_value() else str(value)


@dataclass
class _Outcome:
    cashback: Decimal
    discount: Decimal
    offer: Optional[OfferInfo]

    @property
    def total(self) -> Decimal:
        return self.cashback + self.discount


class _CashbackPlan:
    """Everything about one card's cashback that does not depend on the amount.

    Built once per card: which rule applies and how much cap is left. Then
    cashback_for(amount) can be asked more than once (with and without an
    offer's discount).
    """

    def __init__(
        self,
        card: CardInfo,
        merchant: Optional[MerchantInfo],
        spent: Mapping[str, Decimal],
    ):
        self.excluded = merchant is not None and (
            (merchant.mcc is not None and merchant.mcc in card.excluded_mccs)
            or merchant.category in card.excluded_categories
        )

        rules_by_category = {rule.category: rule for rule in card.rules}
        category = merchant.category if merchant is not None else None
        # The category's own rule if there is one, otherwise the base rule.
        self.rule: Optional[RuleInfo] = rules_by_category.get(category)
        if self.rule is None:
            self.rule = rules_by_category.get(None)

        # How much cashback each rule has already paid this month.
        earned_by_rule = _earned_this_month(card, rules_by_category, spent)
        earned_total = sum(earned_by_rule.values(), ZERO)
        if card.total_monthly_cap_sar is not None:
            earned_total = min(earned_total, card.total_monthly_cap_sar)

        # None means "no limit".
        self.rule_cap_left: Optional[Decimal] = None
        if self.rule is not None and self.rule.monthly_cap_sar is not None:
            earned = earned_by_rule.get(self.rule.category, ZERO)
            self.rule_cap_left = max(ZERO, self.rule.monthly_cap_sar - earned)

        self.card_cap_left: Optional[Decimal] = None
        if card.total_monthly_cap_sar is not None:
            self.card_cap_left = max(ZERO, card.total_monthly_cap_sar - earned_total)

    @property
    def rule_label(self) -> Optional[str]:
        if self.rule is None:
            return None
        return self.rule.category or "base"

    @property
    def cap_left(self) -> Optional[Decimal]:
        """The tighter of the two caps, or None if neither exists."""
        caps = [cap for cap in (self.rule_cap_left, self.card_cap_left) if cap is not None]
        return min(caps) if caps else None

    def uncapped_cashback_for(self, amount: Decimal) -> Decimal:
        if self.excluded or self.rule is None:
            return ZERO
        return _round_down(amount * self.rule.rate_percent / HUNDRED)

    def cashback_for(self, amount: Decimal) -> Decimal:
        cashback = self.uncapped_cashback_for(amount)
        if self.cap_left is not None:
            cashback = min(cashback, self.cap_left)
        return _round_down(max(ZERO, cashback))


def _earned_this_month(
    card: CardInfo,
    rules_by_category: Mapping[Optional[str], RuleInfo],
    spent: Mapping[str, Decimal],
) -> dict[Optional[str], Decimal]:
    """Cashback already earned this month, per rule (keyed by rule category).

    Spending in a category with its own rule counts toward that rule.
    Spending in any other category counts toward the base rule.
    Spending in an excluded category earned nothing.
    """
    spent_by_rule: dict[Optional[str], Decimal] = {}
    for category, amount in spent.items():
        if category in card.excluded_categories:
            continue
        rule_key = category if category in rules_by_category else None
        if rule_key not in rules_by_category:
            continue  # no rule for it and no base rule: nothing was earned
        spent_by_rule[rule_key] = spent_by_rule.get(rule_key, ZERO) + Decimal(amount)

    earned: dict[Optional[str], Decimal] = {}
    for rule_key, amount in spent_by_rule.items():
        rule = rules_by_category[rule_key]
        value = amount * rule.rate_percent / HUNDRED
        if rule.monthly_cap_sar is not None:
            value = min(value, rule.monthly_cap_sar)
        earned[rule_key] = value
    return earned


def _offer_is_valid(
    offer: OfferInfo,
    card: CardInfo,
    merchant: Optional[MerchantInfo],
    amount: Decimal,
    today: date,
) -> bool:
    if merchant is None or offer.merchant_id != merchant.id:
        return False
    if offer.status != "approved":
        return False
    if card.id not in offer.card_ids:
        return False
    if not (offer.start_date <= today <= offer.end_date):  # both days included
        return False
    if offer.min_spend_sar is not None and amount < offer.min_spend_sar:
        return False
    return True


def _round_down(value: Decimal) -> Decimal:
    return value.quantize(HALALA, rounding=ROUND_DOWN)


# --------------------------------------------------------------------------
# The reason shown to the user
# --------------------------------------------------------------------------


def _format_percent(value: Decimal) -> str:
    """Decimal("5.00") -> "5", Decimal("2.50") -> "2.5"."""
    return format(value.normalize(), "f")


def _build_reason(outcome: _Outcome, plan: _CashbackPlan, amount: Decimal) -> str:
    offer = outcome.offer
    if offer is None:
        return _cashback_reason(plan, amount)

    rate = _format_percent(offer.discount_percent)
    discount_text = f"عرض خصم {rate}% ({outcome.discount} ريال)"
    if not offer.stacks_with_cashback:
        return f"{discount_text} بدلاً من الكاش باك"
    if outcome.cashback > ZERO:
        return f"{discount_text} + كاش باك {outcome.cashback} ريال"
    return f"{discount_text}، بدون كاش باك إضافي"


def _cashback_reason(plan: _CashbackPlan, amount: Decimal) -> str:
    """Explain a result that used no offer."""
    if plan.excluded:
        return "هذه العملية مستثناة من الكاش باك في هذه البطاقة"
    if plan.rule is None:
        return "لا يوجد كاش باك على هذه الفئة في هذه البطاقة"

    rate = _format_percent(plan.rule.rate_percent)
    kind = "أساسي" if plan.rule.category is None else "على هذه الفئة"
    text = f"كاش باك {rate}% {kind}"
    cap_left = plan.cap_left
    if cap_left is not None and cap_left <= ZERO:
        return f"{text}، لكن السقف الشهري مستهلك بالكامل"
    if cap_left is not None and plan.uncapped_cashback_for(amount) > cap_left:
        return f"{text}، لكن المتبقي من السقف الشهري {_round_down(cap_left)} ريال فقط"
    return text
