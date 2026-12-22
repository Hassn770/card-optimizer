"""Tests for the API endpoints.

The "client" fixture (see conftest.py) gives each test a brand-new in-memory
database filled with a little fake data, and a fixed "today", so the real
database file is never touched and results never depend on the day the tests
run.
"""

import pytest

from backend.database import PROJECT_ROOT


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


def test_home_is_the_card_showcase_and_frontend_files_are_served(client):
    home = client.get("/")
    assert home.status_code == 200
    assert 'id="carousel"' in home.text
    assert "/compare.html?category=" in home.text
    assert client.get("/js/home.js").status_code == 200

    recommend = client.get("/recommend.html")
    assert recommend.status_code == 200
    assert 'id="purchase-form"' in recommend.text
    assert client.get("/js/recommend.js").status_code == 200

    page = client.get("/cards.html")
    assert page.status_code == 200
    assert 'dir="rtl"' in page.text
    assert client.get("/js/storage.js").status_code == 200
    for name in ("savings.html", "card.html", "about.html", "compare.html",
                 "js/common.js", "js/cardface.js", "js/compare.js"):
        assert client.get("/" + name).status_code == 200, name


# ------------------------------------------------------------ GET /api/compare


def test_banks_list_carries_fee_and_best_rate(client):
    cards = client.get("/api/banks").json()[0]["cards"]
    for card in cards:
        assert "annual_fee_sar" in card
        assert "best_rate_percent" in card
        assert "E" not in card["best_rate_percent"]  # never "1E+1"


def test_compare_ranks_every_card_by_yearly_net(client):
    response = client.get("/api/compare", params={"category": "dining", "monthly_sar": "1000"})

    assert response.status_code == 200
    body = response.json()
    assert body["category_code"] == "dining"
    nets = [float(row["yearly_net_sar"]) for row in body["results"]]
    assert nets == sorted(nets, reverse=True)
    assert len(body["results"]) == len(client.get("/api/banks").json()[0]["cards"])
    for row in body["results"]:
        expected = float(row["monthly_return_sar"]) * 12 - float(row["annual_fee_sar"])
        assert float(row["yearly_net_sar"]) == pytest.approx(expected)


def test_compare_unknown_category_is_404_in_arabic(client):
    response = client.get("/api/compare", params={"category": "nope"})
    assert response.status_code == 404
    assert response.json()["detail"] == "الفئة غير موجودة"


# ---------------------------------------------------- conditions and fees


def test_minimum_monthly_spend_is_stated_with_what_is_left(client):
    body = client.post(
        "/api/recommendations",
        json={"merchant_id": 1, "amount_sar": "100", "card_ids": [1],
              "spent_this_month": {"1": {"dining": "300"}}},
    ).json()

    # The dining card needs 1000 SAR a month; 300 recorded + 100 now = 400.
    conditions = body["results"][0]["conditions"]
    assert len(conditions) == 1
    assert "1000" in conditions[0] and "600" in conditions[0]


def test_minimum_monthly_spend_reached_says_so(client):
    body = client.post(
        "/api/recommendations",
        json={"merchant_id": 1, "amount_sar": "100", "card_ids": [1],
              "spent_this_month": {"1": {"other": "900"}}},
    ).json()

    assert "يحقق الشرط" in body["results"][0]["conditions"][0]


def test_card_without_conditions_has_an_empty_list(client):
    body = client.post(
        "/api/recommendations",
        json={"merchant_id": 1, "amount_sar": "100", "card_ids": [2]},
    ).json()

    assert body["results"][0]["conditions"] == []


def test_savings_show_each_card_yearly_net_after_its_annual_fee(client):
    body = client.post(
        "/api/savings",
        json={"card_ids": [1, 2], "monthly_spending": {"dining": "400"}},
    ).json()

    totals = {row["card_id"]: row for row in body["single_card_totals"]}
    # Dining card: 5% of 400 = 20 a month, 240 a year, minus a 300 fee.
    assert totals[1]["returned_sar"] == "20.00"
    assert totals[1]["annual_fee_sar"] == "300.00"
    assert totals[1]["yearly_net_sar"] == "-60.00"
    # Flat card: 2% of 400 = 8 a month, no fee.
    assert totals[2]["annual_fee_sar"] == "0"
    assert totals[2]["yearly_net_sar"] == "96.00"


# ------------------------------------------------------------- client IP


def test_rate_limit_ignores_a_spoofed_x_forwarded_for(client):
    from backend.main import correction_limiter

    statuses = []
    for number in range(correction_limiter.max_events + 1):
        statuses.append(
            client.post(
                "/api/merchants/1/corrections",
                headers={"X-Forwarded-For": f"10.0.0.{number}"},
                json={"category_code": "fuel", "device_id": f"spoof-device-{number:04d}-x"},
            ).status_code
        )

    # A fresh fake IP on every request must not reset the limit.
    assert statuses[-1] == 429


def test_client_ip_header_is_used_only_when_configured(monkeypatch):
    from starlette.requests import Request

    import backend.main as main

    scope = {
        "type": "http",
        "headers": [(b"true-client-ip", b"203.0.113.7"), (b"x-forwarded-for", b"1.2.3.4")],
        "client": ("10.1.1.1", 5000),
    }
    monkeypatch.setattr(main, "CLIENT_IP_HEADER", "")
    assert main.client_ip(Request(scope)) == "10.1.1.1"
    monkeypatch.setattr(main, "CLIENT_IP_HEADER", "true-client-ip")
    assert main.client_ip(Request(scope)) == "203.0.113.7"


# ------------------------------------------------------------ real card files


def test_every_card_file_in_data_cards_is_valid():
    """The card files shipped with the app pass the validator.

    The date check is pinned to the day they were verified, so this test
    keeps passing after the 60-day freshness window closes; the deploy-time
    validation (seed.py) is what enforces freshness.
    """
    from datetime import date

    from backend.validate_cards import find_card_files, load_reference_data, validate_file

    known_categories, known_mccs = load_reference_data()
    paths = find_card_files([])
    assert paths, "data/cards has no card files"
    for path in paths:
        _, errors = validate_file(path, date(2026, 12, 16), known_categories, known_mccs)
        assert errors == [], f"{path}: {errors}"


def test_international_purchase_uses_the_international_rate_and_fee(client):
    body = client.post(
        "/api/recommendations",
        # Merchant 2 is a fuel station: the dining card excludes its MCC.
        json={"merchant_id": 2, "amount_sar": "100", "card_ids": [1, 2], "is_international": True},
    ).json()

    assert body["is_international"] is True
    assert body["is_estimated"] is False
    # No test card has an international rule or fee, so the flat card pays its
    # 2% base; the dining card still excludes the station's MCC abroad.
    returned = {r["card_id"]: r["amount_returned_sar"] for r in body["results"]}
    assert returned == {1: "0.00", 2: "2.00"}


def test_card_data_expiry_warning(tmp_path):
    from datetime import date

    from backend.validate_cards import expiry_warnings

    card = tmp_path / "card.json"
    card.write_text('{"card": {"verified_at": "2026-11-29"}}', encoding="utf-8")
    assert expiry_warnings([card], date(2026, 12, 20)) == []
    [message] = expiry_warnings([card], date(2027, 1, 20))
    assert "expires in 8 days" in message
    [message] = expiry_warnings([card], date(2027, 2, 1))
    assert "EXPIRED" in message


def _points_card_file(point_value, rule):
    src = {"source_url": "https://example.com/terms", "verified_at": "2026-12-15"}
    return {
        "bank": {"code": "X", "name_ar": "س", "name_en": "X", "website_url": "https://x.sa"},
        "card": {"name_ar": "ب", "name_en": "B", "card_type": "credit",
                 "total_monthly_cap_sar": None, "reward_type": "points",
                 "point_value_sar": point_value, **src},
        "cashback_rules": [{"category": None, "monthly_cap_sar": None, **rule, **src}],
        "fees": [], "spending_limits": [], "exclusions": [], "pros": [], "cons": [],
    }


def test_points_card_without_a_value_needs_points_per_riyal():
    from datetime import date

    from backend.validate_cards import load_reference_data, validate_card

    categories, mccs = load_reference_data()
    today = date(2026, 12, 15)
    ok = _points_card_file(None, {"rate_percent": 0, "points_per_sar": 1.5})
    assert validate_card(ok, today, categories, mccs) == []
    missing = _points_card_file(None, {"rate_percent": 0})
    assert any("points_per_sar" in e for e in validate_card(missing, today, categories, mccs))
    guessed = _points_card_file(None, {"rate_percent": 1, "points_per_sar": 1})
    assert any("rate_percent" in e for e in validate_card(guessed, today, categories, mccs))


def test_card_without_rewards_must_have_no_rules():
    from datetime import date

    from backend.validate_cards import load_reference_data, validate_card

    categories, mccs = load_reference_data()
    data = _points_card_file(None, {"rate_percent": 0, "points_per_sar": 1})
    data["card"]["reward_type"] = "none"
    errors = validate_card(data, date(2026, 12, 15), categories, mccs)
    assert any("none" in e for e in errors)


def test_card_image_reaches_the_api_and_the_file_exists(client):
    """Every picture a card names is served, so no page shows a broken image."""
    cards = [card for bank in client.get("/api/banks").json() for card in bank["cards"]]
    assert cards and all("image" in card for card in cards)
    for card in cards:
        if card["image"]:
            assert client.get("/img/cards/" + card["image"]).status_code == 200


def test_pages_are_revalidated_and_pictures_are_cached(client):
    for path in ("/", "/cards.html", "/css/style.css", "/js/common.js"):
        assert client.get(path).headers["cache-control"] == "no-cache", path
    assert "max-age" in client.get("/img/cards/sab_noon.webp").headers["cache-control"]
    assert "max-age" in client.get("/fonts/alexandria-arabic.woff2").headers["cache-control"]


def test_no_page_asks_another_server_for_fonts(client):
    """A font from Google would send every visitor's address to Google."""
    pages = sorted((PROJECT_ROOT / "frontend").glob("*.html"))
    assert pages
    for page in pages:
        assert "fonts.g" not in page.read_text(encoding="utf-8"), page.name


def test_amounts_use_the_riyal_sign(client):
    """Phones do not have the sign (U+20C1) yet, so the site brings its own font."""
    assert client.get("/fonts/riyal.woff2").status_code == 200
    assert "U+20C1" in client.get("/css/style.css").text
    assert "\\u20c1" in client.get("/js/common.js").text
    for path in sorted((PROJECT_ROOT / "frontend").rglob("*")):
        if path.suffix in (".html", ".js"):
            assert "ر.س" not in path.read_text(encoding="utf-8"), path.name
