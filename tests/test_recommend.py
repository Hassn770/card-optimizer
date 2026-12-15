"""Tests for the recommendation engine.

Run from the project root:
    pytest                                  all tests
    pytest -v                               one line per test
    pytest --cov=backend.recommend --cov-report=term-missing    with coverage

All data here is fake. Each test builds the smallest situation that shows one
rule, and states the expected number worked out by hand in a comment.
"""

from datetime import date
from decimal import Decimal as D

import pytest

from backend.recommend import (
    CardInfo,
    MerchantInfo,
    OfferInfo,
    RuleInfo,
    recommend,
)

TODAY = date(2026, 11, 15)
MONTH_START = date(2026, 11, 1)
MONTH_END = date(2026, 11, 30)


# --------------------------------------------------------------------------
# Fixtures: shared fake data
# --------------------------------------------------------------------------


@pytest.fixture
def restaurant():
    """A merchant whose category has been confirmed by users."""
    return MerchantInfo(id=1, category="dining", mcc="5812", classification_source="confirmed")


@pytest.fixture
def estimated_restaurant():
    """Same merchant, but its category is still our guess."""
    return MerchantInfo(id=1, category="dining", mcc="5812", classification_source="estimated")


@pytest.fixture
def dining_card():
    """5% on dining capped at 100 SAR a month, 1% on everything else."""
    return CardInfo(
        id=1,
        name="Dining Card",
        rules=[
            RuleInfo(category="dining", rate_percent=D("5"), monthly_cap_sar=D("100")),
            RuleInfo(category=None, rate_percent=D("1")),
        ],
    )


@pytest.fixture
def flat_card():
    """2% on everything, no caps."""
    return CardInfo(
        id=2,
        name="Flat Card",
        rules=[RuleInfo(category=None, rate_percent=D("2"))],
    )


@pytest.fixture
def make_offer():
    """A factory: build an offer for the restaurant, overriding only what a test cares about."""

    def _make_offer(**overrides):
        values = dict(
            id=10,
            title="Fake offer",
            merchant_id=1,
            card_ids=frozenset({2}),  # the flat card
            discount_percent=D("10"),
            start_date=MONTH_START,
            end_date=MONTH_END,
            stacks_with_cashback=True,
        )
        values.update(overrides)
        return OfferInfo(**values)

    return _make_offer


def run(merchant, amount, cards, offers=(), spent=None, today=TODAY):
    """Shorter call for the tests."""
    return recommend(merchant, D(str(amount)), cards, offers, spent or {}, today)


# --------------------------------------------------------------------------
# Plain cashback
# --------------------------------------------------------------------------


def test_category_rate_beats_base_rate(restaurant, dining_card, flat_card):
    # 200 SAR: dining card 5% = 10.00, flat card 2% = 4.00
    results = run(restaurant, 200, [flat_card, dining_card])

    assert [r.card_id for r in results] == [1, 2]
    assert results[0].amount_returned_sar == D("10.00")
    assert results[0].applied_rule == "dining"
    assert results[1].amount_returned_sar == D("4.00")
    assert results[1].applied_rule == "base"


def test_base_rate_used_when_category_has_no_rule(dining_card):
    grocery = MerchantInfo(id=5, category="groceries", mcc="5411", classification_source="confirmed")

    results = run(grocery, 200, [dining_card])

    assert results[0].amount_returned_sar == D("2.00")  # 1% base
    assert results[0].applied_rule == "base"


def test_card_with_no_matching_rule_returns_zero(restaurant):
    fuel_only = CardInfo(id=3, name="Fuel Only", rules=[RuleInfo("fuel", D("5"))])

    results = run(restaurant, 200, [fuel_only])

    assert results[0].amount_returned_sar == D("0.00")
    assert results[0].applied_rule is None


def test_amount_is_rounded_down_to_the_halala(restaurant):
    card = CardInfo(id=3, name="Odd Rate", rules=[RuleInfo(None, D("1.5"))])

    results = run(restaurant, "33.33", [card])

    # 33.33 * 1.5% = 0.49995, rounded down, never up
    assert results[0].amount_returned_sar == D("0.49")


# --------------------------------------------------------------------------
# Monthly caps
# --------------------------------------------------------------------------


def test_card_with_partial_cap_left(restaurant, dining_card):
    # Already spent 1400 on dining -> earned 70 of the 100 cap -> 30 left.
    # This purchase would earn 1000 * 5% = 50, but only 30 fits.
    results = run(restaurant, 1000, [dining_card], spent={1: {"dining": D("1400")}})

    assert results[0].amount_returned_sar == D("30.00")
    assert "30.00" in results[0].reason


def test_card_already_at_monthly_cap(restaurant, dining_card):
    # Spent 5000 on dining -> 250 earned in theory, capped at 100 -> 0 left.
    results = run(restaurant, 1000, [dining_card], spent={1: {"dining": D("5000")}})

    assert results[0].amount_returned_sar == D("0.00")
    assert results[0].applied_rule is None


def test_capped_card_loses_to_uncapped_card(restaurant, dining_card, flat_card):
    # Dining card is at its cap (0). Flat card: 1000 * 2% = 20.
    results = run(
        restaurant, 1000, [dining_card, flat_card], spent={1: {"dining": D("5000")}}
    )

    assert [r.card_id for r in results] == [2, 1]


def test_spending_in_another_category_does_not_use_the_dining_cap(restaurant, dining_card):
    # 9000 spent on fuel earned base-rate cashback, which has its own (no) cap.
    results = run(restaurant, 1000, [dining_card], spent={1: {"fuel": D("9000")}})

    assert results[0].amount_returned_sar == D("50.00")


def test_card_level_total_cap_is_applied(restaurant):
    # Rules alone would allow 50, but the whole card is capped at 60 a month
    # and 45 is already earned (900 fuel * 5%), so only 15 is left.
    card = CardInfo(
        id=4,
        name="Total Cap Card",
        rules=[RuleInfo("dining", D("5")), RuleInfo("fuel", D("5"))],
        total_monthly_cap_sar=D("60"),
    )

    results = run(restaurant, 1000, [card], spent={4: {"fuel": D("900")}})

    assert results[0].amount_returned_sar == D("15.00")


def test_past_spending_in_excluded_category_does_not_use_the_cap(restaurant):
    # 5000 spent on excluded fuel earned nothing, so the full 50 cap is free.
    card = CardInfo(
        id=4,
        name="Excludes fuel",
        rules=[RuleInfo(None, D("1"), monthly_cap_sar=D("50"))],
        excluded_categories=frozenset({"fuel"}),
    )

    results = run(restaurant, 1000, [card], spent={4: {"fuel": D("5000")}})

    assert results[0].amount_returned_sar == D("10.00")


def test_past_spending_with_no_rule_does_not_use_the_total_cap(restaurant):
    # No fuel rule and no base rule: the 5000 fuel spend earned nothing.
    card = CardInfo(
        id=4,
        name="Dining only",
        rules=[RuleInfo("dining", D("5"))],
        total_monthly_cap_sar=D("60"),
    )

    results = run(restaurant, 1000, [card], spent={4: {"fuel": D("5000")}})

    assert results[0].amount_returned_sar == D("50.00")


# --------------------------------------------------------------------------
# Exclusions
# --------------------------------------------------------------------------


def test_excluded_mcc_returns_zero(restaurant):
    card = CardInfo(
        id=3,
        name="Excludes 5812",
        rules=[RuleInfo(None, D("2"))],
        excluded_mccs=frozenset({"5812"}),
    )

    results = run(restaurant, 500, [card])

    assert results[0].amount_returned_sar == D("0.00")
    assert "مستثناة" in results[0].reason


def test_excluded_category_returns_zero(restaurant):
    card = CardInfo(
        id=3,
        name="Excludes dining",
        rules=[RuleInfo(None, D("2"))],
        excluded_categories=frozenset({"dining"}),
    )

    results = run(restaurant, 500, [card])

    assert results[0].amount_returned_sar == D("0.00")


# --------------------------------------------------------------------------
# Offers: dates, minimum spend, maximum discount, status, eligibility
# --------------------------------------------------------------------------


def test_expired_offer_is_ignored(restaurant, flat_card, make_offer):
    offer = make_offer(start_date=date(2026, 10, 1), end_date=date(2026, 11, 14))

    results = run(restaurant, 200, [flat_card], [offer])

    assert results[0].applied_offer_id is None
    assert results[0].amount_returned_sar == D("4.00")  # cashback only


def test_offer_not_started_yet_is_ignored(restaurant, flat_card, make_offer):
    offer = make_offer(start_date=date(2026, 11, 16), end_date=MONTH_END)

    results = run(restaurant, 200, [flat_card], [offer])

    assert results[0].applied_offer_id is None


def test_offer_applies_on_its_first_and_last_day(restaurant, flat_card, make_offer):
    offer = make_offer(start_date=TODAY, end_date=TODAY)

    results = run(restaurant, 200, [flat_card], [offer])

    assert results[0].applied_offer_id == 10
    assert results[0].offer_end_date == TODAY


def test_amount_below_minimum_spend_ignores_offer(restaurant, flat_card, make_offer):
    offer = make_offer(min_spend_sar=D("300"))

    results = run(restaurant, "299.99", [flat_card], [offer])

    assert results[0].applied_offer_id is None


def test_amount_equal_to_minimum_spend_gets_offer(restaurant, flat_card, make_offer):
    offer = make_offer(min_spend_sar=D("300"))

    results = run(restaurant, 300, [flat_card], [offer])

    assert results[0].applied_offer_id == 10


def test_maximum_discount_limits_the_offer(restaurant, flat_card, make_offer):
    # 10% of 1000 = 100, limited to 30. Cashback on 970 * 2% = 19.40.
    offer = make_offer(max_discount_sar=D("30"))

    results = run(restaurant, 1000, [flat_card], [offer])

    assert results[0].discount_sar == D("30.00")
    assert results[0].cashback_sar == D("19.40")
    assert results[0].amount_returned_sar == D("49.40")


def test_offer_for_another_card_is_ignored(restaurant, dining_card, make_offer):
    offer = make_offer(card_ids=frozenset({2}))  # not the dining card (id 1)

    results = run(restaurant, 200, [dining_card], [offer])

    assert results[0].applied_offer_id is None


def test_offer_for_another_merchant_is_ignored(restaurant, flat_card, make_offer):
    offer = make_offer(merchant_id=999)

    results = run(restaurant, 200, [flat_card], [offer])

    assert results[0].applied_offer_id is None


def test_offer_pending_review_is_ignored(restaurant, flat_card, make_offer):
    offer = make_offer(status="pending_review")

    results = run(restaurant, 200, [flat_card], [offer])

    assert results[0].applied_offer_id is None


# --------------------------------------------------------------------------
# Offers: stacking
# --------------------------------------------------------------------------


def test_stacking_offer_adds_discount_and_cashback(restaurant, flat_card, make_offer):
    # Discount 10% of 400 = 40. Cashback on the 360 charged: 360 * 2% = 7.20.
    offer = make_offer(stacks_with_cashback=True, promo_code="FAKE10")

    results = run(restaurant, 400, [flat_card], [offer])

    assert results[0].discount_sar == D("40.00")
    assert results[0].cashback_sar == D("7.20")
    assert results[0].amount_returned_sar == D("47.20")
    assert results[0].promo_code == "FAKE10"


def test_non_stacking_offer_replaces_cashback(restaurant, flat_card, make_offer):
    # Discount 10% of 400 = 40, and no cashback on top. Cashback alone was 8.
    offer = make_offer(stacks_with_cashback=False)

    results = run(restaurant, 400, [flat_card], [offer])

    assert results[0].discount_sar == D("40.00")
    assert results[0].cashback_sar == D("0.00")
    assert results[0].amount_returned_sar == D("40.00")
    assert results[0].applied_rule is None


def test_non_stacking_offer_worse_than_cashback_is_not_used(
    restaurant, flat_card, make_offer
):
    # Offer 1% of 400 = 4. Cashback alone 2% = 8. Keep the cashback.
    offer = make_offer(stacks_with_cashback=False, discount_percent=D("1"))

    results = run(restaurant, 400, [flat_card], [offer])

    assert results[0].applied_offer_id is None
    assert results[0].amount_returned_sar == D("8.00")


def test_best_of_two_offers_is_chosen(restaurant, flat_card, make_offer):
    small = make_offer(id=10, discount_percent=D("5"), stacks_with_cashback=False)
    big = make_offer(id=11, discount_percent=D("15"), stacks_with_cashback=False)

    results = run(restaurant, 400, [flat_card], [small, big])

    assert results[0].applied_offer_id == 11
    assert results[0].amount_returned_sar == D("60.00")


def test_offer_still_applies_when_cashback_is_excluded(restaurant, make_offer):
    # The exclusion removes cashback only; the merchant discount remains.
    card = CardInfo(
        id=2,
        name="Excludes dining",
        rules=[RuleInfo(None, D("2"))],
        excluded_categories=frozenset({"dining"}),
    )
    offer = make_offer(stacks_with_cashback=True)

    results = run(restaurant, 400, [card], [offer])

    assert results[0].discount_sar == D("40.00")
    assert results[0].cashback_sar == D("0.00")


# --------------------------------------------------------------------------
# Merchant classification
# --------------------------------------------------------------------------


def test_unknown_merchant_uses_base_rate_and_is_flagged(dining_card, make_offer):
    results = run(None, 200, [dining_card], [make_offer(card_ids=frozenset({1}))])

    assert results[0].amount_returned_sar == D("2.00")  # 1% base, not 5% dining
    assert results[0].merchant_known is False
    assert results[0].is_estimated is True
    assert results[0].applied_offer_id is None


def test_estimated_classification_is_flagged(estimated_restaurant, dining_card):
    results = run(estimated_restaurant, 200, [dining_card])

    assert results[0].is_estimated is True
    assert results[0].amount_returned_sar == D("10.00")  # still calculated


def test_confirmed_classification_is_not_flagged(restaurant, dining_card):
    results = run(restaurant, 200, [dining_card])

    assert results[0].is_estimated is False
    assert results[0].merchant_known is True


# --------------------------------------------------------------------------
# Edge cases: no cards, ties, bad input, determinism
# --------------------------------------------------------------------------


def test_user_with_no_cards_gets_empty_list(restaurant):
    assert run(restaurant, 200, []) == []


def test_exact_tie_is_broken_by_lowest_card_id(restaurant):
    card_7 = CardInfo(id=7, name="Seven", rules=[RuleInfo(None, D("2"))])
    card_5 = CardInfo(id=5, name="Five", rules=[RuleInfo(None, D("2"))])

    first_order = run(restaurant, 100, [card_7, card_5])
    second_order = run(restaurant, 100, [card_5, card_7])

    assert first_order[0].amount_returned_sar == first_order[1].amount_returned_sar
    assert [r.card_id for r in first_order] == [5, 7]
    # The input order must not change the output order.
    assert [r.card_id for r in second_order] == [5, 7]


def test_tie_prefers_the_card_that_needs_no_offer(restaurant, make_offer):
    # Card 2 gets 8.00 only through an offer; card 9 gets 8.00 from cashback.
    offer_card = CardInfo(id=2, name="Needs Offer", rules=[])
    plain_card = CardInfo(id=9, name="Plain", rules=[RuleInfo(None, D("2"))])
    offer = make_offer(discount_percent=D("2"), stacks_with_cashback=False)

    results = run(restaurant, 400, [offer_card, plain_card], [offer])

    assert results[0].amount_returned_sar == results[1].amount_returned_sar == D("8.00")
    assert [r.card_id for r in results] == [9, 2]


@pytest.mark.parametrize("bad_amount", [0, -1, "-0.01"])
def test_zero_or_negative_amount_is_rejected(restaurant, flat_card, bad_amount):
    with pytest.raises(ValueError):
        run(restaurant, bad_amount, [flat_card])


def test_same_input_gives_same_output(restaurant, dining_card, flat_card, make_offer):
    arguments = (restaurant, 400, [dining_card, flat_card], [make_offer()])

    assert run(*arguments) == run(*arguments)


def test_every_result_has_a_reason(restaurant, dining_card, flat_card, make_offer):
    results = run(restaurant, 400, [dining_card, flat_card], [make_offer()])

    assert all(result.reason.strip() for result in results)


# --------------------------------------------------------------------------
# Card terms seen in real Saudi bank T&Cs (data/cards, verified 2026-11-29)
# --------------------------------------------------------------------------

DELIVERY_APP = MerchantInfo(
    id=7, category="food_delivery", mcc="5814", classification_source="estimated",
    name="HungerStation",
)
FUEL_STATION = MerchantInfo(id=8, category="fuel", mcc="5541", classification_source="estimated")
NOON = MerchantInfo(
    id=9, category="online_shopping", mcc="5969", classification_source="estimated", name="Noon"
)
GAMES = MerchantInfo(id=10, category="gaming", mcc="5816", classification_source="estimated")


def test_food_delivery_falls_back_to_the_dining_rule(dining_card):
    # The dining card has no delivery rule: delivery apps are dining to it.
    [result] = run(DELIVERY_APP, 100, [dining_card])
    assert result.amount_returned_sar == D("5.00")


def test_food_delivery_rule_beats_dining_when_the_card_has_one():
    card = CardInfo(id=3, name="Delivery", rules=[
        RuleInfo(category="dining", rate_percent=D("5")),
        RuleInfo(category="food_delivery", rate_percent=D("10")),
    ])
    [result] = run(DELIVERY_APP, 100, [card])
    assert result.amount_returned_sar == D("10.00")


def test_cap_per_purchase():
    # Al Rajhi: fuel 0.30%, at most 0.25 SAR per purchase.
    card = CardInfo(id=3, name="Fuel", rules=[
        RuleInfo(category="fuel", rate_percent=D("0.30"), per_transaction_cap_sar=D("0.25")),
    ])
    [result] = run(FUEL_STATION, 300, [card])
    assert result.amount_returned_sar == D("0.25")
    assert "0.25" in result.reason


def test_purchase_below_the_rule_minimum_uses_the_base_rate():
    # Al Rajhi Gamers: 10% on gaming for purchases of 50 SAR or more.
    card = CardInfo(id=3, name="Gamers", rules=[
        RuleInfo(category="gaming", rate_percent=D("10"), min_transaction_sar=D("50")),
        RuleInfo(category=None, rate_percent=D("0.6")),
    ])
    assert run(GAMES, 49, [card])[0].amount_returned_sar == D("0.29")
    assert run(GAMES, 50, [card])[0].amount_returned_sar == D("5.00")


def test_tiered_rate_follows_the_month_total():
    # SAB Cashback: dining 0% under 2,000 a month, 3% from 2,000, 10% from 15,000.
    card = CardInfo(id=3, name="Tiered", rules=[
        RuleInfo(category="dining", rate_percent=D("0"),
                 tiers=((D("0"), D("0")), (D("2000"), D("3")), (D("15000"), D("10")))),
    ])
    restaurant = MerchantInfo(id=1, category="dining", mcc="5812", classification_source="confirmed")
    assert run(restaurant, 100, [card])[0].amount_returned_sar == D("0.00")
    low = run(restaurant, 100, [card], spent={3: {"other": D("1900")}})[0]
    assert low.amount_returned_sar == D("3.00")
    assert low.conditions  # the user is told the rate depends on the month
    high = run(restaurant, 100, [card], spent={3: {"other": D("15000")}})[0]
    assert high.amount_returned_sar == D("10.00")


def _riyad_cashback_card():
    # Riyad Bank Cashback Visa Signature: the cap rises with the tier.
    # Per category 100 / 150 / 200, total 500 / 750 / 1,000.
    tiers = ((D("0"), D("0")), (D("2500"), D("5"), D("100")),
             (D("7500"), D("7"), D("150")), (D("15000"), D("10"), D("200")))
    return CardInfo(
        id=3, name="Riyad Cashback",
        rules=[RuleInfo(category=c, rate_percent=D("0"), monthly_cap_sar=D("100"), tiers=tiers)
               for c in ("dining", "groceries", "pharmacy", "fuel")],
        total_monthly_cap_sar=D("500"),
        total_cap_tiers=((D("7500"), D("750")), (D("15000"), D("1000"))),
    )


def test_tier_cap_rises_with_the_tier():
    card = _riyad_cashback_card()
    restaurant = MerchantInfo(id=1, category="dining", mcc="5812", classification_source="confirmed")
    # 5% tier: 2,000 at restaurants earned the 100 cap, nothing is left.
    low = run(restaurant, 1000, [card], spent={3: {"dining": D("2000"), "other": D("500")}})[0]
    assert low.amount_returned_sar == D("0.00")
    # 10% tier: 1,000 at restaurants earned 100 of the 200 cap; 2,000 more
    # would earn 200, so only the 100 left is paid.
    high = run(restaurant, 2000, [card], spent={3: {"dining": D("1000"), "other": D("14000")}})[0]
    assert high.amount_returned_sar == D("100.00")


def test_total_cap_rises_with_the_tier():
    card = _riyad_cashback_card()
    # 10% tier, so the total cap is 1,000, not 500: 600 earned on four
    # categories (150 each, under their 200 caps) still leaves room.
    spent = {3: {"dining": D("1500"), "groceries": D("1500"), "pharmacy": D("1500"),
                 "fuel": D("1500"), "other": D("9000")}}
    restaurant = MerchantInfo(id=1, category="dining", mcc="5812", classification_source="confirmed")
    # Dining has 50 left of its 200 cap; the total cap (400 left) is not the limit.
    assert run(restaurant, 1000, [card], spent=spent)[0].amount_returned_sar == D("50.00")


def test_rules_in_one_cap_group_share_the_cap():
    # SNB Premium: restaurants and delivery apps share one 200 SAR cap.
    card = CardInfo(id=3, name="Shared", rules=[
        RuleInfo(category="dining", rate_percent=D("5"), monthly_cap_sar=D("200"), cap_group="d"),
        RuleInfo(category="food_delivery", rate_percent=D("5"), monthly_cap_sar=D("200"), cap_group="d"),
    ])
    # 3,800 at restaurants earned 190; 10 SAR of the shared cap is left.
    [result] = run(DELIVERY_APP, 300, [card], spent={3: {"dining": D("3800")}})
    assert result.amount_returned_sar == D("10.00")


def test_merchant_rule_applies_only_to_named_merchants():
    # SAB noon: 10% on noon and Namshi, 1% elsewhere.
    card = CardInfo(id=3, name="noon", rules=[
        RuleInfo(category=None, rate_percent=D("10"), merchants=frozenset({"noon", "namshi"})),
        RuleInfo(category=None, rate_percent=D("1")),
    ])
    assert run(NOON, 100, [card])[0].amount_returned_sar == D("10.00")
    other_shop = MerchantInfo(id=11, category="online_shopping", mcc="5969",
                              classification_source="estimated", name="Amazon")
    assert run(other_shop, 100, [card])[0].amount_returned_sar == D("1.00")


def test_ride_hailing_falls_back_to_the_travel_rule():
    card = CardInfo(id=3, name="Travel", rules=[RuleInfo(category="travel", rate_percent=D("3"))])
    uber = MerchantInfo(id=12, category="ride_hailing", mcc="4121", classification_source="estimated")
    assert run(uber, 100, [card])[0].amount_returned_sar == D("3.00")


def test_foreign_fee_is_subtracted_abroad_and_can_make_a_loss():
    abroad = MerchantInfo(id=0, category="international", mcc=None, classification_source="official")
    one_percent = CardInfo(id=3, name="1%", foreign_fee_percent=D("2"), rules=[
        RuleInfo(category="international", rate_percent=D("1")),
    ])
    no_fee = CardInfo(id=4, name="No fee", rules=[RuleInfo(category=None, rate_percent=D("0.5"))])
    results = run(abroad, 1000, [one_percent, no_fee])
    assert [r.card_id for r in results] == [4, 3]
    assert results[1].amount_returned_sar == D("-10.00")  # 10 cashback - 20 fee
    assert results[1].foreign_fee_sar == D("20.00")


def test_foreign_fee_is_not_charged_at_home(dining_card):
    card = CardInfo(id=3, name="Fee", foreign_fee_percent=D("2"),
                    rules=[RuleInfo(category=None, rate_percent=D("1"))])
    restaurant = MerchantInfo(id=1, category="dining", mcc="5812", classification_source="confirmed")
    assert run(restaurant, 100, [card])[0].amount_returned_sar == D("1.00")


def test_points_card_says_points_not_cashback():
    card = CardInfo(id=3, name="Points", reward_type="points",
                    rules=[RuleInfo(category=None, rate_percent=D("1.02"))])
    restaurant = MerchantInfo(id=1, category="dining", mcc="5812", classification_source="confirmed")
    [result] = run(restaurant, 100, [card])
    assert result.amount_returned_sar == D("1.02")
    assert result.reason.startswith("نقاط تعادل نقداً")


# --------------------------------------------------------------------------
# Points with no published value, and cards with no rewards
# --------------------------------------------------------------------------


def _unvalued_points_card():
    """2 points per riyal on dining, 1 elsewhere; the bank gives no riyal value."""
    return CardInfo(
        id=7,
        name="Points Card",
        reward_type="points",
        rules=[
            RuleInfo(category="dining", rate_percent=D("0"), points_per_sar=D("2")),
            RuleInfo(category=None, rate_percent=D("0"), points_per_sar=D("1")),
        ],
    )


def test_unvalued_points_report_points_not_riyals(restaurant):
    [result] = run(restaurant, 150, [_unvalued_points_card()])
    assert result.amount_returned_sar == D("0")
    assert result.points_earned == D("300")
    assert "300" in result.reason and "لا ينشر" in result.reason


def test_unvalued_points_rank_below_a_card_that_pays_riyals(restaurant, flat_card):
    results = run(restaurant, 100, [_unvalued_points_card(), flat_card])
    assert [r.card_id for r in results] == [2, 7]


def test_excluded_purchase_earns_no_points():
    card = CardInfo(
        id=8,
        name="Points Card",
        reward_type="points",
        rules=[RuleInfo(category=None, rate_percent=D("0"), points_per_sar=D("1"))],
        excluded_categories=frozenset({"fuel"}),
    )
    station = MerchantInfo(id=3, category="fuel", mcc="5541", classification_source="official")
    [result] = run(station, 100, [card])
    assert result.points_earned == D("0")


def test_card_without_rewards_says_so(restaurant):
    card = CardInfo(id=9, name="Plain Card", reward_type="none")
    [result] = run(restaurant, 100, [card])
    assert result.amount_returned_sar == D("0")
    assert result.points_earned is None
    assert "لا تعطي" in result.reason
