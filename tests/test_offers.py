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
