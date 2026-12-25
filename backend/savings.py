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

Many credit cards pay nothing on what goes above the credit limit in a month,
even for someone who pays the card off halfway and uses it again. When the
limit is known, that part of the month is left out.

A card that lets its owner choose which kind of spending gets the high rate is
counted in the best order for this month.

The pages do the same sums in the browser (frontend/js/engine.js), so that the
numbers follow the slider under the finger. tests/test_engine_parity.py runs
both on the real cards and fails if they ever disagree.

Pure functions: no database, no clock.
"""

from dataclasses import dataclass, replace
from datetime import date
from decimal import ROUND_DOWN, Decimal
from itertools import permutations
from typing import Mapping, Optional, Sequence

from backend.recommend import (
    CardInfo,
    MerchantInfo,
    Recommendation,
    arranged,
    counts_toward_limit,
    evaluate_card,
    recommend,
    rule_for,
)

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


def arrangements(card: CardInfo, spending: list[tuple[str, Decimal]]) -> list[CardInfo]:
    """The card in every order its owner can give the kinds it lets them choose,
    or just the card. Only kinds with spending count, and they get the highest
    of the rates: a higher rate never pays less."""
    if card.choice is None:
        return [card]
    kinds = []
    for category, _ in spending:
        rule = rule_for(card, category)
        if rule is not None and rule.category in card.choice.categories:
            kinds.append(rule.category)
    kinds = list(dict.fromkeys(kinds))  # food delivery uses the rate of dining
    rates = sorted(card.choice.rates, reverse=True)[: len(kinds)]
    orders = sorted(set(permutations(rates)), reverse=True)
    return [arranged(card, dict(zip(kinds, order))) for order in orders]


def _rooms(
    card: CardInfo, spending: list[tuple[str, Decimal]], credit_limit: Optional[Decimal]
) -> list[Optional[Decimal]]:
    """How much of each kind of spending still earns, on a card that pays nothing
    above its credit limit. Which purchases come first in a month is not known,
    so every kind gets its share of the limit."""
    counted = _total([item for item in spending if counts_toward_limit(card, item[0])])
    if credit_limit is None or counted <= credit_limit:
        return [None] * len(spending)
    return [
        _round_down(amount * credit_limit / counted)
        if counts_toward_limit(card, category)
        else None
        for category, amount in spending
    ]


def _on_one_card(
    card: CardInfo, spending: list[tuple[str, Decimal]], credit_limit: Optional[Decimal]
) -> list[Decimal]:
    """What each kind of the month returns with all of it on this card. Below the
    card's minimum it returns nothing, but the bank still takes its fee on
    purchases abroad, so the month can end below zero."""
    month_total = _total(spending)
    pays = _meets_minimum(card, month_total)
    returned = []
    spent: dict[str, Decimal] = {}
    for (category, amount), room in zip(spending, _rooms(card, spending, credit_limit)):
        result = evaluate_card(
            card, _category_merchant(category), amount, [], spent, _NO_DATE,
            # One card pays for everything, so the whole budget sets its tier.
            tier_basis_sar=month_total,
            room=room,
        )
        returned.append(result.amount_returned_sar if pays else -result.foreign_fee_sar)
        # Remember what earned, so later categories see the caps being used.
        spent[category] = amount if room is None else room
    return returned


def one_card_month(
    card: CardInfo,
    monthly_spending: Mapping[str, Decimal],
    credit_limit_sar: Optional[Decimal] = None,
) -> Decimal:
    """What the month returns if this one card pays for everything."""
    spending = _ordered(monthly_spending)
    return max(
        sum(_on_one_card(version, spending, credit_limit_sar), ZERO)
        for version in arrangements(card, spending)
    )


def _split(
    cards: Sequence[CardInfo],
    spending: list[tuple[str, Decimal]],
    credit_limit: Optional[Decimal],
) -> tuple[list[CategorySaving], dict[int, Decimal]]:
    """Each category on the card the engine ranks first, and what that puts on
    every card."""
    spent_by_card: dict[int, dict[str, Decimal]] = {card.id: {} for card in cards}
    by_category = []
    for category, amount in spending:
        # Tiered rates see only what was already put on that card: the split
        # between cards is not known in advance, so this never overstates.
        ranked = recommend(
            _category_merchant(category), amount, cards, [], spent_by_card, _NO_DATE, credit_limit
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
    # So far the kinds that came first filled a card up to its credit limit. The
    # figures of such a card are those of a month on it, as one_card_month() has.
    for card in cards:
        own = _ordered(spent_by_card[card.id])
        if any(room is not None for room in _rooms(card, own, credit_limit)):
            returned = dict(zip((kind for kind, _ in own), _on_one_card(card, own, credit_limit)))
            by_category = [
                replace(item, returned_sar=returned[item.category])
                if item.best_card_id == card.id
                else item
                for item in by_category
            ]
    totals = {card_id: sum(spent.values(), ZERO) for card_id, spent in spent_by_card.items()}
    return by_category, totals


def _returned(by_category: list[CategorySaving]) -> Decimal:
    return sum((item.returned_sar for item in by_category), ZERO)


def _split_without_the_short(
    cards: Sequence[CardInfo],
    spending: list[tuple[str, Decimal]],
    credit_limit: Optional[Decimal],
) -> list[CategorySaving]:
    """_split, without the cards that would end the month below their minimum.

    Such a card pays nothing, so its share goes to the others. One card leaves
    at a time, the one that would have returned least: what it gives up can be
    what lifts another card over its own minimum.
    """
    usable = list(cards)
    while True:
        by_category, on_card = _split(usable, spending, credit_limit)
        short = [
            card for card in usable
            if on_card[card.id] > 0 and not _meets_minimum(card, on_card[card.id])
        ]
        if not short:
            return by_category
        returned = {
            card.id: _returned([item for item in by_category if item.best_card_id == card.id])
            for card in short
        }
        usable.remove(min(short, key=lambda card: (returned[card.id], card.id)))


def _best_split(
    cards: Sequence[CardInfo],
    spending: list[tuple[str, Decimal]],
    credit_limit: Optional[Decimal],
) -> list[CategorySaving]:
    """The split, with every card that lets its owner choose set in the order
    that pays most next to the others."""
    versions = [arrangements(card, spending) for card in sorted(cards, key=lambda c: c.id)]
    chosen = [first for first, *_ in versions]
    best = _split_without_the_short(chosen, spending, credit_limit)
    for place, (_, *others) in enumerate(versions):
        for version in others:
            tried = [*chosen[:place], version, *chosen[place + 1:]]
            by_category = _split_without_the_short(tried, spending, credit_limit)
            if _returned(by_category) > _returned(best):
                chosen, best = tried, by_category
    return best


def monthly_saving(
    cards: Sequence[CardInfo],
    monthly_spending: Mapping[str, Decimal],
    credit_limit_sar: Optional[Decimal] = None,
) -> MonthlySaving:
    """credit_limit_sar: the limit of each of the cards, when it is known."""
    # --- optimized: for each category, the best of the user's cards ---
    by_category = _best_split(cards, _ordered(monthly_spending), credit_limit_sar)
    optimized = _returned(by_category)

    # --- baseline: the average of "one card for everything" ---
    single_card_totals = {
        card.id: one_card_month(card, monthly_spending, credit_limit_sar) for card in cards
    }
    baseline = ZERO
    if single_card_totals:
        baseline = _round_down(
            sum(single_card_totals.values(), ZERO) / len(single_card_totals)
        )

    # Never negative. With one card, or when one card is best everywhere,
    # optimized equals the baseline, unless its best kind alone reaches the
    # credit limit: then keeping the rest off that card returns more.
    saving = max(ZERO, optimized - baseline)
    return MonthlySaving(
        optimized_sar=optimized,
        baseline_sar=baseline,
        saving_sar=saving,
        yearly_saving_sar=saving * 12,
        by_category=by_category,
        single_card_totals=single_card_totals,
    )
