"""The browser and the server must say the same.

frontend/js/engine.js repeats the rules of recommend.py and savings.py, so that
the compare page can follow a slider, and words.js writes addresses and counts
things as pages.py does. This runs both on every real card and compares them,
the money to the halala. Without Node on the computer these are skipped.
"""

import random
from datetime import date
from decimal import Decimal as D

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend import pages
from backend.catalog import build_catalog, rates_day
from backend.main import to_card_info
from backend.models import Card, Category
from backend.savings import monthly_saving, one_card_month
from backend.validate_cards import find_card_files

TODAY = date(2026, 12, 25)
AMOUNTS = [50, 200, 500, 800, 1500, 2000, 3000, 5000, 10000]
LIMITS = [None, 3000, 7777, 15000]  # a credit limit, or none given

MONTHS = """
const engine = script.createEngine(data.catalog);
const byId = new Map(data.catalog.cards.map((card) => [card.id, card]));
return {
  alone: data.months.map(({ mix, limit }) => data.catalog.cards.map((card) => engine.month(card, mix, limit).back)),
  shared: data.hands.map(({ ids, mix, limit }) => {
    const { back, lines } = engine.split(ids.map((id) => byId.get(id)), mix, limit);
    return { back, cards: lines.map((line) => line.card?.id ?? null) };
  }),
};
"""


@pytest.fixture(scope="module")
def real_cards(real_database):
    """Every card in data/cards: as the browser gets it, and as the engine does."""
    with Session(real_database) as session:
        code_of = {c.id: c.code for c in session.scalars(select(Category))}
        cards = session.scalars(select(Card).order_by(Card.id))
        return build_catalog(session, TODAY), [
            to_card_info(card, code_of, rates_day(TODAY)) for card in cards
        ]


def exact(mix):
    return {category: D(amount) for category, amount in mix.items()}


def test_both_engines_agree_on_every_card(real_cards, run_script):
    catalog, infos = real_cards
    chance = random.Random(24)  # the same months on every run
    categories = [category["code"] for category in catalog["categories"]]
    months = [
        {
            "mix": {c: chance.choice(AMOUNTS) for c in chance.sample(categories, chance.randint(1, 7))},
            "limit": limit,
        }
        for limit in LIMITS
        for _ in range(6)
    ]
    # The card that lets its owner choose is in every fourth hand.
    [chooser] = [info for info in infos if info.choice]
    hands = [
        {
            "ids": list({info.id for info in chance.sample(infos, chance.randint(1, 5))}
                        | ({chooser.id} if turn == 0 else set())),
            **month,
        }
        for month in months
        for turn in range(4)
    ]

    browser = run_script(
        "engine.js", MONTHS, {"catalog": catalog, "months": months, "hands": hands}
    )

    def server_side(month):
        return exact(month["mix"]), month["limit"] and D(month["limit"])

    for month, numbers in zip(months, browser["alone"]):
        for info, number in zip(infos, numbers):
            assert one_card_month(info, *server_side(month)) == D(str(number)), (info.name, month)
    by_id = {info.id: info for info in infos}
    for hand, answer in zip(hands, browser["shared"]):
        saving = monthly_saving([by_id[number] for number in hand["ids"]], *server_side(hand))
        assert saving.optimized_sar == D(str(answer["back"])), hand
        assert [item.best_card_id for item in saving.by_category] == answer["cards"], hand


def test_the_catalog_says_when_something_is_not_known(real_cards):
    catalog, infos = real_cards
    assert len(catalog["cards"]) == len(infos) == len(find_card_files([]))
    fees = [card.get("fee") for card in catalog["cards"]]
    assert None in fees and 0 in fees  # not published is not the same as free
    for card in catalog["cards"]:
        assert (card["reward"] == "points") == ("program" in card)
        assert all(value not in (None, []) for value in card.values())


def test_the_ranking_takes_the_yearly_fee_off(real_cards, run_script):
    catalog, _ = real_cards
    mix = {"groceries": 2000, "dining": 1000, "fuel": 500, "international": 400}

    ranked = run_script("engine.js", """
        return script.createEngine(data.catalog).rank(data.catalog.cards, data.mix)
          .map(({ card, month, back, fee, net }) => ({ id: card.id, month: month.back, back, fee, net }));
    """, {"catalog": catalog, "mix": mix})

    paying = {card["id"]: card for card in catalog["cards"] if card["reward"] != "none"}
    assert {row["id"] for row in ranked} == set(paying)
    for row in ranked:
        assert row["back"] == pytest.approx(row["month"] * 12)
        assert row["fee"] == paying[row["id"]].get("fee")
        assert row["net"] == pytest.approx(row["back"] - (row["fee"] or 0))
    # Best first. A card whose fee is not published cannot be called the best.
    known = [row["net"] for row in ranked if row["fee"] is not None]
    assert known == sorted(known, reverse=True)
    assert [row["fee"] is None for row in ranked] == sorted(row["fee"] is None for row in ranked)


# ------------------------------------------------------ words and addresses


@pytest.mark.parametrize("lang", ["ar", "en"])
def test_both_write_the_same_addresses(real_cards, run_script, lang):
    catalog, _ = real_cards
    written = run_script("words.js", "return data.map(script.cardLink)", catalog["cards"], lang)
    assert written == [pages.address(pages.card_path(card), lang) for card in catalog["cards"]]


@pytest.mark.parametrize("lang", ["ar", "en"])
def test_both_count_the_same_way(run_script, lang):
    numbers = [1, 2, 3, 10, 11, 100, 103, 110, 250, 1000, 1.5, 10.6]
    written = run_script(
        "words.js", "return data.numbers.map((n) => script.count(n, ...data.words))",
        {"numbers": numbers, "words": pages.POINTS}, lang,
    )
    assert written == [pages.count(lang, n, pages.POINTS) for n in numbers]


def test_a_number_is_read_the_way_people_type_it(run_script):
    typed = {
        "1250": 1250, "1,250": 1250, "1,250.5": 1250.5, "99,5": 99.5, "\u0661\u0662\u0665": 125,
        "\u06f1\u06f2": 12, "\u0661\u066c\u0662\u0665\u0660\u066b\u0665": 1250.5, " 40 ": 40, ".5": 0.5,
        "": None, "abc": None, "-5": None, "1.2.3": None, "1e5": None,
    }
    read = run_script("words.js", "return data.map(script.readNumber)", list(typed))
    assert dict(zip(typed, read)) == typed


def test_markup_from_outside_is_shown_as_text(run_script):
    drawn = run_script("words.js", """
        const node = {};
        script.draw(node, script.html`<b title="${data}">${data}</b>${[data]}${null}${false}`);
        return node.innerHTML;
    """, "<img src=x onerror='alert(1)'>\"&")
    assert drawn.count("<") == 2  # only the <b> and its end
    assert "&lt;img src=x onerror=&#39;alert(1)&#39;&gt;&quot;&amp;" in drawn
