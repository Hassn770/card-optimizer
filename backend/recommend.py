"""Recommendation engine: rank the user's cards for one purchase.

recommend() is a pure function. Everything it needs is passed in as plain
data objects, it never touches the database or the clock, and the same input
always gives the same output. That is what makes it easy to test.

All money is Decimal. Amounts shown to the user are rounded DOWN to the
halala, so the app never promises more than the bank pays.
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_DOWN, ROUND_UP, Decimal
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
    name: Optional[str] = None  # English name, for rules on named merchants


# When a card has no rule for a category, try this wider one before the base
# rate. Delivery apps are dining to most banks (MCC 5814); only some cards
# give them a rate of their own.
CATEGORY_FALLBACK = {
    "food_delivery": "dining",
    "ride_hailing": "travel",
    "public_transport": "travel",
}


@dataclass(frozen=True)
class RuleInfo:
    category: Optional[str]  # None = the card's base rate
    rate_percent: Decimal
    monthly_cap_sar: Optional[Decimal] = None  # None = no cap on this rule
    per_transaction_cap_sar: Optional[Decimal] = None  # most cashback per purchase
    min_transaction_sar: Optional[Decimal] = None  # smaller purchases skip this rule
    cap_group: Optional[str] = None  # rules with the same group share one cap
    # ((min monthly spend, rate), ...): the rate depends on the card's total
    # spending this month. Empty = rate_percent always. A tier may carry a
    # third value, its own monthly cap: (min spend, rate, cap). That cap then
    # replaces monthly_cap_sar while the month's total is in that tier.
    tiers: tuple = ()
    # Lower-case English merchant names. Non-empty = this rule applies only to
    # these merchants, before any category rule.
    merchants: frozenset = frozenset()
    # Points earned per riyal, for a points card whose bank does not publish
    # what a point is worth. Its rate_percent is then 0: the app cannot turn
    # the points into riyals, so it reports the points instead.
    points_per_sar: Optional[Decimal] = None


@dataclass(frozen=True)
class CardInfo:
    id: int
    name: str
    rules: Sequence[RuleInfo] = ()
    total_monthly_cap_sar: Optional[Decimal] = None  # None = no card-level cap
    # ((min monthly spend, cap), ...): a card-level cap that rises with the
    # month's total spending. It replaces total_monthly_cap_sar from each
    # threshold up. Empty = total_monthly_cap_sar always.
    total_cap_tiers: tuple = ()
    excluded_mccs: frozenset = frozenset()
    excluded_categories: frozenset = frozenset()
    # Cashback is paid only if the card's total spending this month reaches
    # this amount. None = no such condition.
    min_monthly_spend_sar: Optional[Decimal] = None
    # Fee on purchases abroad, in percent. It is subtracted from what an
    # international purchase returns, so a 1% cashback card with a 2% fee
    # shows a loss instead of a gain.
    foreign_fee_percent: Decimal = Decimal("0")
    # "points": the rates are the cash value of the points earned.
    reward_type: str = "cashback"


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
    amount_returned_sar: Decimal  # cashback_sar + discount_sar - foreign_fee_sar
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
    foreign_fee_sar: Decimal = Decimal("0.00")
    # Points earned when the bank does not publish a point's value in riyals.
    # None for cashback cards and for points cards with a known value.
    points_earned: Optional[Decimal] = None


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
    tier_basis_sar: Optional[Decimal] = None,
) -> list[Recommendation]:
    """Rank cards by the amount returned on this purchase, best first.

    merchant          None when the merchant is not in our list.
    spent_this_month  card id -> {category code -> SAR already spent this
                      month}. A missing card or category counts as zero.
    today             passed in, not read from the clock, so tests can pick
                      any date.
    tier_basis_sar    the month's total spending to use for tiered rates when
                      it is known in advance (the savings calculator knows the
                      whole monthly budget). None = spent so far + this purchase.
    """
    amount_sar = Decimal(amount_sar)
    if amount_sar <= ZERO:
        raise ValueError("amount_sar must be greater than zero")

    results = []
    for card in cards:
        spent = spent_this_month.get(card.id, {})
        results.append(
            _evaluate_card(card, merchant, amount_sar, offers, spent, today, tier_basis_sar)
        )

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
    tier_basis_sar: Optional[Decimal] = None,
) -> Recommendation:
    """Work out the best outcome for one card."""
    cashback_plan = _CashbackPlan(card, merchant, spent, amount, tier_basis_sar)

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

    foreign_fee = ZERO
    if merchant is not None and merchant.category == "international":
        foreign_fee = (amount * card.foreign_fee_percent / HUNDRED).quantize(
            HALALA, rounding=ROUND_UP  # a fee: never show less than the bank charges
        )
    reason = _build_reason(best, cashback_plan, amount)
    if card.reward_type == "points":
        reason = reason.replace("الكاش باك", "النقاط")
        reason = reason.replace("كاش باك", "نقاط تعادل نقداً")
    points_earned = _unvalued_points(cashback_plan, amount)
    if points_earned is not None:
        reason = (
            f"تكسب {_format_money(points_earned)} نقطة، والبنك لا ينشر قيمة النقطة بالريال"
            if points_earned > ZERO
            else "لا تكسب نقاطاً على هذه العملية"
        )
    elif card.reward_type == "none":
        reason = "هذه البطاقة لا تعطي كاش باك ولا نقاط"
    if foreign_fee > ZERO:
        reason += f"، ناقص رسوم العمليات الدولية {foreign_fee} ريال"

    return Recommendation(
        card_id=card.id,
        card_name=card.name,
        amount_returned_sar=best.total - foreign_fee,
        cashback_sar=best.cashback,
        discount_sar=best.discount,
        reason=reason,
        applied_rule=cashback_plan.rule_label if best.cashback > ZERO else None,
        applied_offer_id=best.offer.id if best.offer else None,
        offer_end_date=best.offer.end_date if best.offer else None,
        promo_code=best.offer.promo_code if best.offer else None,
        is_estimated=merchant is None or merchant.classification_source == "estimated",
        merchant_known=merchant is not None,
        foreign_fee_sar=foreign_fee,
        points_earned=points_earned,
        conditions=(
            _conditions(card, spent, amount, cashback_plan)
            if best.cashback > ZERO or (cashback_plan.rule and cashback_plan.rule.tiers)
            else ()
        ),
    )


def _unvalued_points(plan: "_CashbackPlan", amount: Decimal) -> Optional[Decimal]:
    """Points for this purchase when the card's points have no published value.

    Caps on points are not applied: they are rare and stated in points, not riyals.
    """
    rule = plan.rule
    if rule is None or rule.points_per_sar is None:
        return None
    if plan.excluded:
        return ZERO
    return (amount * rule.points_per_sar).quantize(HALALA, rounding=ROUND_DOWN)


def _conditions(
    card: CardInfo, spent: Mapping[str, Decimal], amount: Decimal, plan: "_CashbackPlan"
) -> tuple:
    """Conditions the user should know: tiers and a minimum monthly spend."""
    notes = []
    if plan.rule is not None and plan.rule.tiers:
        notes.append(
            "النسبة تعتمد على مجموع صرفك الشهري على البطاقة: حسبناها على "
            f"{_format_money(plan.month_total)} ريال (المسجّل مع هذه العملية)، "
            "والبنك يحسبها على مجموع الشهر كاملاً"
        )
    return tuple(notes) + _min_spend_condition(card, spent, amount)


def _min_spend_condition(card: CardInfo, spent: Mapping[str, Decimal], amount: Decimal) -> tuple:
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

    Built once per card: which rule applies, at which rate, and how much cap
    is left. Then cashback_for(amount) can be asked more than once (with and
    without an offer's discount).

    Real card terms this handles (each one seen in a Saudi bank's T&C):
    - a rule for named merchants only (10% on noon and Namshi);
    - a category that falls back to a wider one when the card has no rule for
      it (food delivery apps count as dining on most cards);
    - a minimum amount per purchase (10% only on purchases of 50 SAR or more);
    - a cap per purchase (0.30% on fuel, at most 0.25 SAR per purchase);
    - tiers: the rate depends on the card's total spending this month;
    - one monthly cap shared by several rules (restaurants and delivery apps).
    """

    def __init__(
        self,
        card: CardInfo,
        merchant: Optional[MerchantInfo],
        spent: Mapping[str, Decimal],
        amount: Decimal,
        tier_basis_sar: Optional[Decimal] = None,
    ):
        self.excluded = merchant is not None and (
            (merchant.mcc is not None and merchant.mcc in card.excluded_mccs)
            or merchant.category in card.excluded_categories
        )
        # The card's total this month, this purchase included: tiers use it.
        self.month_total = sum((Decimal(v) for v in spent.values()), ZERO) + amount
        if tier_basis_sar is not None:
            self.month_total = max(self.month_total, Decimal(tier_basis_sar))

        self.rule: Optional[RuleInfo] = _pick_rule(card, merchant, amount)
        self.rate: Decimal = _rate_of(self.rule, self.month_total) if self.rule else ZERO

        # How much cashback each rule (or shared-cap group) already paid.
        earned_by_group = _earned_this_month(card, spent, self.month_total)
        earned_total = sum(earned_by_group.values(), ZERO)
        card_cap = _card_cap_of(card, self.month_total)
        if card_cap is not None:
            earned_total = min(earned_total, card_cap)

        # None means "no limit".
        self.rule_cap_left: Optional[Decimal] = None
        rule_cap = _cap_of(self.rule, self.month_total) if self.rule is not None else None
        if rule_cap is not None:
            earned = earned_by_group.get(_cap_key(self.rule), ZERO)
            self.rule_cap_left = max(ZERO, rule_cap - earned)

        self.card_cap_left: Optional[Decimal] = None
        if card_cap is not None:
            self.card_cap_left = max(ZERO, card_cap - earned_total)

    @property
    def rule_label(self) -> Optional[str]:
        if self.rule is None:
            return None
        if self.rule.merchants:
            return "merchant"
        return self.rule.category or "base"

    @property
    def cap_left(self) -> Optional[Decimal]:
        """The tighter of the two caps, or None if neither exists."""
        caps = [cap for cap in (self.rule_cap_left, self.card_cap_left) if cap is not None]
        return min(caps) if caps else None

    def uncapped_cashback_for(self, amount: Decimal) -> Decimal:
        if self.excluded or self.rule is None:
            return ZERO
        cashback = amount * self.rate / HUNDRED
        if self.rule.per_transaction_cap_sar is not None:
            cashback = min(cashback, self.rule.per_transaction_cap_sar)
        return _round_down(cashback)

    def cashback_for(self, amount: Decimal) -> Decimal:
        cashback = self.uncapped_cashback_for(amount)
        if self.cap_left is not None:
            cashback = min(cashback, self.cap_left)
        return _round_down(max(ZERO, cashback))


def _rule_applies(rule: RuleInfo, amount: Optional[Decimal]) -> bool:
    """False when the purchase is below the rule's minimum per purchase."""
    if amount is None or rule.min_transaction_sar is None:
        return True
    return amount >= rule.min_transaction_sar


def _category_rule(card: CardInfo, category: Optional[str], amount: Optional[Decimal]):
    """The card's rule for this category, its fallback category, or the base rule."""
    plain = [rule for rule in card.rules if not rule.merchants]
    candidates = []
    while category is not None:
        candidates.append(category)
        category = CATEGORY_FALLBACK.get(category)
    candidates.append(None)  # the base rule
    for wanted in candidates:
        for rule in plain:
            if rule.category == wanted and _rule_applies(rule, amount):
                return rule
    return None


def _pick_rule(
    card: CardInfo, merchant: Optional[MerchantInfo], amount: Decimal
) -> Optional[RuleInfo]:
    if merchant is not None and merchant.name:
        name = merchant.name.strip().lower()
        for rule in card.rules:
            if rule.merchants and name in rule.merchants and _rule_applies(rule, amount):
                return rule
    return _category_rule(card, merchant.category if merchant else None, amount)


def _rate_of(rule: RuleInfo, month_total: Decimal) -> Decimal:
    """The rule's rate, or for a tiered rule the tier this month's total reaches."""
    if not rule.tiers:
        return rule.rate_percent
    rate = ZERO
    for tier in sorted(rule.tiers, key=lambda t: t[0]):
        if month_total >= tier[0]:
            rate = tier[1]
    return rate


def _cap_of(rule: RuleInfo, month_total: Decimal) -> Optional[Decimal]:
    """The rule's monthly cap, or the cap of the tier this month's total reaches."""
    cap = rule.monthly_cap_sar
    for tier in sorted(rule.tiers, key=lambda t: t[0]):
        if month_total >= tier[0] and len(tier) > 2 and tier[2] is not None:
            cap = tier[2]
    return cap


def _card_cap_of(card: CardInfo, month_total: Decimal) -> Optional[Decimal]:
    """The card-level cap, raised by the tier this month's total reaches."""
    cap = card.total_monthly_cap_sar
    for minimum, tier_cap in sorted(card.total_cap_tiers, key=lambda t: t[0]):
        if month_total >= minimum:
            cap = tier_cap
    return cap


def _cap_key(rule: RuleInfo):
    """Rules in the same cap group share one monthly cap."""
    if rule.cap_group:
        return ("group", rule.cap_group)
    return ("rule", rule.category, rule.merchants)


def _earned_this_month(
    card: CardInfo, spent: Mapping[str, Decimal], month_total: Decimal
) -> dict:
    """Cashback already earned this month, per cap key.

    Spending is recorded per category, so it is matched to the rule that
    category would use. Spending at merchants with their own rule cannot be
    told apart from the rest of its category, so it counts toward the
    category's rule: an estimate, never above the real figure for the cap
    that matters most (the category's).
    Spending in an excluded category earned nothing.
    """
    earned: dict = {}
    for category, amount in spent.items():
        if category in card.excluded_categories:
            continue
        rule = _category_rule(card, category, None)
        if rule is None:
            continue  # no rule for it and no base rule: nothing was earned
        value = Decimal(amount) * _rate_of(rule, month_total) / HUNDRED
        if rule.per_transaction_cap_sar is not None:
            continue  # capped per purchase: the number of purchases is unknown
        key = _cap_key(rule)
        earned[key] = earned.get(key, ZERO) + value

    for rule in card.rules:
        key = _cap_key(rule)
        cap = _cap_of(rule, month_total)
        if key in earned and cap is not None:
            earned[key] = min(earned[key], cap)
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
    if plan.rate <= ZERO:
        return "لا كاش باك على هذه العملية بمستوى صرفك الشهري الحالي"

    rate = _format_percent(plan.rate)
    if plan.rule.merchants:
        kind = "على هذا المتجر"
    elif plan.rule.category is None:
        kind = "أساسي"
    else:
        kind = "على هذه الفئة"
    text = f"كاش باك {rate}% {kind}"
    per_purchase = plan.rule.per_transaction_cap_sar
    if per_purchase is not None and amount * plan.rate / HUNDRED > per_purchase:
        text += f" بحد أقصى {_format_money(per_purchase)} ريال للعملية"
    cap_left = plan.cap_left
    if cap_left is not None and cap_left <= ZERO:
        return f"{text}، لكن السقف الشهري مستهلك بالكامل"
    if cap_left is not None and plan.uncapped_cashback_for(amount) > cap_left:
        return f"{text}، لكن المتبقي من السقف الشهري {_round_down(cap_left)} ريال فقط"
    return text
