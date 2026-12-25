"""Tests for the API endpoints.

The "client" fixture (see conftest.py) gives each test a brand-new in-memory
database filled with a little fake data, and a fixed "today", so the real
database file is never touched and results never depend on the day the tests
run.
"""

import pytest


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
    assert "1,000" in conditions[0] and "600" in conditions[0]


def test_minimum_monthly_spend_reached_says_so(client):
    body = client.post(
        "/api/recommendations",
        json={"merchant_id": 1, "amount_sar": "100", "card_ids": [1],
              "spent_this_month": {"1": {"other": "900"}}},
    ).json()

    assert "يكفي" in body["results"][0]["conditions"][0]


def test_card_without_conditions_has_an_empty_list(client):
    body = client.post(
        "/api/recommendations",
        json={"merchant_id": 1, "amount_sar": "100", "card_ids": [2]},
    ).json()

    assert body["results"][0]["conditions"] == []


# --------------------------------------------------------------- the catalog


def test_catalog_has_what_the_browser_needs_to_compare(client):
    body = client.get("/api/catalog").json()

    dining, flat = body["cards"]
    assert dining == {
        "id": 1, "bank": "DEMO", "name": ["بطاقة المطاعم", "Dining"], "type": "credit",
        "reward": "cashback", "fee": 300.0, "min_month": 1000.0,
        "rules": [{"category": "dining", "rate": 5.0, "cap": 100.0}, {"rate": 1.0}],
    }
    assert flat["fee"] == 0.0  # free, and not "unknown"
    assert body["categories"][0] == {"code": "dining", "name": ["المطاعم", "Dining"]}
    assert body["checked_on"] == "2026-11-15"


def test_an_unchanged_catalog_is_not_sent_again(client):
    first = client.get("/api/catalog")
    again = client.get("/api/catalog", headers={"If-None-Match": first.headers["etag"]})
    assert (again.status_code, again.content) == (304, b"")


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

    import backend.deps as deps

    scope = {
        "type": "http",
        "headers": [(b"cf-connecting-ip", b"203.0.113.7"), (b"x-forwarded-for", b"1.2.3.4")],
        "client": ("10.1.1.1", 5000),
    }
    monkeypatch.setattr(deps, "CLIENT_IP_HEADER", "")
    assert deps.client_ip(Request(scope)) == "10.1.1.1"
    monkeypatch.setattr(deps, "CLIENT_IP_HEADER", "cf-connecting-ip")
    assert deps.client_ip(Request(scope)) == "203.0.113.7"


# ---------------------------------------------------- a request too large


@pytest.mark.parametrize("states_its_size", [True, False])
def test_a_huge_request_is_turned_away(client, states_its_size):
    from backend.body_limit import MAX_BYTES

    huge = b'{"page": "' + b"x" * MAX_BYTES + b'"}'
    response = client.post(
        "/api/usage",
        content=huge if states_its_size else iter([huge[:MAX_BYTES], huge[MAX_BYTES:]]),
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 413


@pytest.mark.parametrize("number", [2**31, 2**63, 0, -1])
def test_a_number_no_row_can_have_is_turned_away(client, number):
    """PostgreSQL answers one above 32 bits with an error of its own, which the
    tests on SQLite would not see."""
    ask = {"merchant_id": 1, "amount_sar": "100", "card_ids": [1]}
    for wrong in ({"merchant_id": number}, {"card_ids": [number]}, {"spent_this_month": {str(number): {}}}):
        assert client.post("/api/recommendations", json={**ask, **wrong}).status_code == 422
    vote = {"category_code": "dining", "device_id": "a-browser-of-its-own"}
    assert client.post(f"/api/merchants/{number}/corrections", json=vote).status_code == 422


# ------------------------------------------------------------ real card files


def test_every_card_file_in_data_cards_is_valid():
    """The card files shipped with the app pass the validator.

    The date check is pinned to the day they were verified, so this test
    keeps passing after the 60-day freshness window closes; the deploy-time
    validation (seed.py) is what enforces freshness.
    """
    from datetime import date

    from backend.validate_cards import find_card_files, load_reference_data, validate_file

    reference = load_reference_data()
    paths = find_card_files([])
    assert paths, "data/cards has no card files"
    for path in paths:
        _, errors = validate_file(path, date(2026, 12, 25), *reference)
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
