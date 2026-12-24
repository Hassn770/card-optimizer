"""Tests for user corrections: the vote rule, the endpoint, and the rate limit."""

import pytest

from backend.corrections import confirmed_category, hash_device_id
from backend.rate_limit import RateLimiter

DINING, FUEL = 1, 2  # category ids in the test database (see conftest.py)


def device(number: int) -> str:
    return f"test-device-{number:04d}-abcdef"


def vote(client, merchant_id=1, category="fuel", device_number=1):
    return client.post(
        f"/api/merchants/{merchant_id}/corrections",
        json={"category_code": category, "device_id": device(device_number)},
    )


# ------------------------------------------------------------- the vote rule


@pytest.mark.parametrize(
    "votes, expected",
    [
        ({}, None),  # no votes
        ({FUEL: 1}, None),  # one vote proves nothing
        ({FUEL: 2}, None),  # two can be one person with two devices
        ({FUEL: 3}, FUEL),  # three agreeing devices confirm
        ({FUEL: 3, DINING: 1}, FUEL),  # 3 of 4 = 75%, above two thirds
        ({FUEL: 4, DINING: 2}, FUEL),  # 4 of 6 = exactly two thirds
        ({FUEL: 3, DINING: 2}, None),  # 3 of 5 = 60%, too split
        ({FUEL: 3, DINING: 3}, None),  # a tie confirms nothing
        ({FUEL: 10, DINING: 6}, None),  # many votes, still below two thirds
    ],
)
def test_confirmed_category_rule(votes, expected):
    assert confirmed_category(votes) == expected


def test_device_id_is_stored_as_a_hash_not_as_itself():
    hashed = hash_device_id("my-secret-device-id")

    assert hashed != "my-secret-device-id"
    assert len(hashed) == 64
    assert hashed == hash_device_id("my-secret-device-id")  # same id, same hash
    assert hashed != hash_device_id("another-device-id")


# -------------------------------------------------------------- the endpoint


def test_first_correction_is_recorded_but_does_not_confirm(client):
    response = vote(client, device_number=1)

    assert response.status_code == 200
    body = response.json()
    assert body["became_confirmed"] is False
    assert body["votes_for_category"] == 1
    assert body["votes_needed"] == 2
    assert body["merchant"]["classification_source"] == "estimated"
    assert body["merchant"]["category_code"] == "dining"  # unchanged


def test_three_agreeing_votes_do_not_change_the_merchant(client):
    """Device ids come from the browser, so votes alone must never decide.

    One person with curl can invent three devices; before this rule, three
    requests turned a restaurant into a petrol station for every user.
    """
    for number in (1, 2, 3):
        body = vote(client, device_number=number).json()

    assert body["became_confirmed"] is False
    assert body["votes_for_category"] == 3
    assert body["votes_needed"] == 0
    assert body["merchant"]["classification_source"] == "estimated"
    assert body["merchant"]["category_code"] == "dining"


def test_votes_do_not_change_the_recommendation(client):
    for number in (1, 2, 3):
        vote(client, device_number=number)

    body = client.post(
        "/api/recommendations",
        json={"merchant_id": 1, "amount_sar": "100", "card_ids": [1]},
    ).json()

    # Still dining: the dining card keeps paying 5%.
    assert body["is_estimated"] is True
    assert body["results"][0]["amount_returned_sar"] == "5.00"


def test_reviewer_approval_confirms_and_changes_the_category(client):
    from backend.corrections import approve_category
    from backend.main import app, get_session
    from backend.models import Merchant

    sessions = app.dependency_overrides[get_session]()
    session = next(sessions)
    approve_category(session, session.get(Merchant, 1), FUEL)
    sessions.close()

    body = client.post(
        "/api/recommendations",
        json={"merchant_id": 1, "amount_sar": "100", "card_ids": [1]},
    ).json()

    assert body["merchant"]["classification_source"] == "confirmed"
    assert body["merchant"]["category_code"] == "fuel"
    assert body["is_estimated"] is False
    # Fuel is excluded on the dining card only by MCC 5541; the merchant's old
    # MCC 5812 was dropped because it belongs to dining, so the base 1% applies.
    assert body["results"][0]["amount_returned_sar"] == "1.00"


def test_same_device_voting_three_times_counts_once(client):
    for _ in range(3):
        body = vote(client, device_number=1).json()

    assert body["votes_for_category"] == 1
    assert body["merchant"]["classification_source"] == "estimated"


def test_device_can_change_its_vote(client):
    vote(client, category="fuel", device_number=1)
    body = vote(client, category="other", device_number=1).json()

    assert body["votes_for_category"] == 1  # one vote for "other", none left for fuel
    # Two more fuel votes are now not enough: only 2 devices say fuel.
    vote(client, category="fuel", device_number=2)
    body = vote(client, category="fuel", device_number=3).json()
    assert body["merchant"]["classification_source"] == "estimated"


def test_split_votes_do_not_confirm(client):
    vote(client, category="dining", device_number=1)
    vote(client, category="dining", device_number=2)
    for number in (3, 4, 5):
        body = vote(client, category="fuel", device_number=number).json()

    assert body["merchant"]["classification_source"] == "estimated"
    assert body["became_confirmed"] is False


def test_correction_for_missing_merchant_is_404(client):
    assert vote(client, merchant_id=999).status_code == 404


def test_correction_with_unknown_category_is_422(client):
    response = vote(client, category="pizza")

    assert response.status_code == 422
    assert "فئة غير معروفة" in response.json()["detail"]


def test_correction_with_too_short_device_id_is_422(client):
    response = client.post(
        "/api/merchants/1/corrections",
        json={"category_code": "fuel", "device_id": "short"},
    )

    assert response.status_code == 422
    assert "معرّف الجهاز" in response.json()["detail"]


def test_eleventh_correction_in_an_hour_is_rate_limited(client):
    for number in range(10):
        assert vote(client, device_number=number).status_code == 200

    response = vote(client, device_number=99)

    assert response.status_code == 429
    assert "حاول مرة أخرى" in response.json()["detail"]


def test_categories_endpoint_lists_all_categories(client):
    response = client.get("/api/categories")

    assert response.status_code == 200
    assert [c["code"] for c in response.json()] == ["dining", "fuel", "other"]


# ----------------------------------------------------------- the rate limiter


def test_rate_limiter_blocks_after_the_limit_and_recovers_after_the_window():
    now = [0.0]
    limiter = RateLimiter(max_events=2, window_seconds=60, clock=lambda: now[0])

    assert limiter.allow("1.2.3.4") is True
    assert limiter.allow("1.2.3.4") is True
    assert limiter.allow("1.2.3.4") is False  # third within the window

    now[0] = 59.9
    assert limiter.allow("1.2.3.4") is False  # still inside the window

    now[0] = 60.0
    assert limiter.allow("1.2.3.4") is True  # the first event has expired


def test_rate_limiter_counts_each_key_separately():
    limiter = RateLimiter(max_events=1, window_seconds=60, clock=lambda: 0.0)

    assert limiter.allow("1.1.1.1") is True
    assert limiter.allow("2.2.2.2") is True
    assert limiter.allow("1.1.1.1") is False


def test_rate_limiter_forgets_addresses_that_went_quiet(monkeypatch):
    monkeypatch.setattr("backend.rate_limit.MAX_IDLE_KEYS", 3)
    now = [0.0]
    limiter = RateLimiter(max_events=1, window_seconds=60, clock=lambda: now[0])
    for number in range(4):
        limiter.allow(f"10.0.0.{number}")
    now[0] = 61.0
    limiter.allow("10.0.0.9")
    assert list(limiter._events) == ["10.0.0.9"]
