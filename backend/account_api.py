"""The endpoints for signing in and for what an account holds.

The rules are in accounts.py; this file turns requests into calls and answers.

How a browser stays signed in: a cookie the page's own scripts cannot read
(HttpOnly), sent only over HTTPS (Secure). Its name starts with "__Host-",
which makes the browser refuse one set for a different path or domain.

Another site must not be able to use that cookie by making a visitor's browser
send us a request. Two things stop it: SameSite=Lax, so the cookie does not go
along with such a request, and require_same_origin below, which turns the
request away in case it does.
"""

from datetime import date, datetime, timedelta
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, Cookie, Depends, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend import accounts, code_senders
from backend.accounts import AccountError, NewPurchase
from backend.deps import client_ip, get_now, get_session, get_today
from backend.models import Category, User
from backend.rate_limit import RateLimiter
from backend.schemas import (
    AccountErrorOut,
    AccountOut,
    CardsIn,
    CodeRequest,
    CodeSentOut,
    DeviceIn,
    MixIn,
    PurchaseIn,
    PurchaseOut,
    SignInOptionsOut,
    SignInRequest,
)

COOKIE = "__Host-session"

# Next to it, a cookie that says only that there is one, for the pages' scripts
# to read. Safari empties a site's storage after seven days without a visit but
# keeps the cookies a server set, so a page that forgot everything still knows
# to ask for the account.
MARK = "__Host-signed-in"

# One address may ask for 10 codes an hour. Phones on the same network share an
# address, so this cannot be much lower; the daily total in accounts.py is what
# bounds the cost.
code_limiter = RateLimiter(max_events=10, window_seconds=3600)

# For whoever calls the API directly. The pages have their own words, in both
# languages, for each code.
MESSAGES_AR = {
    "bad_email": "البريد الإلكتروني غير صحيح.",
    "bad_contact": "اكتب بريداً إلكترونياً، أو رقم جوال سعودي مثل 05XXXXXXXX.",
    "email_off": "الدخول بالبريد الإلكتروني متوقف الآن.",
    "phone_off": "الدخول برقم الجوال متوقف الآن.",
    "wait": "أرسلنا رمزاً قبل قليل. اطلب رمزاً جديداً بعد {seconds} ثانية.",
    "too_many_codes": "طلبت رموزاً كثيرة. حاول بعد ساعة.",
    "site_limit": "وصلنا إلى الحد اليومي للرسائل. حاول غداً.",
    "not_sent": "لم نتمكن من إرسال الرمز. تأكد من البريد أو الرقم وحاول مرة أخرى.",
    "not_checked": "لم نتمكن من التحقق من الرمز. حاول مرة أخرى.",
    "wrong_code": "الرمز غير صحيح. عدد المحاولات الباقية: {tries_left}.",
    "code_closed": "انتهت صلاحية الرمز. اطلب رمزاً جديداً.",
    "signed_out": "سجّل الدخول أولاً.",
    "other_site": "الطلب لم يأتِ من صفحات الموقع.",
    "unknown_category": "فئة غير معروفة.",
    "future_date": "تاريخ الشراء في المستقبل.",
    "history_full": "سجلك ممتلئ. احذف منه قبل أن تضيف.",
}


async def account_error(request: Request, error: AccountError) -> JSONResponse:
    """{"code": "wrong_code", "tries_left": 3, "detail": "..."}"""
    detail = MESSAGES_AR[error.code].format(**error.extra)
    return JSONResponse(
        status_code=error.status,
        content={"code": error.code, "detail": detail, **error.extra},
        headers={"Cache-Control": "no-store"},
    )


def keep_private(response: Response) -> None:
    """No browser or proxy may keep a copy of an answer about a person."""
    response.headers["Cache-Control"] = "no-store"


def require_same_origin(request: Request) -> None:
    """A change must come from our own pages. The browser itself says where a
    request comes from, and a page cannot write either of these headers."""
    if request.method == "GET":
        return
    site = request.headers.get("sec-fetch-site")
    if site is not None:
        is_ours = site == "same-origin"
    else:  # Safari before 16.4 sends only Origin
        origin = request.headers.get("origin", "")
        is_ours = bool(origin) and urlsplit(origin).netloc == request.headers.get("host")
    if not is_ours:
        raise AccountError("other_site", 403)


def current_user(
    token: str = Cookie(default="", alias=COOKIE),
    session: Session = Depends(get_session),
    now: datetime = Depends(get_now),
) -> User:
    user = accounts.user_of(session, token, now)
    if user is None:
        raise AccountError("signed_out", 401)
    return user


router = APIRouter(
    prefix="/api",
    tags=["account"],
    dependencies=[Depends(keep_private), Depends(require_same_origin)],
    responses={401: {"model": AccountErrorOut}, 403: {"model": AccountErrorOut}},
)


def account_out(session: Session, user: User) -> AccountOut:
    return AccountOut(
        email=user.email,
        phone=user.phone,
        card_ids=accounts.cards_of(session, user),
        monthly_spending=accounts.mix_of(user),
        purchases=[PurchaseOut.model_validate(p) for p in accounts.purchases_of(session, user)],
    )


def category_codes(session: Session) -> set[str]:
    return set(session.scalars(select(Category.code)))


def latest_date(today: date) -> date:
    """It can already be tomorrow where the person is."""
    return today + timedelta(days=1)


def to_new_purchase(purchase_id: UUID, body: PurchaseIn) -> NewPurchase:
    return NewPurchase(id=str(purchase_id), **body.model_dump(exclude={"id"}))


# ---------------------------------------------------------------- signing in


@router.get("/auth/options", response_model=SignInOptionsOut, summary="How can a person sign in?")
def sign_in_options():
    return SignInOptionsOut(email=code_senders.email_is_on(), phone=code_senders.phone_is_on())


@router.post(
    "/auth/code",
    response_model=CodeSentOut,
    summary="Send a sign-in code to an email or a Saudi mobile number",
    responses={
        422: {"model": AccountErrorOut},
        429: {"model": AccountErrorOut},
        502: {"model": AccountErrorOut},
        503: {"model": AccountErrorOut},
    },
)
def send_code(
    body: CodeRequest,
    request: Request,
    session: Session = Depends(get_session),
    now: datetime = Depends(get_now),
):
    """The answer is the same whether or not the address has an account, so
    nobody can use this to find out who has one."""
    contact = accounts.parse_contact(body.contact)
    if not code_limiter.allow(client_ip(request)):
        raise AccountError("too_many_codes", 429)
    sent = accounts.request_code(session, contact, body.language, now)
    return CodeSentOut(
        challenge=sent.challenge,
        kind=contact.kind,
        sent_to=contact.value,
        expires_in_seconds=int((sent.expires_at - now).total_seconds()),
        resend_in_seconds=accounts.SECONDS_BETWEEN_CODES,
    )


@router.post("/auth/session", response_model=AccountOut, summary="Sign in with the code")
def sign_in(
    body: SignInRequest,
    response: Response,
    old_token: str = Cookie(default="", alias=COOKIE),
    session: Session = Depends(get_session),
    now: datetime = Depends(get_now),
):
    user, token = accounts.sign_in(session, body.challenge, body.code, now)
    if old_token:  # this browser was signed in already, perhaps as someone else
        accounts.sign_out(session, old_token)
    keep_cookies(response, token)
    return account_out(session, user)


def keep_cookies(response: Response, token: str) -> None:
    lifetime = accounts.SESSION_DAYS * 24 * 60 * 60
    for name, value, hidden in ((COOKIE, token, True), (MARK, "1", False)):
        response.set_cookie(
            name, value, max_age=lifetime, path="/", secure=True, httponly=hidden, samesite="lax"
        )


def drop_cookies(response: Response) -> None:
    for name, hidden in ((COOKIE, True), (MARK, False)):
        response.delete_cookie(name, path="/", secure=True, httponly=hidden, samesite="lax")


@router.delete("/auth/session", status_code=204, summary="Sign out of this browser")
def sign_out(
    response: Response,
    token: str = Cookie(default="", alias=COOKIE),
    session: Session = Depends(get_session),
):
    accounts.sign_out(session, token)
    drop_cookies(response)


@router.delete("/auth/sessions", status_code=204, summary="Sign out of every browser")
def sign_out_everywhere(
    response: Response,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    accounts.sign_out_everywhere(session, user)
    drop_cookies(response)


# --------------------------------------------------------------- the account


@router.get("/me", response_model=AccountOut, summary="Everything kept about me")
def read_account(user: User = Depends(current_user), session: Session = Depends(get_session)):
    return account_out(session, user)


@router.delete("/me", status_code=204, summary="Delete my account and everything in it")
def delete_account(
    response: Response,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    accounts.delete_user(session, user)
    drop_cookies(response)


@router.post("/me/device", response_model=AccountOut, summary="Bring what this browser had saved")
def bring_from_device(
    body: DeviceIn,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
    today: date = Depends(get_today),
):
    """Called once, right after signing in. Sending it twice adds nothing twice.

    What we cannot use is left out instead of refused: one old entry must not
    keep everything else from joining the account."""
    known = category_codes(session)
    accounts.bring_from_device(
        session,
        user,
        body.card_ids,
        {code: amount for code, amount in body.monthly_spending.items() if code in known},
        [
            to_new_purchase(p.id, p)
            for p in body.purchases
            if p.category_code in known and p.bought_on <= latest_date(today)
        ],
    )
    return account_out(session, user)


@router.put("/me/cards", response_model=CardsIn, summary="Replace my cards")
def save_cards(
    body: CardsIn, user: User = Depends(current_user), session: Session = Depends(get_session)
):
    accounts.save_cards(session, user, body.card_ids)
    return CardsIn(card_ids=accounts.cards_of(session, user))


@router.put("/me/monthly-spending", status_code=204, summary="Save my usual month")
def save_monthly_spending(
    body: MixIn, user: User = Depends(current_user), session: Session = Depends(get_session)
):
    if not set(body.monthly_spending) <= category_codes(session):
        raise AccountError("unknown_category", 422)
    accounts.save_mix(session, user, body.monthly_spending)


@router.put("/me/purchases/{purchase_id}", status_code=204, summary="Record a purchase")
def record_purchase(
    purchase_id: UUID,
    body: PurchaseIn,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
    today: date = Depends(get_today),
):
    """PUT with an id made by the browser: after a lost answer the page can
    simply send it again, and the purchase is still recorded once."""
    if body.category_code not in category_codes(session):
        raise AccountError("unknown_category", 422)
    if body.bought_on > latest_date(today):
        raise AccountError("future_date", 422)
    accounts.add_purchases(session, user, [to_new_purchase(purchase_id, body)])


@router.delete("/me/purchases/{purchase_id}", status_code=204, summary="Remove a purchase")
def remove_purchase(
    purchase_id: UUID,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    accounts.delete_purchase(session, user, str(purchase_id))
