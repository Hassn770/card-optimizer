"""Savings calculator: how much does choosing the right card earn?

Two questions, both answered with the Day 6 recommend() function, so there is
one set of cashback rules in the project, not two.

Per purchase:
    recommended card's return - average return of the user's other cards.

Per month, given what the user spends in each category:
    optimized   = always paying with the card the engine ranks first
    baseline    = the average of "use only this one card for everything",
                  taken over all the user's cards
    saving      = optimized - baseline

Monthly figures ignore time-limited offers: an offer belongs to one merchant
and a few weeks, and a monthly budget per category knows neither. So the
monthly number is cashback only and is, if anything, an underestimate.

Pure functions: no database, no clock.
"""

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_DOWN, Decimal
from typing import Mapping, Optional, Sequence

from backend.recommend import CardInfo, MerchantInfo, Recommendation, recommend

HALALA = Decimal("0.01")
ZERO = Decimal("0.00")
# recommend() needs a date to check offers; no offers are passed, so any works.
_NO_DATE = date(2000, 1, 1)


def _round_down(value: Decimal) -> Decimal:
    return value.quantize(HALALA, rounding=ROUND_DOWN)


def purchase_saving(results: Sequence[Recommendation]) -> Optional[Decimal]:
    """Best card's return minus the average of the other cards.

    results: the ranked list from recommend(). None when the user has fewer
    than two cards, because there is nothing to compare with.
    """
    if len(results) < 2:
        return None
    best, others = results[0], results[1:]
    average = sum((r.amount_returned_sar for r in others), ZERO) / len(others)
    return _round_down(best.amount_returned_sar - average)


@dataclass(frozen=True)
class CategorySaving:
    category: str
    spending_sar: Decimal
    best_card_id: Optional[int]  # None if no card returns anything
    returned_sar: Decimal


@dataclass(frozen=True)
class MonthlySaving:
    optimized_sar: Decimal
    baseline_sar: Decimal
    saving_sar: Decimal
    yearly_saving_sar: Decimal
    by_category: list[CategorySaving]
    single_card_totals: dict[int, Decimal]  # card id -> return if used alone


def _category_merchant(category: str) -> MerchantInfo:
    """A stand-in merchant: "some shop in this category"."""
    return MerchantInfo(id=0, category=category, mcc=None, classification_source="official")


def _ordered(monthly_spending: Mapping[str, Decimal]) -> list[tuple[str, Decimal]]:
    """Largest spending first, then by name: a fixed order, so results repeat.

    The order matters when a card has a total monthly cap: whichever category
    is counted first uses the cap first.
    """
    items = [(c, Decimal(a)) for c, a in monthly_spending.items() if Decimal(a) > 0]
    return sorted(items, key=lambda item: (-item[1], item[0]))


def _total(spending: list[tuple[str, Decimal]]) -> Decimal:
    return sum((amount for _, amount in spending), Decimal("0"))


def _single_card_total(card: CardInfo, spending: list[tuple[str, Decimal]]) -> Decimal:
    """Cashback for the month if this one card pays for everything."""
    total = ZERO
    spent: dict[str, Decimal] = {}
    for category, amount in spending:
        result = recommend(
            _category_merchant(category), amount, [card], [], {card.id: spent}, _NO_DATE,
            # One card pays for everything, so the whole budget sets its tier.
            tier_basis_sar=_total(spending),
        )[0]
        total += result.amount_returned_sar
        # Remember the spending, so later categories see the caps being used.
        spent[category] = spent.get(category, ZERO) + amount
    return total


def monthly_saving(
    cards: Sequence[CardInfo], monthly_spending: Mapping[str, Decimal]
) -> MonthlySaving:
    spending = _ordered(monthly_spending)

    # --- optimized: for each category, the card the engine ranks first ---
    spent_by_card: dict[int, dict[str, Decimal]] = {card.id: {} for card in cards}
    by_category = []
    optimized = ZERO
    for category, amount in spending:
        # Tiered rates see only what was already put on that card: the split
        # between cards is not known in advance, so this never overstates.
        ranked = recommend(
            _category_merchant(category), amount, cards, [], spent_by_card, _NO_DATE
        )
        best = ranked[0] if ranked and ranked[0].amount_returned_sar > 0 else None
        if best is not None:
            optimized += best.amount_returned_sar
            card_spent = spent_by_card[best.card_id]
            card_spent[category] = card_spent.get(category, ZERO) + amount
        by_category.append(
            CategorySaving(
                category=category,
                spending_sar=amount,
                best_card_id=best.card_id if best else None,
                returned_sar=best.amount_returned_sar if best else ZERO,
            )
        )

    # --- baseline: the average of "one card for everything" ---
    single_card_totals = {card.id: _single_card_total(card, spending) for card in cards}
    baseline = ZERO
    if single_card_totals:
        baseline = _round_down(
            sum(single_card_totals.values(), ZERO) / len(single_card_totals)
        )

    # Never negative: with one card, or when one card is best everywhere,
    # optimized equals the baseline.
    saving = max(ZERO, optimized - baseline)
    return MonthlySaving(
        optimized_sar=optimized,
        baseline_sar=baseline,
        saving_sar=saving,
        yearly_saving_sar=saving * 12,
        by_category=by_category,
        single_card_totals=single_card_totals,
    )
