"""Tests for the API endpoints.

Each test gets a brand-new in-memory database filled with a little fake data,
and a fixed "today", so the real database file is never touched and results
never depend on the day the tests run.
"""

from datetime import date
from decimal import Decimal as D

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.main import app, get_session, get_today
from backend.models import (
    Bank,
    Base,
    Card,
    CardExclusion,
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
        flat_card = Card(
            id=2, bank=bank, name_ar="بطاقة ثابتة", name_en="Flat Card",
            card_type="mada", **SOURCE,
        )
        flat_card.cashback_rules = [CashbackRule(category=None, rate_percent=D("2"), **SOURCE)]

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
    yield TestClient(app)
    app.dependency_overrides.clear()


# ---------------------------------------------------------------- GET /api/banks


def test_banks_lists_banks_with_their_cards(client):
    response = client.get("/api/banks")

    assert response.status_code == 200
    banks = response.json()
    assert len(banks) == 1
    assert banks[0]["code"] == "DEMO"
    assert [card["name_en"] for card in banks[0]["cards"]] == ["Dining Card", "Flat Card"]
    assert banks[0]["cards"][0]["verified_at"] == "2026-11-15"


# ------------------------------------------------------ GET /api/merchants/search


def test_search_finds_merchant_in_arabic_and_english(client):
    for query in ("مطعم", "diner", "Demo Diner"):
        response = client.get("/api/merchants/search", params={"q": query})
        assert response.status_code == 200
        assert response.json()[0]["id"] == 1, query


def test_search_result_says_when_classification_is_estimated(client):
    result = client.get("/api/merchants/search", params={"q": "diner"}).json()[0]

    assert result["is_estimated"] is True
    assert result["category_code"] == "dining"


def test_search_with_no_match_returns_empty_list_not_error(client):
    response = client.get("/api/merchants/search", params={"q": "zzzzzz"})

    assert response.status_code == 200
    assert response.json() == []


def test_search_without_query_is_rejected_in_arabic(client):
    response = client.get("/api/merchants/search")

    assert response.status_code == 422
    assert "نص البحث" in response.json()["detail"]


# ---------------------------------------------------- POST /api/recommendations


def test_recommendation_ranks_cards_and_applies_approved_offer(client):
    # Flat card: offer 10% of 400 = 40, plus 2% of the 360 charged = 7.20.
    # Dining card: 5% of 400 = 20.
    response = client.post(
        "/api/recommendations",
        json={"merchant_id": 1, "amount_sar": "400", "card_ids": [1, 2]},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["is_estimated"] is True
    assert body["merchant"]["name_en"] == "Demo Diner"
    first, second = body["results"]
    assert first["card_id"] == 2
    assert first["amount_returned_sar"] == "47.20"
    assert first["applied_offer_id"] == 1
    assert first["offer_end_date"] == "2026-11-30"
    assert first["promo_code"] == "FAKE10"
    assert second["card_id"] == 1
    assert second["amount_returned_sar"] == "20.00"
    assert second["bank_name_ar"] == "بنك تجريبي"


def test_pending_offer_never_reaches_the_engine(client):
    # Offer 2 is 90% but still pending review; it must not be applied.
    body = client.post(
        "/api/recommendations",
        json={"merchant_id": 1, "amount_sar": "400", "card_ids": [2]},
    ).json()

    assert body["results"][0]["applied_offer_id"] == 1


def test_recommendation_uses_spending_to_apply_the_cap(client):
    # 1400 already spent on dining -> 70 of the 100 cap used -> 30 left.
    body = client.post(
        "/api/recommendations",
        json={
            "merchant_id": 1,
            "amount_sar": "1000",
            "card_ids": [1],
            "spent_this_month": {"1": {"dining": "1400"}},
        },
    ).json()

    assert body["results"][0]["amount_returned_sar"] == "30.00"


def test_recommendation_applies_card_exclusions_from_database(client):
    body = client.post(
        "/api/recommendations",
        json={"merchant_id": 2, "amount_sar": "100", "card_ids": [1, 2]},
    ).json()

    assert body["is_estimated"] is False
    assert [r["card_id"] for r in body["results"]] == [2, 1]
    assert body["results"][1]["amount_returned_sar"] == "0.00"


def test_recommendation_for_unknown_merchant_uses_base_rates(client):
    body = client.post(
        "/api/recommendations",
        json={"merchant_id": None, "amount_sar": "100", "card_ids": [1, 2]},
    ).json()

    assert body["merchant"] is None
    assert body["is_estimated"] is True
    assert [r["amount_returned_sar"] for r in body["results"]] == ["2.00", "1.00"]


def test_merchant_that_does_not_exist_is_404_in_arabic(client):
    response = client.post(
        "/api/recommendations",
        json={"merchant_id": 999, "amount_sar": "100", "card_ids": [1]},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "التاجر غير موجود"


def test_card_that_does_not_exist_is_404_and_names_it(client):
    response = client.post(
        "/api/recommendations",
        json={"merchant_id": 1, "amount_sar": "100", "card_ids": [1, 77]},
    )

    assert response.status_code == 404
    assert "77" in response.json()["detail"]


@pytest.mark.parametrize(
    "payload, expected_word",
    [
        ({"merchant_id": 1, "amount_sar": "0", "card_ids": [1]}, "المبلغ"),
        ({"merchant_id": 1, "amount_sar": "-5", "card_ids": [1]}, "المبلغ"),
        ({"merchant_id": 1, "amount_sar": "abc", "card_ids": [1]}, "المبلغ"),
        ({"merchant_id": 1, "card_ids": [1]}, "المبلغ"),
        ({"merchant_id": 1, "amount_sar": "100", "card_ids": []}, "البطاقات"),
        ({"merchant_id": 1, "amount_sar": "100"}, "البطاقات"),
        (
            {"merchant_id": 1, "amount_sar": "100", "card_ids": [1],
             "spent_this_month": {"1": {"pizza": "5"}}},
            "فئة غير معروفة",
        ),
        (
            {"merchant_id": 1, "amount_sar": "100", "card_ids": [1],
             "spent_this_month": {"1": {"dining": "-5"}}},
            "سالباً",
        ),
    ],
)
def test_invalid_request_is_422_with_arabic_message(client, payload, expected_word):
    response = client.post("/api/recommendations", json=payload)

    assert response.status_code == 422
    assert expected_word in response.json()["detail"]


def test_broken_json_is_422_with_arabic_message(client):
    response = client.post(
        "/api/recommendations",
        content="{oops",
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "البيانات المرسلة غير صحيحة: صيغة JSON غير صحيحة"
