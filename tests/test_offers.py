"""Offers: only approved offers are public, and the admin needs the password."""

from datetime import date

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


def best_offer(client, card_id):
    """The offer the site uses for a purchase at that shop with this card."""
    body = client.post(
        "/api/recommendations", json={"merchant_id": 1, "amount_sar": "100", "card_ids": [card_id]}
    ).json()
    return body["results"][0]["applied_offer_id"]


def test_admin_is_off_without_a_password(client, monkeypatch):
    monkeypatch.setattr(main, "ADMIN_PASSWORD", "")
    assert client.get("/api/admin/offers", headers={"X-Admin-Password": ""}).status_code == 503


def test_admin_rejects_a_wrong_password(client, admin):
    response = client.get("/api/admin/offers", headers={"X-Admin-Password": "wrong"})
    assert response.status_code == 401


def test_nothing_of_the_admin_opens_without_the_password(client, admin):
    bodies = {
        "/api/admin/offers": NEW_OFFER,
        "/api/admin/offers/extract": {"bank_id": 1, "text": "خصم 20% في المطعم"},
        "/api/admin/offers/{offer_id}/status": {"status": "approved"},
    }
    main.admin_failure_limiter.reset()
    asked = 0
    for path, methods in main.app.openapi()["paths"].items():
        for method in methods if path.startswith("/api/admin/") else ():
            answer = client.request(
                method, path.replace("{offer_id}", "1"), json=bodies[path] if method == "post" else None
            )
            assert answer.status_code == 401, (method, path)
            asked += 1
    main.admin_failure_limiter.reset()
    assert asked == 7


def test_the_offer_form_chooses_from_the_banks_and_their_cards(client, admin):
    assert client.get("/api/admin/banks", headers=admin).json() == [{
        "id": 1, "name_ar": "بنك تجريبي",
        "cards": [{"id": 1, "name_ar": "بطاقة المطاعم"}, {"id": 2, "name_ar": "بطاقة ثابتة"}],
    }]


def test_new_offer_waits_for_approval_then_goes_public(client, admin):
    created = client.post("/api/admin/offers", json=NEW_OFFER, headers=admin)
    assert created.status_code == 201
    offer = created.json()
    assert offer["status"] == "pending_review"
    assert best_offer(client, 1) is None
    assert offer["title_ar"] not in client.get("/offers").text

    approved = client.post(
        f"/api/admin/offers/{offer['id']}/status", json={"status": "approved"}, headers=admin
    )
    assert approved.json()["status"] == "approved"
    assert best_offer(client, 1) == offer["id"]
    assert offer["title_ar"] in client.get("/offers").text


def test_offer_cards_must_belong_to_the_bank_and_url_must_be_https(client, admin):
    bad = dict(NEW_OFFER, card_ids=[999])
    assert client.post("/api/admin/offers", json=bad, headers=admin).status_code == 422
    insecure = dict(NEW_OFFER, source_url="http://example.com/offer")
    assert client.post("/api/admin/offers", json=insecure, headers=admin).status_code == 422


def test_cards_checked_over_60_days_ago_are_listed_for_the_admin(client, admin):
    assert client.get("/api/admin/stale-cards", headers=admin).json() == []
    main.app.dependency_overrides[main.get_today] = lambda: date(2027, 1, 1)
    # Its fee was checked two weeks before the rest: the oldest fact decides.
    [card] = client.get("/api/admin/stale-cards", headers=admin).json()
    assert (card["id"], card["oldest_verified_at"]) == (1, "2026-11-01")


def test_usage_counts_pages_and_recommendations_without_personal_data(client, admin):
    assert client.post("/api/usage", json={"page": "cards"}).status_code == 204
    client.post("/api/usage", json={"page": "cards"})
    client.post("/api/usage", json={"page": "not-a-page"})
    client.post("/api/recommendations", json={
        "merchant_id": 1, "amount_sar": "100", "card_ids": [1],
        "is_international": False, "spent_this_month": {},
    })
    counts = {row["event"]: row["count"] for row in client.get("/api/admin/usage", headers=admin).json()}
    assert counts == {"view:cards": 2, "recommendation": 1}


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
