"""Tests for the API endpoints.

The "client" fixture (see conftest.py) gives each test a brand-new in-memory
database filled with a little fake data, and a fixed "today", so the real
database file is never touched and results never depend on the day the tests
run.
"""

import pytest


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


# --------------------------------------------------------------------- health


def test_health_answers_ok_when_the_database_is_reachable(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_hosted_postgres_urls_get_the_installed_driver():
    from backend.database import with_driver

    assert with_driver("postgres://u:p@host/db") == "postgresql+psycopg://u:p@host/db"
    assert with_driver("postgresql://u:p@host/db?sslmode=require") == (
        "postgresql+psycopg://u:p@host/db?sslmode=require"
    )
    assert with_driver("sqlite:///data/x.db") == "sqlite:///data/x.db"
    assert with_driver("postgresql+psycopg://u:p@host/db") == "postgresql+psycopg://u:p@host/db"


# --------------------------------------------------------------- card details


def test_card_details_carry_a_source_and_date_on_every_fact(client):
    response = client.get("/api/cards/1")
    assert response.status_code == 200
    card = response.json()

    assert card["name_en"] == "Dining Card"
    assert card["bank_name_ar"] == "بنك تجريبي"
    facts = [card] + card["cashback_rules"] + card["fees"] + card["spending_limits"] + card["exclusions"]
    assert len(facts) == 6
    for fact in facts:
        assert fact["source_url"].startswith("https://")
        assert fact["verified_at"]

    # Each fact keeps its own source, not the card's.
    assert card["fees"][0]["source_url"] == "https://example.com/fees"
    assert card["fees"][0]["verified_at"] == "2026-11-01"


def test_card_details_list_the_base_rate_first(client):
    rules = client.get("/api/cards/1").json()["cashback_rules"]
    assert [rule["category_code"] for rule in rules] == [None, "dining"]
    assert rules[1]["category_name_ar"] == "مطاعم"
    assert rules[1]["rate_percent"] == "5.00"
    assert rules[1]["monthly_cap_sar"] == "100.00"


def test_card_details_split_notes_into_pros_and_cons(client):
    card = client.get("/api/cards/1").json()
    assert card["pros"] == ["نسبة عالية في المطاعم"]
    assert card["cons"] == ["رسوم سنوية"]
    assert card["exclusions"][0]["mcc"] == "5541"


def test_card_details_of_an_unknown_card_is_404_in_arabic(client):
    response = client.get("/api/cards/999")
    assert response.status_code == 404
    assert response.json()["detail"] == "البطاقة غير موجودة"


# ------------------------------------------------------------------- frontend


def test_home_is_the_recommendation_page_and_frontend_files_are_served(client):
    home = client.get("/")
    assert home.status_code == 200
    assert 'id="purchase-form"' in home.text
    assert client.get("/js/index.js").status_code == 200

    page = client.get("/cards.html")
    assert page.status_code == 200
    assert 'dir="rtl"' in page.text
    assert client.get("/js/storage.js").status_code == 200
    for name in ("savings.html", "card.html", "about.html", "js/common.js"):
        assert client.get("/" + name).status_code == 200, name
