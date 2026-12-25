"""Offers: the ones in data/offers.json are complete and leave when they end,
only approved ones from the admin page are public, and the admin needs the
password."""

import re
from dataclasses import replace
from datetime import date, timedelta

import pytest

import backend.main as main
import backend.offers as offers
from backend.names import BANKS
from backend.pages import ends_soon

PASSWORD = "test-admin-password"


@pytest.fixture
def admin(monkeypatch):
    monkeypatch.setattr(main, "ADMIN_PASSWORD", PASSWORD)
    return {"X-Admin-Password": PASSWORD}


NEW_OFFER = {
    "bank_id": 1,
    "merchant_id": 1,
    "card_ids": [1],
    "title_ar": "خصم للعملاء الجدد في المطعم",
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


# ------------------------------------------------------- data/offers.json

TODAY = date(2026, 12, 24)  # the day of the "site" fixture


def all_offers():
    file = offers.read_file()
    return [*file["cards"], *(offer for shop in file["shops"] for offer in shop.offers)]


def test_every_offer_in_the_file_is_complete():
    file = offers.read_file()
    assert len(all_offers()) > 100
    assert set(file["lists"]) <= set(BANKS)
    for shop in file["shops"]:
        assert shop.offers and shop.topic in offers.TOPICS, shop.name
    for offer in all_offers():
        assert offer.bank in BANKS, offer
        assert offer.source_url.startswith("https://"), offer
        assert offer.start is None or offer.start <= offer.end, offer
        assert offer.verified_at <= offer.end, offer


def test_every_sentence_in_the_offers_file_is_in_both_languages():
    file = offers.read_file()
    pairs = [shop.name for shop in file["shops"]]
    for offer in all_offers():
        pairs += [offer.deal, *(offer.text if isinstance(offer, offers.CardOffer) else [offer.text, offer.cards])]
        if getattr(offer, "watch", None):
            pairs.append(offer.watch)
    for arabic, english in pairs:
        assert arabic.strip() and english.strip()
        assert not re.search(r"[\u0600-\u06ff]", english), english
        assert not re.search("[\u2013\u2014]", arabic + english), arabic


def test_a_shop_has_one_coupon_and_every_coupon_its_own_address(site):
    ids = [shop.id for shop in offers.read_file()["shops"]]
    assert len(ids) == len(set(ids)) and all(ids)
    # Nor may a shop take the address of something else on the page.
    on_page = re.findall(r'\bid="([^"]+)"', site.get("/offers").text)
    assert len(on_page) == len(set(on_page))


def test_every_card_an_offer_names_is_one_of_ours(site):
    text = site.get("/offers").text
    ids = main.app.state.catalog.ids
    for offer in offers.read_file()["cards"]:
        for name in offer.cards:
            assert f'href="/card/{ids[offer.bank, name]}-' in text, name


def on(day):
    main.app.dependency_overrides[main.get_today] = lambda: day


def test_an_offer_leaves_the_day_after_it_ends(site):
    last_day = max(offer.end for offer in all_offers())
    on(last_day)
    assert "ينتهي اليوم" in site.get("/offers").text
    on(last_day + timedelta(days=1))
    assert "لا توجد عروض الآن" in site.get("/offers").text


def test_an_offer_waits_for_its_first_day():
    offer = replace(offers.read_file()["cards"][0], start=TODAY, end=TODAY)
    assert offers.is_running(offer, TODAY)
    assert not offers.is_running(offer, TODAY - timedelta(days=1))
    assert not offers.is_running(offer, TODAY + timedelta(days=1))


def test_an_approved_offer_joins_the_coupon_of_its_shop(client, monkeypatch):
    from_file = replace(offers.read_file()["shops"][0].offers[0],
                        start=None, end=date(2026, 11, 30), code="FROMFILE")
    shop = offers.Shop(("مطعم تجريبي", "Demo Diner"), "food", (from_file,))
    monkeypatch.setattr(offers, "read_file", lambda: {"cards": (), "shops": (shop,), "lists": {}})
    text = client.get("/offers").text
    assert text.count('class="coupon"') == 1
    assert "FROMFILE" in text and "FAKE10" in text


@pytest.mark.parametrize("days, arabic, english", [
    (0, "ينتهي اليوم", "Ends today"), (1, "ينتهي غداً", "Ends tomorrow"),
    (2, "ينتهي بعد يومين", "Ends in 2 days"), (7, "ينتهي بعد 7 أيام", "Ends in 7 days"),
    (8, None, None),
])
def test_the_last_week_of_an_offer_shows(days, arabic, english):
    end = TODAY + timedelta(days=days)
    assert (ends_soon("ar", end, TODAY), ends_soon("en", end, TODAY)) == (arabic, english)
