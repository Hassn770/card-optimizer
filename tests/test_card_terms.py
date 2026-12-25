"""What a bank's terms say about a card besides its rates:

- nothing is paid on what goes above the credit limit in a month;
- the owner chooses which kind of spending gets which rate;
- a new rate starts on a day that the bank announced;
- VAT comes on top of a percentage fee.

The first half uses made-up cards with numbers worked out by hand, the second
the real ones in data/cards.
"""

from datetime import date
from decimal import Decimal as D

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, object_session

from backend.card_facts import card_facts
from backend.catalog import rates_day
from backend.main import app, get_today, to_card_info
from backend.models import Card, CardFee, CashbackRule, Category
from backend.recommend import (
    CardInfo,
    ChoiceInfo,
    MerchantInfo,
    OfferInfo,
    ProgramInfo,
    RuleInfo,
    arranged,
    recommend,
)
from backend.savings import monthly_saving, one_card_month
from backend.validate_cards import load_reference_data, validate_card

TODAY = date(2026, 12, 25)
SOURCE = {"source_url": "https://example.com", "verified_at": "2026-12-25"}


def shop(category):
    return MerchantInfo(id=1, category=category, mcc=None, classification_source="confirmed")


def buy(card, amount, category="dining", spent=None, limit=None, offers=()):
    [result] = recommend(
        shop(category), D(amount), [card], offers, {card.id: spent or {}}, TODAY, limit and D(limit)
    )
    return result


def month(**spending):
    return {category: D(amount) for category, amount in spending.items()}


# ------------------------------------------------------- the credit limit


@pytest.fixture
def limited():
    """5% on restaurants, 1% on the rest, nothing above the credit limit."""
    return CardInfo(
        id=1, name="Limited", rules=[RuleInfo("dining", D("5")), RuleInfo(None, D("1"))],
        stops_at_limit="all",
    )


@pytest.fixture
def local_only():
    """1% at home up to the credit limit, 3% abroad without an end."""
    return CardInfo(
        id=1, name="Local", rules=[RuleInfo(None, D("1")), RuleInfo("international", D("3"))],
        stops_at_limit="local",
    )


@pytest.mark.parametrize("spent, amount, returned", [
    ({}, "3000", "150.00"),  # all of it under 5,000
    ({"fuel": D("4000")}, "3000", "50.00"),  # 1,000 left, whatever the 4,000 went on
    ({"fuel": D("5000")}, "3000", "0.00"),
    ({"fuel": D("9000")}, "3000", "0.00"),  # never below zero
])
def test_a_purchase_earns_only_up_to_the_credit_limit(limited, spent, amount, returned):
    assert buy(limited, amount, spent=spent, limit="5000").amount_returned_sar == D(returned)


def test_the_answer_says_that_the_credit_limit_is_why(limited):
    partly = buy(limited, "3000", spent=month(fuel="4000"), limit="5000")
    assert "1,000" in partly.reason and "الائتماني" in partly.reason
    assert "1,000" in partly.reason_en and "credit limit" in partly.reason_en
    nothing = buy(limited, "3000", spent=month(fuel="5000"), limit="5000")
    assert "الائتماني" in nothing.reason and "credit limit" in nothing.reason_en
    under = buy(limited, "3000", limit="5000")
    assert "الائتماني" not in under.reason and "credit limit" not in under.reason_en


def test_without_a_limit_or_without_the_rule_everything_earns(limited):
    spent = month(fuel="9000")
    assert buy(limited, "3000", spent=spent).amount_returned_sar == D("150.00")
    silent = CardInfo(id=2, name="Its terms do not say so", rules=limited.rules)
    assert buy(silent, "3000", spent=spent, limit="5000").amount_returned_sar == D("150.00")


def test_a_limit_for_local_spending_leaves_purchases_abroad_alone(local_only):
    # Spending abroad earns above the limit, and does not use it up either.
    spent = month(dining="1000", international="8000")
    assert buy(local_only, "1000", "international", spent, "1000").cashback_sar == D("30.00")
    assert buy(local_only, "1000", "dining", spent, "1000").cashback_sar == D("0.00")
    abroad_only = month(international="8000")
    assert buy(local_only, "1000", "dining", abroad_only, "1000").cashback_sar == D("10.00")


def test_above_the_limit_the_bank_still_takes_its_fee_abroad():
    card = CardInfo(
        id=1, name="Fee", rules=[RuleInfo(None, D("1"))], stops_at_limit="all",
        foreign_fee_percent=D("2.3"),
    )
    result = buy(card, "1000", "international", month(dining="5000"), "5000")
    assert result.amount_returned_sar == D("-23.00")


def test_an_offer_is_worth_the_same_above_the_limit(limited):
    offer = OfferInfo(
        id=1, title="10%", merchant_id=1, card_ids=frozenset({1}), discount_percent=D("10"),
        start_date=TODAY, end_date=TODAY, stacks_with_cashback=True,
    )
    result = buy(limited, "400", spent=month(fuel="5000"), limit="5000", offers=[offer])
    assert (result.cashback_sar, result.discount_sar) == (D("0.00"), D("40.00"))


def test_points_stop_at_the_limit_too():
    card = CardInfo(
        id=1, name="Miles", stops_at_limit="all", reward_type="points",
        program=ProgramInfo("miles", "أميال", "Miles", "mile", D("0.05")),
        rules=[RuleInfo(None, D("2.5"), points_per_sar=D("0.5"))],
    )
    result = buy(card, "3000", spent=month(fuel="4000"), limit="5000")
    assert (result.points_earned, result.cashback_sar) == (D("500"), D("25.00"))


def test_a_month_above_the_limit_gives_every_kind_its_share(limited):
    # 4,000 with a limit of 2,000: half of each kind earns. 5% of 1,500 and
    # 1% of 500. Nobody knows which purchase will come first in a month.
    spending = month(dining="3000", fuel="1000")
    assert one_card_month(limited, spending, D("2000")) == D("80.00")
    assert one_card_month(limited, spending, D("4000")) == D("160.00")
    assert one_card_month(limited, spending) == D("160.00")


def test_a_month_with_a_limit_for_local_spending(local_only):
    # 2,000 of the 3,000 at home earn 1%, and all of the 5,000 abroad earn 3%.
    spending = month(dining="3000", international="5000")
    assert one_card_month(local_only, spending, D("2000")) == D("170.00")


def test_what_does_not_fit_under_the_limit_goes_to_another_card():
    best = CardInfo(id=1, name="5%", rules=[RuleInfo(None, D("5"))], stops_at_limit="all")
    other = CardInfo(id=2, name="2%", rules=[RuleInfo(None, D("2"))])

    result = monthly_saving([best, other], month(dining="800", fuel="600"), D("1000"))

    # Only 200 of the fuel would still earn 5% on card 1: 10, against 12 on card 2.
    assert [(item.category, item.best_card_id) for item in result.by_category] == [
        ("dining", 1), ("fuel", 2),
    ]
    assert result.optimized_sar == D("52.00")


def test_a_card_with_the_whole_month_on_it_returns_the_same_either_way(limited):
    # 1,900 with a limit of 1,800. 5% of 947.36, which is 47.36, and 1% of
    # 852.63, which is 8.52.
    result = monthly_saving([limited], month(dining="1000", fuel="900"), D("1800"))
    assert result.optimized_sar == result.single_card_totals[1] == D("55.88")


def test_a_card_that_one_kind_fills_is_kept_for_that_kind(limited):
    # Restaurants alone go above the limit, so petrol on this card would only
    # take the place of spending that earns 5%.
    result = monthly_saving([limited], month(dining="3000", fuel="1000"), D("1900"))
    assert [(item.category, item.best_card_id, item.returned_sar) for item in result.by_category] == [
        ("dining", 1, D("95.00")), ("fuel", None, D("0.00")),
    ]


# ----------------------------------------------- rates the owner hands out


def chooser(**limits):
    """One kind at 10%, one at 3%, one at 2%, in the order its owner likes."""
    kinds = ("dining", "fuel", "travel")
    return CardInfo(
        id=1, name="Chooser",
        rules=[*(RuleInfo(kind, D("2"), **limits) for kind in kinds), RuleInfo(None, D("0"))],
        choice=ChoiceInfo(rates=(D("10"), D("3"), D("2")), categories=kinds),
    )


@pytest.mark.parametrize("spending, returned", [
    (month(dining="1000", fuel="500"), "115.00"),  # 10% and 3%
    (month(dining="500", fuel="1000"), "115.00"),  # the other way round
    (month(dining="1000", fuel="500", travel="400"), "123.00"),  # and 2% of 400
    (month(dining="1000", groceries="700"), "100.00"),  # not one of its kinds
    # Restaurants and delivery apps are one kind, so they share the 10%.
    (month(dining="500", food_delivery="500", fuel="500"), "115.00"),
])
def test_a_month_counts_the_rates_in_their_best_order(spending, returned):
    assert one_card_month(chooser(), spending) == D(returned)


def test_the_best_order_looks_at_the_limits_too():
    # At most 50 a month for each kind. 10% on restaurants stops at 50 and
    # leaves 3% for petrol: 65. 3% on restaurants and 10% on petrol: 30 + 50.
    capped = chooser(monthly_cap_sar=D("50"))
    assert one_card_month(capped, month(dining="1000", fuel="500")) == D("80.00")


def test_next_to_another_card_the_order_is_the_one_that_pays_most():
    # Card 2 pays 9% on restaurants, so card 1 keeps its 10% for petrol.
    dining = CardInfo(id=2, name="Dining", rules=[RuleInfo("dining", D("9"))])
    result = monthly_saving([chooser(), dining], month(dining="1000", fuel="900"))
    assert result.optimized_sar == D("180.00")  # 90 + 90, not 100 + 27
    assert {item.category: item.best_card_id for item in result.by_category} == {
        "dining": 2, "fuel": 1,
    }


def test_one_purchase_uses_the_order_its_owner_set_or_the_lowest_rate():
    plain = buy(chooser(), "1000")
    assert plain.cashback_sar == D("20.00")
    assert "2%" in plain.conditions[0] and "2%" in plain.conditions_en[0]
    ordered = buy(arranged(chooser(), {"dining": D("10")}), "1000")
    assert ordered.cashback_sar == D("100.00")
    assert buy(chooser(), "1000", "groceries").conditions == ()


# --------------------------------------------------------- the real cards


@pytest.fixture
def cards(real_database):
    with Session(real_database) as session:
        yield session


@pytest.fixture
def sab_fursan(cards):
    return cards.scalars(select(Card).where(Card.name_en.like("SAB AlFursan%"))).one()


@pytest.fixture
def lifestyle(cards):
    return cards.scalars(select(Card).where(Card.choice_json.is_not(None))).one()


def as_of(card, day):
    """The card the engine gets on that day."""
    codes = {c.id: c.code for c in object_session(card).scalars(select(Category))}
    return to_card_info(card, codes, day)


# --------------------------------------------------- a rate that changes


def test_a_rate_changes_on_its_day_and_not_before():
    rule = CashbackRule(
        rate_percent=D("2"), points_per_sar=D("0.5"),
        changes_json='[{"from": "2027-01-01", "rate_percent": "1", "points_per_sar": "0.25"},'
                     ' {"from": "2027-06-01", "rate_percent": "0.5", "points_per_sar": "0.125"}]',
    )
    assert rule.rate_on(date(2026, 12, 31)) == (D("2"), D("0.5"))
    assert rule.rate_on(date(2027, 1, 1)) == (D("1"), D("0.25"))
    assert rule.rate_on(date(2028, 1, 1)) == (D("0.5"), D("0.125"))


def test_sab_alfursan_earns_less_from_january(sab_fursan):
    """A mile for every 3 riyals until the end of 2026, then for every 4."""
    before = buy(as_of(sab_fursan, date(2026, 12, 31)), "1200", "groceries")
    after = buy(as_of(sab_fursan, date(2027, 1, 1)), "1200", "groceries")
    # Kept as 0.3333 a riyal, and rounded down: never more than the bank gives.
    assert (before.points_earned, after.points_earned) == (D("399"), D("300"))
    abroad = [buy(as_of(sab_fursan, day), "1200", "international").points_earned
              for day in (date(2026, 12, 31), date(2027, 1, 1))]
    assert abroad == [D("600"), D("600")]  # that one stays


def test_its_page_says_so_until_the_day_comes(cards, sab_fursan):
    def everything_else(day):
        rows = card_facts(cards, sab_fursan.id, day).rates.rows
        [row] = [row for row in rows if not row["kinds"]]
        return row

    now = everything_else(date(2026, 12, 31))
    assert (now["points"], now["change"]["points"]) == (D("0.3333"), D("0.25"))
    assert now["change"]["day"] == date(2027, 1, 1)
    then = everything_else(date(2027, 1, 1))
    assert (then["points"], then["change"]) == (D("0.25"), None)


def test_a_year_is_counted_with_the_rate_of_most_of_it(site, sab_fursan):
    """The pages work out the year ahead, so a new rate counts from half a year
    before its day. The catalog is made again when the day changes."""
    def everything_else(day):
        app.dependency_overrides[get_today] = lambda: day
        answer = site.get("/api/catalog")
        [card] = [card for card in answer.json()["cards"] if card["id"] == sab_fursan.id]
        [rule] = [rule for rule in card["rules"] if "category" not in rule]
        return rule["points"], answer.headers["etag"]

    assert rates_day(date(2026, 7, 2)) == date(2027, 1, 1)
    points, tag = everything_else(date(2026, 7, 1))
    new_points, new_tag = everything_else(date(2026, 7, 2))
    assert (points, new_points) == (0.3333, 0.25)
    assert new_tag != tag


# ------------------------------------------------- what the server is asked


def ask(site, card, **more):
    body = {"card_ids": [card.id], "category_code": "dining", "amount_sar": "1000", **more}
    [result] = site.post("/api/recommendations", json=body).json()["results"]
    return D(result["amount_returned_sar"])


def test_the_server_uses_the_rates_the_owner_set(site, lifestyle):
    number = str(lifestyle.id)
    assert ask(site, lifestyle) == D("20.00")  # not told: the lowest, 2%
    assert ask(site, lifestyle, chosen_rates={number: {"dining": "10"}}) == D("100.00")
    # What the card does not offer is not believed: 90%, 10% for two kinds, or
    # a kind that is not one of its own.
    assert ask(site, lifestyle, chosen_rates={number: {"dining": "90"}}) == D("20.00")
    twice = {"travel": "10", "dining": "10"}
    assert ask(site, lifestyle, chosen_rates={number: twice}) == D("20.00")
    assert ask(site, lifestyle, category_code="fuel", chosen_rates={number: {"fuel": "10"}}) == D("5.00")


def test_the_server_stops_at_the_credit_limit(site, lifestyle):
    spent = {"spent_this_month": {str(lifestyle.id): {"fuel": "4600"}}}
    assert ask(site, lifestyle, **spent) == D("20.00")
    assert ask(site, lifestyle, **spent, credit_limit_sar="5000") == D("8.00")  # 2% of 400
    wrong = {"card_ids": [lifestyle.id], "amount_sar": "10", "credit_limit_sar": "0"}
    assert site.post("/api/recommendations", json=wrong).status_code == 422


def test_the_catalog_tells_the_browser_all_of_it(site, lifestyle):
    listed = {card["id"]: card for card in site.get("/api/catalog").json()["cards"]}
    assert listed[lifestyle.id]["limit_stops"] == "all"
    assert listed[lifestyle.id]["choice"] == {
        "rates": [10, 3, 3, 2, 2],
        "kinds": ["dining", "groceries", "travel", "pharmacy", "education"],
    }
    assert {card.get("limit_stops") for card in listed.values()} == {"all", "local", None}


def test_the_page_shows_each_rate_with_how_many_kinds_get_it(cards, site, lifestyle):
    facts = card_facts(cards, lifestyle.id, TODAY)
    chosen = [(row["rate"], row["chosen"]) for row in facts.rates.rows if row["chosen"]]
    assert chosen == [(D("10"), 1), (D("3"), 2), (D("2"), 2)]
    applies_to, source = facts.stops_at_limit
    assert applies_to == "all" and source.site == "bsf.sa"
    assert source.url in site.get(f"/en/card/{lifestyle.id}", follow_redirects=True).text


# ------------------------------------------------------------ VAT on a fee


@pytest.mark.parametrize("vat_included, charged", [(False, "2.30"), (True, "2"), (None, "2")])
def test_vat_is_added_only_when_the_bank_adds_it(vat_included, charged):
    fee = CardFee(fee_type="foreign_transaction", amount=D("2"), unit="percent",
                  vat_included=vat_included)
    assert fee.charged == D(charged)


def test_the_fee_abroad_has_its_vat_everywhere(cards, site, lifestyle):
    """The bank writes 2% and says that VAT comes on top: 2.3%."""
    assert as_of(lifestyle, TODAY).foreign_fee_percent == D("2.3")
    # 0.5% of 1,000 back, less the fee.
    assert ask(site, lifestyle, category_code=None, is_international=True) == D("-18.00")
    [listed] = [c for c in site.get("/api/catalog").json()["cards"] if c["id"] == lifestyle.id]
    assert listed["abroad_fee"] == 2.3
    [row] = [row for row in card_facts(cards, lifestyle.id, TODAY).fees.rows
             if row["type"] == "foreign_transaction"]
    assert (row["amount"], row["before_vat"], row["vat_unknown"]) == (D("2.3"), D("2"), False)


# --------------------------------------------------------- the card files


def card_file(card=None, rules=None, fees=None):
    return {
        "bank": {"code": "X", "name_ar": "س", "name_en": "X", "website_url": "https://x.sa"},
        "card": {"name_ar": "ب", "name_en": "B", "card_type": "credit",
                 "total_monthly_cap_sar": None, **SOURCE, **(card or {})},
        "cashback_rules": [
            {"rate_percent": 2, "monthly_cap_sar": None, **rule, **SOURCE}
            for rule in rules or [{"category": None}]
        ],
        "fees": [{**fee, **SOURCE} for fee in fees or []],
        "spending_limits": [], "exclusions": [], "pros": [], "cons": [],
    }


CHOICE = {"rates": [10, 2], "categories": ["dining", "fuel"], **SOURCE}
OWN_RULES = [{"category": "dining"}, {"category": "fuel"}, {"category": None}]
FEE = {"fee_type": "foreign_transaction", "amount": 2, "unit": "percent"}


def problems(data):
    return validate_card(data, TODAY, *load_reference_data())


@pytest.mark.parametrize("data", [
    card_file({"credit_limit_rule": {"applies_to": "all", **SOURCE}}),
    card_file({"credit_limit_rule": {"applies_to": "local", **SOURCE}}),
    card_file({"choice": CHOICE}, OWN_RULES),
    card_file(rules=[{"category": None, "changes": [{"from": "2027-01-01", "rate_percent": 1}]}]),
    card_file(fees=[{**FEE, "vat_included": False}]),
    card_file(fees=[{**FEE, "vat_included": None}]),  # the bank does not say
    card_file(fees=[{**FEE, "amount": 0}]),
])
def test_a_card_file_can_state_these_terms(data):
    assert problems(data) == []


@pytest.mark.parametrize("data, word", [
    (card_file({"credit_limit_rule": {"applies_to": "some", **SOURCE}}), "applies_to"),
    (card_file({"credit_limit_rule": {"applies_to": "all"}}), "source_url"),
    (card_file({"card_type": "mada", "credit_limit_rule": {"applies_to": "all", **SOURCE}}), "credit cards"),
    (card_file({"choice": {**CHOICE, "rates": [10]}}, OWN_RULES), "categories"),
    (card_file({"choice": {**CHOICE, "rates": [10, 0]}}, OWN_RULES), "rates"),
    # The rules have to hold the lowest rate, and the same limits.
    (card_file({"choice": CHOICE}, [{"category": "dining", "rate_percent": 10}, *OWN_RULES[1:]]), "lowest"),
    (card_file({"choice": CHOICE}, [{"category": "dining", "monthly_cap_sar": 9}, *OWN_RULES[1:]]), "same limits"),
    (card_file(rules=[{"category": None, "changes": []}]), "changes"),
    (card_file(rules=[{"category": None, "changes": [{"from": "January", "rate_percent": 1}]}]), "from"),
    (card_file(rules=[{"category": None, "changes": [{"from": "2027-01-01"}]}]), "rate_percent"),
    # Someone has to have looked whether VAT is in the figure.
    (card_file(fees=[FEE]), "vat_included"),
    (card_file(fees=[{**FEE, "vat_included": "yes"}]), "vat_included"),
    (card_file(fees=[{**FEE, "unit": "SAR", "vat_included": True}]), "vat_included"),
])
def test_a_card_file_that_states_them_wrongly_is_refused(data, word):
    assert any(word in message for message in problems(data)), problems(data)
