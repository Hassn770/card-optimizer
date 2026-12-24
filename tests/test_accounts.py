"""Accounts: signing in with a code, and what an account keeps.

No test sends a real message: FakeServices answers in place of Brevo (email)
and Tawked (SMS), so the code that talks to them is tested as well.
"""

import json
import re
import uuid
from datetime import date, datetime, timedelta, timezone

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from backend import account_api, accounts, code_senders
from backend.accounts import AccountError, parse_contact
from backend.deps import get_now, get_session
from backend.main import app
from backend.models import Card, LoginCode, Purchase, User, UserCard, UserSession

TODAY = date(2026, 11, 15)  # the same day as in conftest.py
EMAIL = "sara@example.com"
PHONE = "+966551234567"


class FakeServices:
    def __init__(self):
        self.emails = []  # the JSON of every email sent
        self.texts = []  # (number, code) of every SMS sent
        self.tries = {}
        self.is_down = False
        self.status = None  # set to make the service refuse

    def post(self, url, headers, json, timeout):
        if self.is_down:
            raise httpx2.ConnectError("no route")
        if self.status:
            return httpx2.Response(self.status, json={"code": "unauthorized"})
        if url == code_senders.BREVO_URL:
            assert headers["api-key"] == "brevo-key"
            self.emails.append(json)
            return httpx2.Response(201, json={"messageId": "<1@brevo>"})
        assert headers["Authorization"] == "Bearer tawked-key"
        if url == code_senders.TAWKED_URL + "/start":
            self.texts.append((json["to"], f"{len(self.texts):04d}"))
            return httpx2.Response(
                201,
                json={"id": f"ver_{len(self.texts) - 1}", "status": "pending",
                      "expires_at": "2026-11-15T09:05:00Z"},
            )
        assert url == code_senders.TAWKED_URL + "/check"
        number = int(json["id"].removeprefix("ver_"))
        if json["code"] == self.texts[number][1]:
            return httpx2.Response(200, json={"verified": True, "status": "verified"})
        self.tries[number] = self.tries.get(number, 0) + 1
        if self.tries[number] >= 3:
            return httpx2.Response(200, json={"verified": False, "status": "too_many_attempts"})
        return httpx2.Response(
            200,
            json={"verified": False, "status": "invalid_code",
                  "attempts_remaining": 3 - self.tries[number]},
        )

    def last_email_code(self) -> str:
        return re.search(r"\d{6}", self.emails[-1]["subject"]).group()


class Clock:
    def __init__(self):
        self.now = datetime(2026, 11, 15, 9, 0, tzinfo=timezone.utc)

    def forward(self, **time):
        self.now += timedelta(**time)


@pytest.fixture
def services(monkeypatch):
    fake = FakeServices()
    monkeypatch.setattr(code_senders.httpx2, "post", fake.post)
    monkeypatch.setenv("BREVO_API_KEY", "brevo-key")
    monkeypatch.setenv("MAIL_FROM", "codes@example.com")
    monkeypatch.setenv("TAWKED_API_KEY", "tawked-key")
    monkeypatch.delenv("PRINT_LOGIN_CODES", raising=False)
    return fake


@pytest.fixture
def clock(client):
    clock = Clock()
    app.dependency_overrides[get_now] = lambda: clock.now
    account_api.code_limiter.reset()
    return clock


@pytest.fixture
def database(client):
    """A session on the test database, to look at what was really stored."""
    sessions = app.dependency_overrides[get_session]()
    yield next(sessions)
    sessions.close()


def browser() -> TestClient:
    """A visitor's browser: HTTPS, its own cookies, and an Origin header."""
    return TestClient(app, base_url="https://testserver", headers={"Origin": "https://testserver"})


@pytest.fixture
def web(client, clock, services):
    return browser()


def ask(web, contact=EMAIL, **more):
    return web.post("/api/auth/code", json={"contact": contact, **more})


def enter(web, challenge, code):
    return web.post("/api/auth/session", json={"challenge": challenge, "code": code})


def sign_in(web, services, contact=EMAIL):
    challenge = ask(web, contact).json()["challenge"]
    answer = enter(web, challenge, services.last_email_code())
    assert answer.status_code == 200, answer.text
    return answer.json()


def wrong(code: str) -> str:
    return f"{(int(code) + 1) % 1_000_000:06d}"


# ------------------------------------------------------- email or mobile?


@pytest.mark.parametrize(
    "typed",
    [
        "0551234567", "551234567", "+966551234567", "966551234567", "00966551234567",
        "9660551234567", "055 123 4567", "+966 (55) 123-4567", "٠٥٥١٢٣٤٥٦٧",
        "\u202a+966 55 123 4567\u202c",  # copied from a chat, with hidden marks
    ],
)
def test_every_way_of_writing_a_mobile_is_one_number(typed):
    assert parse_contact(typed) == accounts.Contact("phone", PHONE)


def test_an_email_is_kept_in_small_letters():
    assert parse_contact("  Sara@Example.COM ") == accounts.Contact("email", EMAIL)


@pytest.mark.parametrize(
    "typed, code",
    [
        ("sara@example", "bad_email"),
        ("sa ra@example.com", "bad_email"),
        ("a..b@example.com", "bad_email"),
        ("sara@example.com\nBcc: all@example.com", "bad_email"),
        ("a" * 65 + "@example.com", "bad_email"),
        ("0112345678", "bad_contact"),  # a landline
        ("+971501234567", "bad_contact"),  # another country
        ("05512345678", "bad_contact"),  # one digit too many
        ("سارة", "bad_contact"),
    ],
)
def test_anything_else_is_refused(typed, code):
    with pytest.raises(AccountError) as error:
        parse_contact(typed)
    assert error.value.code == code


# --------------------------------------------------------- signing in


def test_sign_in_by_email(web, services):
    sent = ask(web, "Sara@Example.com")
    assert sent.status_code == 200
    assert sent.json()["sent_to"] == EMAIL
    assert sent.json()["expires_in_seconds"] == 600
    email = services.emails[0]
    assert email["to"] == [{"email": EMAIL}]
    assert email["sender"]["email"] == "codes@example.com"
    code = services.last_email_code()
    assert code in email["textContent"] and code in email["htmlContent"]
    assert code not in sent.text  # the code goes to the person, never to the browser

    answer = enter(web, sent.json()["challenge"], code)

    assert answer.json() == {
        "email": EMAIL, "phone": None, "card_ids": [], "monthly_spending": {}, "purchases": [],
    }
    assert web.get("/api/me").json()["email"] == EMAIL


def test_the_cookie_is_closed_to_scripts_and_to_other_sites(web, services):
    challenge = ask(web).json()["challenge"]
    answer = enter(web, challenge, services.last_email_code())
    session, mark = [cookie.lower() for cookie in answer.headers.get_list("set-cookie")]
    assert session.startswith("__host-session=")
    assert mark.startswith("__host-signed-in=1;")
    for cookie in (session, mark):
        for rule in ("secure", "samesite=lax", "path=/", "max-age=7776000"):
            assert rule in cookie
        assert "domain" not in cookie
    assert "httponly" in session
    assert "httponly" not in mark  # all it says is that there is a session


def test_a_browser_that_emptied_its_storage_is_still_signed_in(run_script):
    """Safari does that after seven days without a visit. A card added before
    the account has arrived joins the cards in it, and does not replace them."""
    was_signed_in, cards, account = run_script("store.js", """
        const wait = (ms) => new Promise((go) => setTimeout(go, ms));
        let account = [78, 22];
        globalThis.fetch = async (path, { method, body }) => {
            const sent = JSON.parse(body ?? "{}").card_ids ?? [];
            if (method === "PUT") account = sent;
            else account = [...new Set([...account, ...sent])];
            const answer = { card_ids: account, monthly_spending: {}, purchases: [] };
            await wait(20);
            return { ok: true, status: 200, json: async () => answer };
        };
        const wasSignedIn = script.my.signedIn;
        const arriving = script.refresh();
        await wait(5);
        script.setCard(5, true);
        await arriving;
        await script.refresh();
        return [wasSignedIn, script.my.cards, account];
    """, cookie="lang=en; __Host-signed-in=1")
    assert was_signed_in
    assert cards == account == [78, 22, 5]


def test_a_browser_signed_out_from_elsewhere_stops_saying_that_it_is_in(run_script):
    assert run_script("store.js", """
        globalThis.fetch = async () => ({ ok: false, status: 401, json: async () => ({ code: "signed_out" }) });
        await script.refresh();
        return [script.my.signedIn, document.cookie];
    """, cookie="__Host-signed-in=1") == [False, "__Host-signed-in=; path=/; secure; max-age=0"]


def test_the_email_speaks_the_language_of_the_page(web, services, clock):
    ask(web, language="ar")
    clock.forward(minutes=2)
    ask(web, language="en")
    assert "رمز" in services.emails[0]["subject"] and 'dir="rtl"' in services.emails[0]["htmlContent"]
    assert "code" in services.emails[1]["subject"] and 'dir="ltr"' in services.emails[1]["htmlContent"]


def test_signing_in_again_opens_the_same_account(web, services, clock):
    sign_in(web, services)
    web.put("/api/me/cards", json={"card_ids": [2]})
    clock.forward(minutes=5)
    assert sign_in(browser(), services)["card_ids"] == [2]


def test_a_code_typed_in_arabic_digits_with_spaces_is_accepted(web, services):
    challenge = ask(web).json()["challenge"]
    code = services.last_email_code().translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩"))
    assert enter(web, challenge, f" {code[:3]} {code[3:]} ").status_code == 200


def test_a_wrong_code_counts_down_then_closes(web, services):
    challenge = ask(web).json()["challenge"]
    code = services.last_email_code()
    left = [enter(web, challenge, wrong(code)).json().get("tries_left") for _ in range(4)]
    assert left == [4, 3, 2, 1]

    last = enter(web, challenge, wrong(code))
    assert (last.status_code, last.json()["code"]) == (401, "code_closed")
    # Even the right code is too late now.
    assert enter(web, challenge, code).json()["code"] == "code_closed"
    assert web.get("/api/me").status_code == 401


def test_a_code_expires_after_ten_minutes(web, services, clock):
    challenge = ask(web).json()["challenge"]
    clock.forward(minutes=10, seconds=1)
    assert enter(web, challenge, services.last_email_code()).json()["code"] == "code_closed"


def test_a_code_works_once(web, services):
    challenge = ask(web).json()["challenge"]
    code = services.last_email_code()
    assert enter(web, challenge, code).status_code == 200
    assert enter(browser(), challenge, code).json()["code"] == "code_closed"


def test_a_code_opens_only_the_browser_that_asked(web, services, clock):
    ask(web)
    first_code = services.last_email_code()
    clock.forward(minutes=2)
    thief = ask(browser()).json()["challenge"]
    # The person's own code, typed against somebody else's challenge.
    if first_code != services.last_email_code():
        assert enter(web, thief, first_code).json()["code"] == "wrong_code"
    assert enter(web, "made-up-challenge-000", first_code).json()["code"] == "code_closed"


def test_the_database_alone_signs_nobody_in(web, services, database):
    challenge = ask(web).json()["challenge"]
    code = services.last_email_code()
    enter(web, challenge, code)
    token = web.cookies["__Host-session"]
    row = database.scalars(select(LoginCode)).one()
    session = database.scalars(select(UserSession)).one()
    stored = " ".join(str(v) for v in list(vars(row).values()) + list(vars(session).values()))
    assert challenge not in stored and token not in stored
    assert row.code_hash != code and len(row.code_hash) == 64


def test_a_session_ends_after_ninety_days(web, services, clock):
    sign_in(web, services)
    clock.forward(days=89)
    assert web.get("/api/me").status_code == 200
    clock.forward(days=2)
    assert web.get("/api/me").json()["code"] == "signed_out"


# ----------------------------------------------------------------- by phone


def test_sign_in_by_phone_lets_tawked_check_the_code(web, services, database):
    sent = ask(web, "055 123 4567").json()
    assert (sent["kind"], sent["sent_to"], sent["expires_in_seconds"]) == ("phone", PHONE, 300)
    assert services.texts == [(PHONE, "0000")]
    assert database.scalars(select(LoginCode.code_hash)).one() is None  # the code is not ours

    refused = enter(web, sent["challenge"], "9999").json()
    assert (refused["code"], refused["tries_left"]) == ("wrong_code", 2)  # Tawked's own count
    assert enter(web, sent["challenge"], "0000").json()["phone"] == PHONE


def test_when_tawked_closes_a_code_so_do_we(web, services):
    challenge = ask(web, PHONE).json()["challenge"]
    answers = [enter(web, challenge, "9999").json()["code"] for _ in range(3)]
    assert answers == ["wrong_code", "wrong_code", "code_closed"]


def test_when_tawked_cannot_be_reached_nobody_gets_in(web, services):
    challenge = ask(web, PHONE).json()["challenge"]
    services.is_down = True
    assert enter(web, challenge, "0000").json()["code"] == "not_checked"
    services.is_down = False
    assert enter(web, challenge, "0000").status_code == 200


# -------------------------------------------------------------------- limits


def test_one_code_a_minute(web, services, clock):
    ask(web)
    clock.forward(seconds=20)
    again = ask(web)
    assert (again.status_code, again.json()["code"], again.json()["seconds"]) == (429, "wait", 40)
    clock.forward(seconds=41)
    assert ask(web).status_code == 200
    assert len(services.emails) == 2


def test_the_second_device_does_not_wait_for_its_code(web, services, clock):
    sign_in(web, services)
    sign_in(browser(), services)  # the same minute
    assert ask(web).status_code == 200
    assert ask(web).json()["code"] == "wait"  # the last one was not used
    assert len(services.emails) == 3


def test_requests_at_the_same_instant_send_one_message(web, services, clock, monkeypatch):
    # The worst moment: the second request has passed every check, because the
    # first one was not saved yet when it looked.
    ask(web)
    monkeypatch.setattr(accounts, "_check_limits", lambda *args: None)
    assert ask(web).json()["code"] == "wait"
    assert len(services.emails) == 1


def test_five_codes_an_hour_and_ten_a_day(web, services, clock):
    account_api.code_limiter.max_events, normal = 1000, account_api.code_limiter.max_events
    try:
        sent = 0
        for _ in range(30):  # half an hour, asking every minute
            clock.forward(minutes=1, seconds=1)
            sent += ask(web).status_code == 200
        assert sent == 5
        for _ in range(20):
            clock.forward(hours=1)
            sent += ask(web).status_code == 200
        assert sent == 10
        assert ask(web, "someone@else.com").status_code == 200  # nobody else is affected
    finally:
        account_api.code_limiter.max_events = normal


def test_one_address_cannot_ask_for_many_people(web, services):
    answers = [ask(web, f"person{n}@example.com").status_code for n in range(11)]
    assert answers == [200] * 10 + [429]


def test_the_whole_site_has_a_daily_limit(web, services, clock, monkeypatch):
    monkeypatch.setitem(accounts.SITE_CODES_PER_DAY, "phone", 2)
    assert [ask(web, f"055123456{n}").status_code for n in range(3)] == [200, 200, 503]
    assert ask(web, EMAIL).status_code == 200  # email has its own
    clock.forward(days=1, seconds=1)
    assert ask(web, "0551234562").status_code == 200


def test_old_codes_and_ended_sessions_are_deleted(web, services, clock, database):
    sign_in(web, services)
    clock.forward(days=91)
    ask(web, "other@example.com")
    assert database.scalars(select(LoginCode.contact)).all() == ["other@example.com"]
    assert database.scalars(select(UserSession)).all() == []


# ---------------------------------------------------- services off or failing


def test_a_channel_without_a_key_is_off(web, monkeypatch):
    assert web.get("/api/auth/options").json() == {"email": True, "phone": True}
    monkeypatch.delenv("TAWKED_API_KEY")
    assert web.get("/api/auth/options").json() == {"email": True, "phone": False}
    refused = ask(web, PHONE)
    assert (refused.status_code, refused.json()["code"]) == (503, "phone_off")


@pytest.mark.parametrize("contact", [EMAIL, PHONE])
def test_a_message_that_was_not_sent_can_be_asked_for_again_at_once(web, services, contact):
    services.is_down = True
    assert ask(web, contact).json()["code"] == "not_sent"
    services.is_down, services.status = False, 401
    assert ask(web, contact).json()["code"] == "not_sent"
    services.status = None
    assert ask(web, contact).status_code == 200


def test_codes_are_printed_only_with_the_local_database(monkeypatch):
    monkeypatch.setenv("PRINT_LOGIN_CODES", "1")
    monkeypatch.setattr(code_senders, "DATABASE_URL", "sqlite:///local.db")
    assert code_senders.prints_codes()
    monkeypatch.setattr(code_senders, "DATABASE_URL", "postgresql+psycopg://live")
    assert not code_senders.prints_codes()


# --------------------------------------------------------------- other sites


@pytest.mark.parametrize(
    "headers",
    [
        {"Origin": ""},
        {"Origin": "null"},
        {"Origin": "https://evil.example"},
        {"Origin": "https://testserver.evil.example"},
        {"Sec-Fetch-Site": "cross-site"},
        {"Sec-Fetch-Site": "same-site"},  # another app under the same onrender.com
    ],
)
def test_another_site_cannot_change_anything(web, services, headers):
    sign_in(web, services)
    for method, path in (("PUT", "/api/me/cards"), ("DELETE", "/api/me"), ("POST", "/api/auth/code")):
        answer = web.request(method, path, json={"card_ids": [1], "contact": EMAIL}, headers=headers)
        assert (answer.status_code, answer.json()["code"]) == (403, "other_site")
    assert web.get("/api/me").json()["card_ids"] == []


def test_answers_about_a_person_are_never_cached(web, services):
    assert web.get("/api/me").headers["cache-control"] == "no-store"  # signed out
    sign_in(web, services)
    assert web.get("/api/me").headers["cache-control"] == "no-store"


# ------------------------------------------------------ what an account keeps


def purchase(**changes):
    return {
        "bought_on": "2026-11-14", "card_id": 1, "merchant_id": 1, "category_code": "dining",
        "is_international": False, "amount_sar": "120.50", "returned_sar": "6.02", **changes,
    }


@pytest.mark.parametrize(
    "method, path",
    [
        ("GET", "/api/me"), ("DELETE", "/api/me"), ("POST", "/api/me/device"),
        ("PUT", "/api/me/cards"), ("PUT", "/api/me/monthly-spending"),
        ("PUT", f"/api/me/purchases/{uuid.UUID(int=1)}"),
        ("DELETE", f"/api/me/purchases/{uuid.UUID(int=1)}"), ("DELETE", "/api/auth/sessions"),
    ],
)
def test_nothing_of_an_account_opens_without_signing_in(web, method, path):
    body = {**purchase(), "card_ids": [1], "monthly_spending": {}}
    answer = web.request(method, path, json=None if method in ("GET", "DELETE") else body)
    assert (answer.status_code, answer.json()["code"]) == (401, "signed_out")


def test_cards_are_kept_in_the_order_given(web, services):
    sign_in(web, services)
    saved = web.put("/api/me/cards", json={"card_ids": [2, 1, 2, 999]})
    assert saved.json() == {"card_ids": [2, 1]}  # once each, and only cards on the site
    assert web.get("/api/me").json()["card_ids"] == [2, 1]


def test_the_usual_month_is_kept(web, services):
    sign_in(web, services)
    spending = {"monthly_spending": {"dining": "800", "fuel": "0"}}
    assert web.put("/api/me/monthly-spending", json=spending).status_code == 204
    assert web.get("/api/me").json()["monthly_spending"] == {"dining": "800"}
    unknown = web.put("/api/me/monthly-spending", json={"monthly_spending": {"rockets": "5"}})
    assert unknown.json()["code"] == "unknown_category"


def test_a_purchase_is_recorded_once_and_can_be_removed(web, services):
    sign_in(web, services)
    path = f"/api/me/purchases/{uuid.uuid4()}"
    assert web.put(path, json=purchase()).status_code == 204
    assert web.put(path, json=purchase()).status_code == 204  # sent again after a lost answer
    [saved] = web.get("/api/me").json()["purchases"]
    assert path.endswith(saved.pop("id"))
    # The history shows the shop's name without looking the shop up again.
    assert saved == {**purchase(), "shop": ["مطعم تجريبي", "Demo Diner"]}
    assert web.delete(path).status_code == 204
    assert web.get("/api/me").json()["purchases"] == []


def test_a_purchase_at_a_shop_we_do_not_list_has_no_shop(web, services):
    sign_in(web, services)
    web.put(f"/api/me/purchases/{uuid.uuid4()}", json=purchase(merchant_id=None))
    [saved] = web.get("/api/me").json()["purchases"]
    assert (saved["shop"], saved["category_code"]) == (None, "dining")


def test_the_history_is_newest_first(web, services):
    sign_in(web, services)
    for day in ("2026-11-02", "2026-11-14", "2026-10-30"):
        web.put(f"/api/me/purchases/{uuid.uuid4()}", json=purchase(bought_on=day))
    days = [p["bought_on"] for p in web.get("/api/me").json()["purchases"]]
    assert days == ["2026-11-14", "2026-11-02", "2026-10-30"]


@pytest.mark.parametrize(
    "change, status",
    [
        ({"category_code": "rockets"}, 422),
        ({"bought_on": "2026-11-17"}, 422),
        ({"bought_on": "2026-11-16"}, 204),  # already tomorrow where the person is
        ({"amount_sar": "0"}, 422),
        ({"amount_sar": "NaN"}, 422),
        ({"amount_sar": "1.234"}, 422),
        ({"returned_sar": "-3.10"}, 204),  # abroad, the fee can take more than the reward
        ({"card_id": 999, "merchant_id": 999}, 204),  # both have left the site
    ],
)
def test_what_a_purchase_may_hold(web, services, change, status):
    sign_in(web, services)
    answer = web.put(f"/api/me/purchases/{uuid.uuid4()}", json=purchase(**change))
    assert answer.status_code == status, answer.text


def test_the_history_has_an_end(web, services, monkeypatch):
    monkeypatch.setattr(accounts, "MAX_PURCHASES", 1)
    sign_in(web, services)
    web.put(f"/api/me/purchases/{uuid.uuid4()}", json=purchase())
    full = web.put(f"/api/me/purchases/{uuid.uuid4()}", json=purchase())
    assert (full.status_code, full.json()["code"]) == (409, "history_full")


def test_one_person_cannot_touch_the_account_of_another(web, services):
    sign_in(web, services)
    path = f"/api/me/purchases/{uuid.uuid4()}"
    web.put(path, json=purchase())
    other = browser()
    assert sign_in(other, services, "other@example.com")["purchases"] == []
    other.delete(path)
    other.put(path, json=purchase(amount_sar="1"))  # the same id in two accounts
    [mine] = web.get("/api/me").json()["purchases"]
    assert mine["amount_sar"] == "120.50"


# ------------------------------------------------- what the browser had saved


def test_what_the_browser_had_joins_the_account(web, services):
    sign_in(web, services)
    web.put("/api/me/cards", json={"card_ids": [2]})
    web.put("/api/me/monthly-spending", json={"monthly_spending": {"dining": "800"}})
    first, second = str(uuid.uuid4()), str(uuid.uuid4())
    web.put(f"/api/me/purchases/{first}", json=purchase())
    device = {
        "card_ids": [1, 2, 999],
        "monthly_spending": {"fuel": "100"},
        "purchases": [
            {"id": first, **purchase(amount_sar="1")},
            {"id": second, **purchase(bought_on="2026-11-01")},
            {"id": str(uuid.uuid4()), **purchase(category_code="rockets")},
            {"id": str(uuid.uuid4()), **purchase(bought_on="2030-01-01")},
        ],
    }

    for _ in range(2):  # the second time changes nothing
        account = web.post("/api/me/device", json=device).json()

        assert account["card_ids"] == [2, 1]
        assert account["monthly_spending"] == {"dining": "800"}  # the account's own wins
        assert [(p["id"], p["amount_sar"]) for p in account["purchases"]] == [
            (first, "120.50"), (second, "120.50"),
        ]


def test_an_empty_account_takes_the_month_of_the_browser(web, services):
    sign_in(web, services)
    device = {"monthly_spending": {"fuel": "100", "rockets": "5"}}
    account = web.post("/api/me/device", json=device).json()
    assert account["monthly_spending"] == {"fuel": "100"}


def test_nothing_in_a_browser_can_keep_the_rest_out_of_the_account(web, services, run_script):
    """What the page sends after signing in, from a storage that was edited or
    damaged: the good entries arrive, and the others do not spoil them."""
    good = purchase(id=str(uuid.uuid4()), amount_sar=120.5, returned_sar=6.02)
    stored = {
        "cardOptimizer.myCards.v1": [2, "1", 1, 1, -4, None, 2**31, *range(100, 180)],
        "bc.month": {"dining": 900.12345, "fuel": -5, "other": "a lot", "travel": 10**9},
        "bc.purchases": [
            good, None, {**good, "id": "1"}, {**good, "amount_sar": 0}, {**good, "amount_sar": 10**7},
            {**good, "bought_on": "yesterday"}, {**good, "category_code": None}, {**good, "card_id": 2**31},
        ],
    }
    sent = run_script("store.js", """
        let sent;
        globalThis.fetch = async (path, { method, body }) => {
            if (path === "/api/me/device") sent = JSON.parse(body);
            return { ok: true, status: 200, json: async () => (
                { card_ids: [], monthly_spending: {}, purchases: [] }) };
        };
        await script.signIn("a-long-challenge", "123456");
        return sent;
    """, stored={key: json.dumps(value) for key, value in stored.items()})

    sign_in(web, services)
    answer = web.post("/api/me/device", json=sent)
    assert answer.status_code == 200, answer.text
    account = answer.json()
    assert account["card_ids"] == [2, 1]
    assert account["monthly_spending"] == {"dining": "900.12"}
    assert [purchase["id"] for purchase in account["purchases"]] == [good["id"]]


# --------------------------------------------------------------- the way out


def test_signing_out_ends_the_session_in_the_database_too(web, services):
    sign_in(web, services)
    token = web.cookies["__Host-session"]
    assert web.delete("/api/auth/session").status_code == 204
    assert not web.cookies
    stolen = browser()
    stolen.cookies.set("__Host-session", token)
    assert stolen.get("/api/me").status_code == 401


def test_signing_out_everywhere(web, services, clock):
    sign_in(web, services)
    clock.forward(minutes=2)
    phone = browser()
    sign_in(phone, services)
    assert web.delete("/api/auth/sessions").status_code == 204
    assert phone.get("/api/me").status_code == 401


def test_signing_in_as_someone_else_ends_the_first_session(web, services, database):
    sign_in(web, services)
    sign_in(web, services, "other@example.com")
    assert web.get("/api/me").json()["email"] == "other@example.com"
    assert len(database.scalars(select(UserSession)).all()) == 1


def test_deleting_the_account_leaves_nothing_of_it(web, services, database, clock):
    sign_in(web, services)
    web.put("/api/me/cards", json={"card_ids": [1, 2]})
    web.put(f"/api/me/purchases/{uuid.uuid4()}", json=purchase())
    assert web.delete("/api/me").status_code == 204
    for table in (User, UserSession, UserCard, Purchase):
        assert database.scalars(select(table)).all() == []
    assert web.get("/api/me").status_code == 401
    # Deleting does not open the way to a flood of messages: the codes count on.
    for _ in range(4):
        sign_in(web, services)
        web.delete("/api/me")
    assert ask(web).json()["code"] == "too_many_codes"


def test_a_card_that_leaves_the_site_leaves_the_history_alone(web, services, database):
    sign_in(web, services)
    web.put("/api/me/cards", json={"card_ids": [1, 2]})
    web.put(f"/api/me/purchases/{uuid.uuid4()}", json=purchase(card_id=1))
    # The way load_cards.py removes a card whose file is gone.
    database.delete(database.get(Card, 1))
    database.commit()
    account = web.get("/api/me").json()
    assert account["card_ids"] == [2]
    assert [(p["card_id"], p["returned_sar"]) for p in account["purchases"]] == [(None, "6.02")]
