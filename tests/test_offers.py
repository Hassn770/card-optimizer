"""Offers: only approved offers are public, and the admin needs the password."""

import pytest

import backend.main as main

PASSWORD = "test-admin-password"


@pytest.fixture
def admin(monkeypatch):
    monkeypatch.setattr(main, "ADMIN_PASSWORD", PASSWORD)
    return {"X-Admin-Password": PASSWORD}


NEW_OFFER = {
    "bank_id": 1,
    "merchant_id": 1,
    "card_ids": [1],
    "title_ar": "خصم 15% في المطعم",
    "discount_percent": "15",
    "start_date": "2026-11-10",
    "end_date": "2026-11-20",
    "source_url": "https://example.com/offer",
}


def test_public_list_shows_only_approved_offers(client):
    titles = [o["title_ar"] for o in client.get("/api/offers").json()]
    assert titles == ["عرض معتمد"]


def test_public_list_filters_by_card(client):
    assert client.get("/api/offers?card_ids=1").json() == []
    assert len(client.get("/api/offers?card_ids=2").json()) == 1


def test_admin_is_off_without_a_password(client, monkeypatch):
    monkeypatch.setattr(main, "ADMIN_PASSWORD", "")
    assert client.get("/api/admin/offers", headers={"X-Admin-Password": ""}).status_code == 503


def test_admin_rejects_a_wrong_password(client, admin):
    response = client.get("/api/admin/offers", headers={"X-Admin-Password": "wrong"})
    assert response.status_code == 401


def test_new_offer_waits_for_approval_then_goes_public(client, admin):
    created = client.post("/api/admin/offers", json=NEW_OFFER, headers=admin)
    assert created.status_code == 201
    offer = created.json()
    assert offer["status"] == "pending_review"
    assert client.get("/api/offers?card_ids=1").json() == []

    approved = client.post(
        f"/api/admin/offers/{offer['id']}/status", json={"status": "approved"}, headers=admin
    )
    assert approved.json()["status"] == "approved"
    assert [o["id"] for o in client.get("/api/offers?card_ids=1").json()] == [offer["id"]]


def test_offer_cards_must_belong_to_the_bank_and_url_must_be_https(client, admin):
    bad = dict(NEW_OFFER, card_ids=[999])
    assert client.post("/api/admin/offers", json=bad, headers=admin).status_code == 422
    insecure = dict(NEW_OFFER, source_url="http://example.com/offer")
    assert client.post("/api/admin/offers", json=insecure, headers=admin).status_code == 422


def test_card_older_than_60_days_needs_verification(client, admin):
    from datetime import date

    assert client.get("/api/cards/1").json()["needs_verification"] is False
    main.app.dependency_overrides[main.get_today] = lambda: date(2027, 2, 1)
    detail = client.get("/api/cards/1").json()
    assert detail["needs_verification"] is True
    assert detail["oldest_verified_at"] == "2026-11-01"
    stale = client.get("/api/admin/stale-cards", headers=admin).json()
    assert 1 in [card["id"] for card in stale]


def test_usage_counts_pages_and_recommendations_without_personal_data(client, admin):
    assert client.post("/api/usage", json={"page": "banks"}).status_code == 204
    client.post("/api/usage", json={"page": "banks"})
    client.post("/api/usage", json={"page": "not-a-page"})
    client.post("/api/recommendations", json={
        "merchant_id": 1, "amount_sar": "100", "card_ids": [1],
        "is_international": False, "spent_this_month": {},
    })
    counts = {row["event"]: row["count"] for row in client.get("/api/admin/usage", headers=admin).json()}
    assert counts == {"view:banks": 2, "recommendation": 1}


def test_extract_is_off_without_an_api_key(client, admin, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    response = client.post(
        "/api/admin/offers/extract", json={"bank_id": 1, "text": "خصم 20% في المطعم"}, headers=admin
    )
    assert response.status_code == 503


def test_extract_suggests_merchant_and_cards_and_saves_nothing(client, admin, monkeypatch):
    from backend.offer_agent import Extraction, ExtractedOffer, UnclearField

    def fake_extract(text, bank_name, today):
        return Extraction(offers=[ExtractedOffer(
            title_ar="خصم 20%", merchant_name="Restaurant", card_names=["Dining Card"],
            discount_percent="20", max_discount_sar=None, min_spend_sar=None,
            start_date=None, end_date="2026-11-30", promo_code=None, stacks_with_cashback=None,
            unclear=[UnclearField(field="start_date", reason="النص لا يذكر تاريخ البداية")],
        )])

    monkeypatch.setattr(main, "extract_offers", fake_extract)
    before = len(client.get("/api/admin/offers", headers=admin).json())
    [offer] = client.post(
        "/api/admin/offers/extract", json={"bank_id": 1, "text": "نص عرض للتجربة فقط"}, headers=admin
    ).json()
    assert offer["suggested_card_ids"] == [1]
    assert offer["start_date"] is None and offer["unclear"][0]["field"] == "start_date"
    assert len(client.get("/api/admin/offers", headers=admin).json()) == before
