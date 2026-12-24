"""Shared fixtures for the API tests.

pytest loads conftest.py automatically, so every test file in this folder can
ask for the "client" fixture without importing it.
"""

from datetime import date
from decimal import Decimal as D

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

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
)

TODAY = date(2026, 11, 15)
SOURCE = dict(source_url="https://example.com", verified_at=TODAY)


@pytest.fixture
def client():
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
    yield TestClient(app)
    app.dependency_overrides.clear()
    engine.dispose()  # close the in-memory database
