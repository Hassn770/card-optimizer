"""Accounts: signing in with a code, and what is kept for a signed-in person.

There is no password and no separate sign-up. A person types an email or a
Saudi mobile number, gets a six-digit code, and types it back. The first time,
that creates the account.

What protects the code (it is only six digits, so guessing must be hopeless):
- It works for 10 minutes, once, and for at most 5 tries. Each try is counted
  in the database before the code is looked at, so sending a thousand tries at
  the same moment does not get past the count.
- It works only together with the "challenge", a long random text given to the
  browser that asked. Somebody else's browser cannot use the code or spend its
  tries.
- One unused code a minute, 5 an hour and 10 a day for one email or number, and a
  daily total for everybody, because each SMS costs money and nobody should
  have their phone flooded. The counts are in the database: the free server
  restarts many times a day, which would reset counters kept in memory.

What the database holds is not enough to sign in: codes, challenges and session
tokens are stored as fingerprints (see fingerprint).

This file has no HTTP in it. The endpoints are in account_api.py.
"""

import hashlib
import hmac
import json
import re
import secrets
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from math import ceil
from typing import Iterable, Optional

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from backend import code_senders
from backend.models import Card, LoginCode, Merchant, Purchase, User, UserCard, UserSession

CODE_MINUTES = 10
MAX_ATTEMPTS = 5
SECONDS_BETWEEN_CODES = 60
CODES_PER_HOUR = 5
CODES_PER_DAY = 10
# For everybody together, in 24 hours. Email: Brevo's free plan sends 300 a
# day. SMS: at 0.09 SAR each, this is the most one bad day can cost (9 SAR).
SITE_CODES_PER_DAY = {"email": 280, "phone": 100}
SESSION_DAYS = 90

MAX_CARDS = 50
MAX_PURCHASES = 5000


class AccountError(Exception):
    """Something the person has to be told. `code` names it for the page, which
    has the words in both languages; `extra` holds the numbers in them."""

    def __init__(self, code: str, status: int, **extra: int):
        super().__init__(code)
        self.code = code
        self.status = status
        self.extra = extra


# ---------------------------------------------------------------------------
# Email or mobile number
# ---------------------------------------------------------------------------

_LATIN_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_EMAIL = re.compile(
    r"[a-z0-9!#$%&'*+/=?^_`{|}~-]+(?:\.[a-z0-9!#$%&'*+/=?^_`{|}~-]+)*"
    r"@(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}"
)
_SAUDI_MOBILE = re.compile(r"(?:(?:\+|00)?966)?0?(5[0-9]{8})")


@dataclass(frozen=True)
class Contact:
    kind: str  # "email" or "phone"
    value: str


def parse_contact(typed: str) -> Contact:
    """Read what a person typed, in any of the ways people write it.

    A mobile number becomes +9665XXXXXXXX whether it came as 05X XXX XXXX,
    +966 5X..., 00966..., or in Arabic digits, so one person is one account.
    """
    # A number copied from a chat brings invisible direction marks along.
    text = "".join(c for c in typed if unicodedata.category(c) != "Cf")
    text = text.translate(_LATIN_DIGITS).strip().lower()
    if "@" in text:
        local = text.partition("@")[0]
        if len(text) <= 254 and len(local) <= 64 and _EMAIL.fullmatch(text):
            return Contact("email", text)
        raise AccountError("bad_email", 422)
    mobile = _SAUDI_MOBILE.fullmatch(re.sub(r"[\s().-]", "", text))
    if mobile:
        return Contact("phone", "+966" + mobile.group(1))
    raise AccountError("bad_contact", 422)


# ---------------------------------------------------------------------------
# Sending a code
# ---------------------------------------------------------------------------


def fingerprint(secret: str) -> str:
    """SHA-256 of a long random secret. Enough on its own, because 24 or more
    random bytes cannot be guessed; the short code needs _code_hash instead."""
    return hashlib.sha256(secret.encode()).hexdigest()


def _code_hash(challenge: str, code: str) -> str:
    """There are only a million codes, so a plain hash of one could be reversed
    by trying them all. The challenge is the key, and the database does not
    have it."""
    return hmac.new(challenge.encode(), code.encode(), hashlib.sha256).hexdigest()


def forget_old(session: Session, now: datetime) -> None:
    """Delete codes older than a day (until then they are needed for counting)
    and sessions that have ended. Runs with every new code and every time the
    server starts."""
    session.execute(delete(LoginCode).where(LoginCode.created_at < now - timedelta(days=1)))
    session.execute(delete(UserSession).where(UserSession.expires_at < now))
    session.commit()


def _check_limits(session: Session, contact: Contact, now: datetime) -> None:
    day = now - timedelta(days=1)
    sent = session.execute(
        select(LoginCode.created_at, LoginCode.used_at)
        .where(LoginCode.contact == contact.value, LoginCode.created_at > day)
        .order_by(LoginCode.created_at.desc())
    ).all()
    # A code that was used shows that the messages reach the person who asks
    # for them: they are signing in on the next device.
    if sent and sent[0].used_at is None:
        wait = SECONDS_BETWEEN_CODES - (now - sent[0].created_at).total_seconds()
        if wait > 0:
            raise AccountError("wait", 429, seconds=ceil(wait))
    last_hour = [code for code in sent if code.created_at > now - timedelta(hours=1)]
    if len(last_hour) >= CODES_PER_HOUR or len(sent) >= CODES_PER_DAY:
        raise AccountError("too_many_codes", 429)
    everybody = session.scalar(
        select(func.count(LoginCode.id)).where(
            LoginCode.kind == contact.kind, LoginCode.created_at > day
        )
    )
    if everybody >= SITE_CODES_PER_DAY[contact.kind]:
        raise AccountError("site_limit", 503)


@dataclass(frozen=True)
class Challenge:
    """What the browser keeps until the person types the code."""

    challenge: str
    contact: Contact
    expires_at: datetime


def request_code(session: Session, contact: Contact, language: str, now: datetime) -> Challenge:
    channel_on = code_senders.email_is_on if contact.kind == "email" else code_senders.phone_is_on
    if not channel_on():
        raise AccountError(f"{contact.kind}_off", 503)
    forget_old(session, now)
    _check_limits(session, contact, now)

    challenge = secrets.token_urlsafe(24)
    row = LoginCode(
        challenge_hash=fingerprint(challenge),
        kind=contact.kind,
        contact=contact.value,
        slot=f"{contact.value}|{int(now.timestamp()) // SECONDS_BETWEEN_CODES}",
        created_at=now,
        expires_at=now + timedelta(minutes=CODE_MINUTES),
    )
    session.add(row)
    try:
        # Saved before anything is sent: of many requests at the same instant,
        # the unique slot lets one through.
        session.commit()
    except IntegrityError:
        session.rollback()
        raise AccountError("wait", 429, seconds=SECONDS_BETWEEN_CODES)

    try:
        if contact.kind == "phone" and not code_senders.prints_codes():
            check = code_senders.start_phone_check(contact.value, language, now)
            row.provider_id, row.expires_at = check.provider_id, check.expires_at
        else:
            code = f"{secrets.randbelow(1_000_000):06d}"
            row.code_hash = _code_hash(challenge, code)
            code_senders.send_email_code(contact.value, code, CODE_MINUTES, language)
    except code_senders.SendError:
        # Nothing reached the person, so they may try again at once.
        session.delete(row)
        session.commit()
        raise AccountError("not_sent", 502)
    session.commit()
    return Challenge(challenge, contact, row.expires_at)


# ---------------------------------------------------------------------------
# Signing in and out
# ---------------------------------------------------------------------------


def _read_code(typed: str) -> str:
    """The digits of the code, however they were typed or pasted."""
    return "".join(re.findall("[0-9]", typed.translate(_LATIN_DIGITS)))


def _use_attempt(session: Session, challenge: str, now: datetime) -> LoginCode:
    """Spend one try, in one statement and before looking at the code."""
    code_is_open = (
        LoginCode.challenge_hash == fingerprint(challenge),
        LoginCode.used_at.is_(None),
        LoginCode.expires_at > now,
        LoginCode.attempts < MAX_ATTEMPTS,
    )
    spent = session.execute(
        update(LoginCode).where(*code_is_open).values(attempts=LoginCode.attempts + 1)
    )
    session.commit()
    if spent.rowcount != 1:
        raise AccountError("code_closed", 401)
    return session.scalars(
        select(LoginCode).where(LoginCode.challenge_hash == fingerprint(challenge))
    ).one()


def _check_code(row: LoginCode, challenge: str, code: str) -> None:
    """Return quietly if the code is right; otherwise raise what to tell the person."""
    tries_left = MAX_ATTEMPTS - row.attempts
    if row.provider_id is not None:
        try:
            answer = code_senders.check_phone_code(row.provider_id, code)
        except code_senders.SendError:
            raise AccountError("not_checked", 502)
        if answer.verdict == "right":
            return
        if answer.verdict == "closed":
            tries_left = 0
        elif answer.tries_left is not None:
            tries_left = min(tries_left, answer.tries_left)
    elif hmac.compare_digest(_code_hash(challenge, code), row.code_hash or ""):
        return
    if tries_left <= 0:
        raise AccountError("code_closed", 401)
    raise AccountError("wrong_code", 401, tries_left=tries_left)


def _find_or_create_user(session: Session, contact: Contact, now: datetime) -> User:
    column = User.email if contact.kind == "email" else User.phone
    find = select(User).where(column == contact.value)
    user = session.scalar(find)
    if user is None:
        try:
            with session.begin_nested():
                user = User(**{contact.kind: contact.value}, created_at=now)
                session.add(user)
        except IntegrityError:  # the same person signed in on two devices at once
            user = session.scalars(find).one()
    return user


def sign_in(session: Session, challenge: str, typed: str, now: datetime) -> tuple[User, str]:
    """Check the code. Returns the user and the token for this browser's cookie."""
    row = _use_attempt(session, challenge, now)
    _check_code(row, challenge, _read_code(typed))

    used = session.execute(
        update(LoginCode)
        .where(LoginCode.id == row.id, LoginCode.used_at.is_(None))
        .values(used_at=now, slot=f"{row.contact}|used|{row.id}")  # the minute is free again
    )
    if used.rowcount != 1:  # the same code was sent twice at the same moment
        session.rollback()
        raise AccountError("code_closed", 401)
    user = _find_or_create_user(session, Contact(row.kind, row.contact), now)
    token = secrets.token_urlsafe(32)
    session.add(
        UserSession(
            user_id=user.id,
            token_hash=fingerprint(token),
            created_at=now,
            expires_at=now + timedelta(days=SESSION_DAYS),
        )
    )
    session.commit()
    return user, token


def user_of(session: Session, token: str, now: datetime) -> Optional[User]:
    """Whose browser this is, or None when it is not signed in (any more)."""
    if not token:
        return None
    return session.scalar(
        select(User)
        .join(UserSession, UserSession.user_id == User.id)
        .where(UserSession.token_hash == fingerprint(token), UserSession.expires_at > now)
    )


def sign_out(session: Session, token: str) -> None:
    session.execute(delete(UserSession).where(UserSession.token_hash == fingerprint(token)))
    session.commit()


def sign_out_everywhere(session: Session, user: User) -> None:
    session.execute(delete(UserSession).where(UserSession.user_id == user.id))
    session.commit()


def delete_user(session: Session, user: User) -> None:
    """The account and everything in it. Its sessions, cards and purchases go
    with the row (ON DELETE CASCADE).

    The record of codes sent to it stays for the rest of the day. Deleting it
    too would reset the limits: sign in, delete, and ask for the next SMS."""
    session.execute(delete(User).where(User.id == user.id))
    session.commit()


# ---------------------------------------------------------------------------
# What an account holds: cards, the usual month, and purchases
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class NewPurchase:
    id: str
    bought_on: date
    card_id: Optional[int]
    merchant_id: Optional[int]
    category_code: str
    is_international: bool
    amount_sar: Decimal
    returned_sar: Decimal


def cards_of(session: Session, user: User) -> list[int]:
    return list(
        session.scalars(
            select(UserCard.card_id)
            .where(UserCard.user_id == user.id)
            .order_by(UserCard.sort_order, UserCard.card_id)
        )
    )


def purchases_of(session: Session, user: User) -> list[Purchase]:
    """Newest first."""
    return list(
        session.scalars(
            select(Purchase)
            .where(Purchase.user_id == user.id)
            .options(selectinload(Purchase.merchant))
            .order_by(Purchase.bought_on.desc(), Purchase.created_at.desc(), Purchase.id)
        )
    )


def _hold(session: Session, user: User) -> None:
    """Keep the account to ourselves until the commit, so that changes sent at
    the same moment (quick taps, two devices) are made one after the other."""
    found = session.scalar(select(User.id).where(User.id == user.id).with_for_update())
    if found is None:  # deleted a moment ago from another device
        raise AccountError("signed_out", 401)


def _existing(session: Session, column, ids: Iterable[Optional[int]]) -> set[int]:
    wanted = {number for number in ids if number is not None}
    return set(session.scalars(select(column).where(column.in_(wanted)))) if wanted else set()


def save_cards(session: Session, user: User, card_ids: list[int]) -> None:
    """Replace the user's cards. A card that has left the site is dropped
    quietly: the page may still remember it from last month."""
    _hold(session, user)
    known = _existing(session, Card.id, card_ids)
    wanted = [number for number in dict.fromkeys(card_ids) if number in known][:MAX_CARDS]
    session.execute(delete(UserCard).where(UserCard.user_id == user.id))
    session.add_all(
        UserCard(user_id=user.id, card_id=number, sort_order=order)
        for order, number in enumerate(wanted)
    )
    session.commit()


def save_mix(session: Session, user: User, mix: dict[str, Decimal]) -> None:
    _hold(session, user)
    amounts = {code: str(amount) for code, amount in mix.items() if amount > 0}
    user.mix_json = json.dumps(amounts) if amounts else None
    session.commit()


def mix_of(user: User) -> dict[str, Decimal]:
    return {code: Decimal(text) for code, text in json.loads(user.mix_json or "{}").items()}


def add_purchases(session: Session, user: User, purchases: list[NewPurchase]) -> None:
    """Record purchases. One that is already there (same id) stays as it is."""
    _hold(session, user)
    saved = set(session.scalars(select(Purchase.id).where(Purchase.user_id == user.id)))
    new = {p.id: p for p in purchases if p.id not in saved}
    if len(saved) + len(new) > MAX_PURCHASES:
        raise AccountError("history_full", 409)
    cards = _existing(session, Card.id, (p.card_id for p in new.values()))
    merchants = _existing(session, Merchant.id, (p.merchant_id for p in new.values()))
    session.add_all(
        Purchase(
            user_id=user.id,
            id=p.id,
            bought_on=p.bought_on,
            card_id=p.card_id if p.card_id in cards else None,
            merchant_id=p.merchant_id if p.merchant_id in merchants else None,
            category_code=p.category_code,
            is_international=p.is_international,
            amount_sar=p.amount_sar,
            returned_sar=p.returned_sar,
        )
        for p in new.values()
    )
    session.commit()


def delete_purchase(session: Session, user: User, purchase_id: str) -> None:
    session.execute(
        delete(Purchase).where(Purchase.user_id == user.id, Purchase.id == purchase_id)
    )
    session.commit()


def bring_from_device(
    session: Session,
    user: User,
    card_ids: list[int],
    mix: dict[str, Decimal],
    purchases: list[NewPurchase],
) -> None:
    """On signing in, what was saved in the browser joins the account. Nothing
    in the account is lost: cards are added after the ones already there, and
    the account's own month wins over the browser's."""
    _hold(session, user)
    save_cards(session, user, cards_of(session, user) + card_ids)
    if user.mix_json is None:
        save_mix(session, user, mix)
    add_purchases(session, user, purchases)
