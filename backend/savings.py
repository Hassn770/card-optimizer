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

A card that asks for a minimum spend a month pays nothing below it. For one
purchase the engine can only state that condition; here the month is known, so
it is applied.

The pages do the same sums in the browser (frontend/js/engine.js), so that the
numbers follow the slider under the finger. tests/test_engine_parity.py runs
both on the real cards and fails if they ever disagree.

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


def _meets_minimum(card: CardInfo, month_total: Decimal) -> bool:
    return card.min_monthly_spend_sar is None or month_total >= card.min_monthly_spend_sar


def one_card_month(card: CardInfo, monthly_spending: Mapping[str, Decimal]) -> Decimal:
    """What the month returns if this one card pays for everything. Below the
    card's minimum it returns nothing, but the bank still takes its fee on
    purchases abroad, so the month can end below zero."""
    spending = _ordered(monthly_spending)
    month_total = _total(spending)
    pays = _meets_minimum(card, month_total)
    returned = ZERO
    spent: dict[str, Decimal] = {}
    for category, amount in spending:
        result = recommend(
            _category_merchant(category), amount, [card], [], {card.id: spent}, _NO_DATE,
            # One card pays for everything, so the whole budget sets its tier.
            tier_basis_sar=month_total,
        )[0]
        returned += result.amount_returned_sar if pays else -result.foreign_fee_sar
        # Remember the spending, so later categories see the caps being used.
        spent[category] = spent.get(category, ZERO) + amount
    return returned


def _split(
    cards: Sequence[CardInfo], spending: list[tuple[str, Decimal]]
) -> tuple[list[CategorySaving], dict[int, Decimal]]:
    """Each category on the card the engine ranks first, and what that puts on
    every card."""
    spent_by_card: dict[int, dict[str, Decimal]] = {card.id: {} for card in cards}
    by_category = []
    for category, amount in spending:
        # Tiered rates see only what was already put on that card: the split
        # between cards is not known in advance, so this never overstates.
        ranked = recommend(
            _category_merchant(category), amount, cards, [], spent_by_card, _NO_DATE
        )
        best = ranked[0] if ranked and ranked[0].amount_returned_sar > 0 else None
        if best is not None:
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
    totals = {card_id: sum(spent.values(), ZERO) for card_id, spent in spent_by_card.items()}
    return by_category, totals


def _best_split(
    cards: Sequence[CardInfo], spending: list[tuple[str, Decimal]]
) -> list[CategorySaving]:
    """_split, without the cards that would end the month below their minimum.

    Such a card pays nothing, so its share goes to the others. One card leaves
    at a time, the one that would have returned least: what it gives up can be
    what lifts another card over its own minimum.
    """
    usable = list(cards)
    while True:
        by_category, on_card = _split(usable, spending)
        short = [
            card for card in usable
            if on_card[card.id] > 0 and not _meets_minimum(card, on_card[card.id])
        ]
        if not short:
            return by_category
        returned = {card.id: ZERO for card in short}
        for item in by_category:
            if item.best_card_id in returned:
                returned[item.best_card_id] += item.returned_sar
        usable.remove(min(short, key=lambda card: (returned[card.id], card.id)))


def monthly_saving(
    cards: Sequence[CardInfo], monthly_spending: Mapping[str, Decimal]
) -> MonthlySaving:
    # --- optimized: for each category, the best of the user's cards ---
    by_category = _best_split(cards, _ordered(monthly_spending))
    optimized = sum((item.returned_sar for item in by_category), ZERO)

    # --- baseline: the average of "one card for everything" ---
    single_card_totals = {card.id: one_card_month(card, monthly_spending) for card in cards}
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
