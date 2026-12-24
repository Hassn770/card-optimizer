"""The browser and the server must give the same numbers.

frontend/js/engine.js repeats the rules of recommend.py and savings.py, so that
the compare page can follow a slider. This runs both on every real card, with
the same months of spending, and compares them to the halala. Without Node on
the computer the test is skipped.
"""

import json
import random
import shutil
import subprocess
from datetime import date
from decimal import Decimal as D

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.catalog import build_catalog
from backend.database import PROJECT_ROOT
from backend.load_cards import save_card
from backend.main import to_card_info
from backend.models import Base, Card, Category, MccCode
from backend.points import save_programs
from backend.savings import monthly_saving, one_card_month
from backend.validate_cards import find_card_files, load_reference_data, read_programs

ENGINE = PROJECT_ROOT / "frontend" / "js" / "engine.js"
AMOUNTS = [50, 200, 500, 800, 1500, 2000, 3000, 5000, 10000]

SCRIPT = """
const { createEngine } = await import(process.argv[1]);
let text = "";
for await (const part of process.stdin) text += part;
const { catalog, mixes, hands } = JSON.parse(text);
const engine = createEngine(catalog);
const byId = new Map(catalog.cards.map((card) => [card.id, card]));
console.log(JSON.stringify({
  alone: mixes.map((mix) => catalog.cards.map((card) => engine.month(card, mix).back)),
  shared: hands.map(({ ids, mix }) => {
    const { back, lines } = engine.split(ids.map((id) => byId.get(id)), mix);
    return { back, cards: lines.map((line) => line.card?.id ?? null) };
  }),
}));
"""


@pytest.fixture(scope="module")
def real_cards():
    """Every card in data/cards: as the browser gets it, and as the engine does."""
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    codes, mccs, _ = load_reference_data()
    with Session(engine) as session:
        session.add_all(Category(code=c, name_ar=c, name_en=c) for c in sorted(codes))
        session.flush()
        ids = {c.code: c.id for c in session.scalars(select(Category))}
        session.add_all(
            MccCode(mcc=mcc, description=mcc, category_id=ids["other"]) for mcc in mccs
        )
        save_programs(session, read_programs())
        programs = {p.code: p for p in session.scalars(select(Card.point_program.entity.class_))}
        for path in find_card_files([]):
            save_card(session, json.loads(path.read_text(encoding="utf-8")), ids, programs)
        session.commit()
        code_of = {number: code for code, number in ids.items()}
        infos = [to_card_info(card, code_of) for card in session.scalars(select(Card).order_by(Card.id))]
        return build_catalog(session), infos


def in_the_browser(catalog, mixes, hands):
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is not installed")
    answer = subprocess.run(
        [node, "--input-type=module", "-e", SCRIPT, ENGINE.as_uri()],
        input=json.dumps({"catalog": catalog, "mixes": mixes, "hands": hands}, default=str),
        capture_output=True, text=True, timeout=60, check=False,
    )
    assert answer.returncode == 0, answer.stderr
    return json.loads(answer.stdout)


def exact(mix):
    return {category: D(amount) for category, amount in mix.items()}


def test_both_engines_agree_on_every_card(real_cards):
    catalog, infos = real_cards
    chance = random.Random(24)  # the same months on every run
    categories = [category["code"] for category in catalog["categories"]]
    mixes = [
        {c: chance.choice(AMOUNTS) for c in chance.sample(categories, chance.randint(1, 7))}
        for _ in range(8)
    ]
    hands = [
        {"ids": [info.id for info in chance.sample(infos, chance.randint(1, 5))], "mix": mix}
        for mix in mixes
        for _ in range(4)
    ]

    browser = in_the_browser(catalog, mixes, hands)

    for mix, numbers in zip(mixes, browser["alone"]):
        for info, number in zip(infos, numbers):
            assert one_card_month(info, exact(mix)) == D(str(number)), (info.name, mix)
    by_id = {info.id: info for info in infos}
    for hand, answer in zip(hands, browser["shared"]):
        saving = monthly_saving([by_id[number] for number in hand["ids"]], exact(hand["mix"]))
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
