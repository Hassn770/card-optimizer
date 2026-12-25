"""Points: what one is worth, how a card file states them, and what is shown.

The rule under test: a bank publishes points per riyal, the programme says what
a point is worth, and the rate in percent is worked out from the two. Nobody
types it.
"""

import json
from datetime import date
from decimal import Decimal as D

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.card_facts import card_facts
from backend.load_cards import save_card
from backend.main import to_card_info
from backend.models import Base, Card, Category, MccCode, PointProgram
from backend.points import cap_in_sar, rate_percent, save_programs
from backend.recommend import CardInfo, MerchantInfo, ProgramInfo, RuleInfo, recommend
from backend.validate_cards import (
    find_card_files,
    load_reference_data,
    read_programs,
    validate_card,
    validate_programs,
)

TODAY = date(2026, 12, 24)
SOURCE = {"source_url": "https://example.com/terms", "verified_at": "2026-12-20"}
RESTAURANT = MerchantInfo(id=1, category="dining", mcc="5812", classification_source="confirmed")


def program(**changes):
    values = dict(name_ar="برنامج", name_en="Programme", unit="point", value_sar=D("0.01"))
    return ProgramInfo(**{**values, **changes})


def points_card(rules, **program_changes):
    return CardInfo(id=7, name="Points Card", reward_type="points", rules=rules,
                    program=program(**program_changes))


def buy(card, amount, merchant=RESTAURANT, spent=None):
    [result] = recommend(merchant, D(str(amount)), [card], [], {card.id: spent or {}}, TODAY)
    return result


# ---------------------------------------------------------------- the maths


def test_rate_is_points_times_value():
    assert rate_percent(D("3"), D("0.004")) == D("1.2")
    # The bank's own cash price has many decimals; none of them may be lost.
    assert rate_percent(D("1"), D("0.00170068")) == D("0.170068")


def test_a_cap_in_points_becomes_riyals():
    assert cap_in_sar(D("100"), D("0.00170068")) == D("0.170068")
    assert cap_in_sar(None, D("0.01")) is None


# --------------------------------------------------------------- the engine


def test_points_are_counted_and_worth_riyals():
    card = points_card([RuleInfo(category=None, rate_percent=D("2"), points_per_sar=D("2"))])
    result = buy(card, 150)
    assert result.points_earned == D("300")
    assert result.amount_returned_sar == D("3.00")
    assert "300 نقطة" in result.reason and "2%" in result.reason
    assert "300 points" in result.reason_en


def test_points_are_written_the_way_each_language_counts():
    card = points_card([RuleInfo(category=None, rate_percent=D("1"), points_per_sar=D("1"))])
    assert buy(card, 2).reason.startswith("تكسب نقطتين،")
    assert buy(card, 5).reason.startswith("تكسب 5 نقاط،")
    assert buy(card, 1500).reason.startswith("تكسب 1,500 نقطة،")
    assert buy(card, 1).reason_en.startswith("You earn 1 point,")


def test_our_own_estimate_says_so_and_the_banks_number_does_not():
    rules = [RuleInfo(category=None, rate_percent=D("1"), points_per_sar=D("1"))]
    assert "تقديرنا" in buy(points_card(rules, is_estimate=True), 100).reason
    assert "estimate" in buy(points_card(rules, is_estimate=True), 100).reason_en
    assert "تقدير" not in buy(points_card(rules), 100).reason


def test_points_stop_at_the_cap_of_one_purchase():
    # 100 points a purchase at most, each worth 0.00170068: a bank's real terms.
    value = D("0.00170068")
    card = points_card(
        [RuleInfo(category="dining", rate_percent=rate_percent(D("3"), value),
                  points_per_sar=D("3"), per_transaction_cap_sar=cap_in_sar(D("100"), value))],
        value_sar=value,
    )
    result = buy(card, 200)  # 600 points without the cap
    assert result.points_earned == D("100")
    assert result.amount_returned_sar == D("0.17")


def test_points_stop_at_the_monthly_cap():
    # Wallet credit: 5% of the amount in riyals, 250 a month at most.
    card = points_card(
        [RuleInfo(category="dining", rate_percent=D("5"), points_per_sar=D("0.05"),
                  monthly_cap_sar=D("250"))],
        unit="riyal", value_sar=D("1"),
    )
    result = buy(card, 1000, spent={"dining": D("4900")})  # 245 earned, 5 left
    assert result.points_earned == D("5.00")
    assert result.amount_returned_sar == D("5.00")


def test_excluded_purchase_earns_no_points():
    card = CardInfo(
        id=8, name="Points Card", reward_type="points", program=program(),
        rules=[RuleInfo(category=None, rate_percent=D("1"), points_per_sar=D("1"))],
        excluded_categories=frozenset({"fuel"}),
    )
    station = MerchantInfo(id=3, category="fuel", mcc="5541", classification_source="official")
    result = buy(card, 100, station)
    assert result.points_earned == D("0")
    assert "البنك يستثني" in result.reason


def test_cashback_card_earns_no_points():
    card = CardInfo(id=9, name="Cash", rules=[RuleInfo(category=None, rate_percent=D("1"))])
    assert buy(card, 100).points_earned is None


# ----------------------------------------------------------- the card files


def card_file(rule, reward_type="points", program_code="mokafaa"):
    card = {"name_ar": "ب", "name_en": "B", "card_type": "credit",
            "total_monthly_cap_sar": None, "reward_type": reward_type, **SOURCE}
    if program_code:
        card["program"] = program_code
    return {
        "bank": {"code": "X", "name_ar": "س", "name_en": "X", "website_url": "https://x.sa"},
        "card": card,
        "cashback_rules": [{"category": None, **rule, **SOURCE}],
        "fees": [], "spending_limits": [], "exclusions": [], "pros": [], "cons": [],
    }


def problems(data):
    return validate_card(data, TODAY, *load_reference_data())


def test_a_points_card_states_points_and_names_its_programme():
    assert problems(card_file({"points_per_sar": 1.5, "monthly_cap_points": 1000})) == []


@pytest.mark.parametrize(
    "data, word",
    [
        (card_file({}), "points_per_sar"),
        # A typed rate could disagree with the points: it must not be there.
        (card_file({"points_per_sar": 1, "rate_percent": 0.4}), "rate_percent"),
        (card_file({"points_per_sar": 1, "monthly_cap_sar": 5}), "monthly_cap_sar"),
        (card_file({"points_per_sar": 1}, program_code="nope"), "program"),
        (card_file({"points_per_sar": 1}, program_code=None), "program"),
        (card_file({"rate_percent": 1, "monthly_cap_sar": None}, reward_type="cashback"), "program"),
        (card_file({"points_per_sar": 1}, reward_type="none", program_code=None), "none"),
    ],
)
def test_a_wrong_points_card_is_refused(data, word):
    assert any(word in message for message in problems(data))


def test_the_programmes_file_is_valid():
    assert validate_programs(read_programs(), TODAY) == []


@pytest.mark.parametrize(
    "change, word",
    [({"value_sar": 0}, "zero"), ({"basis": "guess"}, "basis"), ({"unit": "star"}, "unit"),
     ({"source_url": ""}, "source_url")],
)
def test_a_wrong_programme_is_refused(change, word):
    programs = [{**read_programs()[0], **change}]
    assert any(word in message for message in validate_programs(programs, TODAY))


def test_every_programme_belongs_to_a_card():
    """A programme no card uses would sit in the points converter for nothing."""
    used = {json.loads(p.read_text(encoding="utf-8"))["card"].get("program")
            for p in find_card_files([])}
    assert {p["code"] for p in read_programs()} == used - {None}


# --------------------------------------------- from the files to the database


@pytest.fixture
def session():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        categories, mccs, _ = load_reference_data()
        rows = {code: Category(code=code, name_ar=code, name_en=code) for code in categories}
        session.add_all(rows.values())
        session.add_all(MccCode(mcc=m, description=m, category=rows["other"]) for m in mccs)
        save_programs(session, read_programs())
        yield session


def load(session, name):
    [path] = [p for p in find_card_files([]) if p.stem == name]
    save_card(
        session, json.loads(path.read_text(encoding="utf-8")),
        {c.code: c.id for c in session.scalars(select(Category))},
        {p.code: p for p in session.scalars(select(PointProgram))},
    )
    return session.scalars(select(Card)).one()


def test_loading_works_out_the_rate_from_the_programme(session):
    card = load(session, "alinma_charge_infinite")
    base = next(r for r in card.cashback_rules if r.category_id is None)
    assert card.point_program.code == "akthr"
    assert base.points_per_sar == D("3")
    assert base.rate_percent == D("0.510204")  # 3 x 0.00170068 x 100


def test_a_new_point_value_reaches_the_card_on_the_next_load(session):
    load(session, "alinma_charge_infinite")
    akthr = next(p for p in read_programs() if p["code"] == "akthr")
    save_programs(session, [{**akthr, "value_sar": 0.002}])
    card = load(session, "alinma_charge_infinite")
    base = next(r for r in card.cashback_rules if r.category_id is None)
    assert base.rate_percent == D("0.6")


def test_the_card_page_shows_two_decimals_never_rounded_up(session):
    """0.510204% and 0.170068 riyals: the page must not promise more."""
    card = load(session, "alinma_charge_infinite")
    rows = card_facts(session, card.id, TODAY).rates.rows
    [fuel] = [row for row in rows if "fuel" in row["kinds"]]
    assert (str(fuel["rate"]), str(fuel["purchase_cap"])) == ("0.51", "0.17")
    assert fuel["points"] == D("3")


def test_the_engine_gets_the_programme(session):
    card = load(session, "rajhi_fursan_infinite")
    info = to_card_info(card, {c.id: c.code for c in session.scalars(select(Category))}, TODAY)
    assert info.program.unit == "mile" and info.program.is_estimate
