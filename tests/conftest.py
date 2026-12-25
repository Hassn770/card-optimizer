"""Shared fixtures for the API tests.

pytest loads conftest.py automatically, so every test file in this folder can
ask for the "client" fixture without importing it.
"""

import json
import shutil
import subprocess
from datetime import date
from decimal import Decimal as D

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.database import PROJECT_ROOT
from backend.load_cards import save_card
from backend.main import app, correction_limiter, get_session, get_today
from backend.models import (
    Bank,
    Base,
    Card,
    CardExclusion,
    CardFee,
    CardNote,
    CardSpendingLimit,
    CashbackRule,
    Category,
    MccCode,
    Merchant,
    Offer,
    PointProgram,
)
from backend.names import BANK_LOGOS, BANKS
from backend.points import save_programs
from backend.validate_cards import find_card_files, load_reference_data, read_programs

TODAY = date(2026, 11, 15)
SOURCE = dict(source_url="https://example.com", verified_at=TODAY)


@pytest.fixture
def client(monkeypatch):
    # Every real bank has these two in backend/names.py; the pages need them.
    monkeypatch.setitem(BANKS, "DEMO", ("بنك تجريبي", "Demo Bank"))
    monkeypatch.setitem(BANK_LOGOS, "DEMO", "demo.svg")
    # StaticPool keeps one connection, so every session sees the same
    # in-memory database.
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine)

    with TestSession() as session:
        dining = Category(id=1, code="dining", name_ar="مطاعم", name_en="Dining")
        fuel = Category(id=2, code="fuel", name_ar="وقود", name_en="Fuel")
        other = Category(id=3, code="other", name_ar="أخرى", name_en="Other")
        session.add_all([dining, fuel, other])
        session.add(MccCode(mcc="5812", description="Restaurants", category=dining))
        session.add(MccCode(mcc="5541", description="Service stations", category=fuel))

        bank = Bank(
            id=1, code="DEMO", name_ar="بنك تجريبي", name_en="DEMO BANK",
            website_url="https://example.com",
        )
        dining_card = Card(
            id=1, bank=bank, name_ar="بطاقة المطاعم", name_en="Dining Card",
            card_type="credit", **SOURCE,
        )
        dining_card.cashback_rules = [
            CashbackRule(category=dining, rate_percent=D("5"), monthly_cap_sar=D("100"), **SOURCE),
            CashbackRule(category=None, rate_percent=D("1"), **SOURCE),
        ]
        dining_card.exclusions = [
            CardExclusion(mcc="5541", description_ar="الوقود مستثنى", **SOURCE)
        ]
        dining_card.fees = [
            CardFee(
                fee_type="annual", amount=D("300"), unit="SAR",
                source_url="https://example.com/fees", verified_at=date(2026, 11, 1),
            )
        ]
        dining_card.spending_limits = [
            CardSpendingLimit(limit_type="min_monthly_spend", amount_sar=D("1000"), **SOURCE)
        ]
        dining_card.notes = [
            CardNote(kind="con", text_ar="رسوم سنوية", sort_order=1),
            CardNote(kind="pro", text_ar="نسبة عالية في المطاعم", sort_order=1),
        ]
        flat_card = Card(
            id=2, bank=bank, name_ar="بطاقة ثابتة", name_en="Flat Card",
            card_type="mada", **SOURCE,
        )
        flat_card.cashback_rules = [CashbackRule(category=None, rate_percent=D("2"), **SOURCE)]
        flat_card.fees = [CardFee(fee_type="annual", amount=D("0"), unit="SAR", **SOURCE)]

        restaurant = Merchant(
            id=1, name_ar="مطعم تجريبي", name_en="Demo Diner",
            category=dining, mcc="5812", classification_source="estimated",
        )
        station = Merchant(
            id=2, name_ar="محطة تجريبية", name_en="Demo Station",
            category=fuel, mcc="5541", classification_source="confirmed",
        )
        session.add_all([bank, dining_card, flat_card, restaurant, station])

        common = dict(
            bank=bank, merchant=restaurant, discount_percent=D("10"),
            start_date=date(2026, 11, 1), end_date=date(2026, 11, 30),
            stacks_with_cashback=True, cards=[flat_card], **SOURCE,
        )
        session.add(Offer(id=1, title_ar="عرض معتمد", status="approved", promo_code="FAKE10", **common))
        session.add(
            Offer(id=2, title_ar="عرض قيد المراجعة", status="pending_review",
                  **{**common, "discount_percent": D("90")})
        )
        session.commit()

    def override_session():
        session = TestSession()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_today] = lambda: TODAY
    correction_limiter.reset()  # each test starts with a clean rate limit
    app.state.catalog = None  # and with the cards of its own database
    app.state.offers = (None, None)  # and has not looked for offers yet
    yield TestClient(app)
    app.dependency_overrides.clear()
    engine.dispose()  # close the in-memory database


@pytest.fixture(scope="session")
def real_database():
    """Every card in data/cards, in a database of its own. Only for reading."""
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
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
        programs = {p.code: p for p in session.scalars(select(PointProgram))}
        for path in find_card_files([]):
            save_card(session, json.loads(path.read_text(encoding="utf-8")), ids, programs)
        session.commit()
    yield engine
    engine.dispose()


@pytest.fixture
def site(real_database):
    """The site with the real cards, as people see it."""

    def session():
        with Session(real_database) as session:
            yield session

    app.dependency_overrides[get_session] = session
    app.dependency_overrides[get_today] = lambda: date(2026, 12, 24)
    app.state.catalog = None
    app.state.offers = (None, None)
    yield TestClient(app, follow_redirects=False)
    app.dependency_overrides.clear()


@pytest.fixture(scope="session")
def run_script():
    """Run one of the site's own scripts: run_script("words.js", code, data).

    The code sees what the script exports as "script", and the data as "data".
    "stored" is what the browser had in its localStorage before, and "cookie"
    the cookies a script can read.
    Without Node on the computer the test is skipped.
    """
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is not installed")

    def run(name, code, data=None, lang="ar", stored=None, cookie=""):
        program = f"""
            let text = "";
            for await (const part of process.stdin) text += part;
            const data = JSON.parse(text);
            globalThis.document = {{ cookie: {json.dumps(cookie)}, documentElement: {{ lang: {json.dumps(lang)}, dataset: {{}},
                attributes: new Set(),
                toggleAttribute(name, isOn) {{ this.attributes[isOn ? "add" : "delete"](name); }} }} }};
            const kept = new Map(Object.entries({json.dumps(stored or {})}));
            Object.defineProperty(globalThis, "localStorage", {{ value: {{
                getItem: (key) => kept.get(key) ?? null,
                setItem: (key, value) => kept.set(key, String(value)),
                removeItem: (key) => kept.delete(key),
            }} }});
            globalThis.addEventListener = () => {{}};
            const script = await import({json.dumps((PROJECT_ROOT / "frontend/js" / name).as_uri())});
            const answer = await (async () => {{ {code} }})();
            console.log(JSON.stringify(answer));
        """
        done = subprocess.run(
            [node, "--input-type=module", "-e", program], input=json.dumps(data, default=str),
            capture_output=True, text=True, timeout=60, check=False,
        )
        assert done.returncode == 0, done.stderr
        return json.loads(done.stdout)

    return run
