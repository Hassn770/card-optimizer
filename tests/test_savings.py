"""Tests for the savings calculator: the pure functions, then the endpoint."""

from decimal import Decimal as D

import pytest

from backend.recommend import CardInfo, RuleInfo
from backend.savings import monthly_saving, one_card_month


@pytest.fixture
def dining_card():
    """5% on dining capped at 100 SAR a month, 1% on everything else."""
    return CardInfo(
        id=1,
        name="Dining Card",
        rules=[RuleInfo("dining", D("5"), monthly_cap_sar=D("100")), RuleInfo(None, D("1"))],
    )


@pytest.fixture
def flat_card():
    """2% on everything."""
    return CardInfo(id=2, name="Flat Card", rules=[RuleInfo(None, D("2"))])


# ------------------------------------------------------------------- monthly


def test_monthly_saving_picks_the_best_card_per_category(dining_card, flat_card):
    result = monthly_saving(
        [dining_card, flat_card], {"dining": D("1000"), "fuel": D("500")}
    )

    # Optimized: dining on card 1 (5% = 50), fuel on card 2 (2% = 10) -> 60.
    # Card 1 alone: 50 + 5 = 55. Card 2 alone: 20 + 10 = 30. Average 42.50.
    assert result.optimized_sar == D("60.00")
    assert result.single_card_totals == {1: D("55.00"), 2: D("30.00")}
    assert result.baseline_sar == D("42.50")
    assert result.saving_sar == D("17.50")
    assert result.yearly_saving_sar == D("210.00")
    assert [(c.category, c.best_card_id) for c in result.by_category] == [
        ("dining", 1),
        ("fuel", 2),
    ]


def test_monthly_saving_respects_the_monthly_cap(dining_card, flat_card):
    # 4000 on dining: card 1 would earn 200 but is capped at 100.
    # Card 2 earns 80. Card 1 still wins, with 100 and not 200.
    result = monthly_saving([dining_card, flat_card], {"dining": D("4000")})

    assert result.optimized_sar == D("100.00")
    assert result.single_card_totals == {1: D("100.00"), 2: D("80.00")}


def test_monthly_saving_switches_card_when_the_cap_makes_another_better(
    dining_card, flat_card
):
    # 10000 on dining: card 1 capped at 100, card 2 earns 200.
    result = monthly_saving([dining_card, flat_card], {"dining": D("10000")})

    assert result.by_category[0].best_card_id == 2
    assert result.optimized_sar == D("200.00")


def test_monthly_saving_with_one_card_is_zero(dining_card):
    result = monthly_saving([dining_card], {"dining": D("1000"), "fuel": D("500")})

    assert result.optimized_sar == result.baseline_sar == D("55.00")
    assert result.saving_sar == D("0.00")


def test_monthly_saving_ignores_zero_spending(dining_card, flat_card):
    result = monthly_saving([dining_card, flat_card], {"dining": D("0"), "fuel": D("500")})

    assert [c.category for c in result.by_category] == ["fuel"]


def test_monthly_saving_total_cap_is_shared_across_categories(flat_card):
    # Card 3 pays 5% everywhere but only 60 SAR a month in total.
    capped = CardInfo(
        id=3, name="Capped", rules=[RuleInfo(None, D("5"))], total_monthly_cap_sar=D("60")
    )

    result = monthly_saving([capped], {"dining": D("1000"), "fuel": D("1000")})

    # 50 + 50 would be 100; the card's total cap stops it at 60.
    assert result.optimized_sar == D("60.00")


# ------------------------------------------------- a minimum spend a month


def five_percent(card_id, minimum, category=None):
    """5% on one category (or on everything), only from a minimum a month."""
    return CardInfo(
        id=card_id, name=f"Card {card_id}", rules=[RuleInfo(category, D("5"))],
        min_monthly_spend_sar=D(minimum),
    )


@pytest.mark.parametrize("spent, returned", [("999", "0"), ("1000", "50.00")])
def test_one_card_pays_only_from_its_minimum(spent, returned):
    assert one_card_month(five_percent(1, "1000"), {"dining": D(spent)}) == D(returned)


def test_the_split_leaves_out_a_card_that_misses_its_minimum(flat_card):
    # 5% beats 2%, but only 600 SAR would go on it and it asks for 1000.
    picky = five_percent(1, "1000", "dining")

    result = monthly_saving([picky, flat_card], {"dining": D("600"), "fuel": D("500")})

    assert [c.best_card_id for c in result.by_category] == [2, 2]
    assert result.optimized_sar == D("22.00")


def test_leaving_out_one_card_can_lift_another_over_its_minimum():
    # Dining goes to card 1 and fuel to card 2, and both miss 1000. Without the
    # one that returns less, the other gets the whole month and reaches it.
    dining = CardInfo(id=1, name="1", min_monthly_spend_sar=D("1000"),
                      rules=[RuleInfo("dining", D("6")), RuleInfo(None, D("1"))])
    fuel = CardInfo(id=2, name="2", min_monthly_spend_sar=D("1000"),
                    rules=[RuleInfo("fuel", D("6")), RuleInfo(None, D("1"))])

    result = monthly_saving([dining, fuel], {"dining": D("800"), "fuel": D("600")})

    assert [c.best_card_id for c in result.by_category] == [1, 1]
    assert result.optimized_sar == D("54.00")  # 6% of 800 + 1% of 600


# ------------------------------------------------------------------ endpoint


def test_savings_endpoint_returns_the_breakdown(client):
    response = client.post(
        "/api/savings",
        json={"card_ids": [1, 2], "monthly_spending": {"dining": "1000", "other": "500"}},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["optimized_sar"] == "60.00"
    assert body["baseline_sar"] == "42.50"
    assert body["saving_sar"] == "17.50"
    assert body["yearly_saving_sar"] == "210.00"
    assert body["by_category"][0]["category_name_ar"] == "مطاعم"
    assert body["by_category"][0]["best_card_name_ar"] == "بطاقة المطاعم"
    assert {t["card_id"]: t["returned_sar"] for t in body["single_card_totals"]} == {
        1: "55.00",
        2: "30.00",
    }


@pytest.mark.parametrize(
    "payload, status, expected_word",
    [
        ({"card_ids": [1], "monthly_spending": {"pizza": "5"}}, 422, "فئة غير معروفة"),
        ({"card_ids": [1], "monthly_spending": {"dining": "-5"}}, 422, "سالباً"),
        ({"card_ids": [1], "monthly_spending": {}}, 422, "الصرف الشهري"),
        ({"card_ids": [], "monthly_spending": {"dining": "5"}}, 422, "البطاقات"),
        ({"card_ids": [77], "monthly_spending": {"dining": "5"}}, 404, "77"),
    ],
)
def test_savings_endpoint_rejects_bad_input_in_arabic(client, payload, status, expected_word):
    response = client.post("/api/savings", json=payload)

    assert response.status_code == status
    assert expected_word in response.json()["detail"]


def test_recommendation_reports_saving_per_purchase(client):
    # Best card returns 47.20, the only other card 20.00 -> saving 27.20.
    body = client.post(
        "/api/recommendations",
        json={"merchant_id": 1, "amount_sar": "400", "card_ids": [1, 2]},
    ).json()

    assert body["saving_vs_other_cards_sar"] == "27.20"


def test_recommendation_saving_is_null_with_one_card(client):
    body = client.post(
        "/api/recommendations",
        json={"merchant_id": 1, "amount_sar": "400", "card_ids": [1]},
    ).json()

    assert body["saving_vs_other_cards_sar"] is None
