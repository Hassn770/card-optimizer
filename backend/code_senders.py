"""Delivering a sign-in code: by email through Brevo, by SMS through Tawked.

Each one is optional and is switched on by its key in the environment:

    BREVO_API_KEY + MAIL_FROM   email. MAIL_FROM is a sender address verified
                                in the Brevo account.
    TAWKED_API_KEY              SMS.

The two work differently. An email carries a code we made, and we check it. An
SMS code is made, sent and checked by Tawked, so we only keep the id of its
check. That is what lets the message go out under Tawked's own registered
sender name; a sender name of our own needs a registration in Saudi Arabia.

Brevo is called over HTTPS, not SMTP: Render's free plan closes the SMTP ports.

Documentation:
    https://developers.brevo.com/reference/send-transac-email
    https://tawked.com/en/verify
"""

import logging
import os
from dataclasses import dataclass
from datetime import datetime, timedelta
from html import escape
from typing import Optional

import httpx2

from backend.database import DATABASE_URL

log = logging.getLogger("uvicorn.error")

SITE_NAME = "BestCard"
BREVO_URL = "https://api.brevo.com/v3/smtp/email"
TAWKED_URL = "https://tawked.com/v1/verify"
TIMEOUT_SECONDS = 10

EMAIL_WORDS = {
    "ar": {
        "subject": "رمز الدخول إلى {site}: {code}",
        "lead": "رمز الدخول إلى {site}",
        "how": "اكتبه في صفحة الدخول خلال {minutes} دقائق.",
        "warning": "إذا لم تطلب الرمز، فتجاهل هذه الرسالة. لا يمكن لأحد الدخول بدونه، فلا تعطه لأي شخص.",
    },
    "en": {
        "subject": "{site} code: {code}",
        "lead": "Your {site} code",
        "how": "Type it on the sign-in page within {minutes} minutes.",
        "warning": "Did not ask for it? Ignore this email. Nobody can sign in "
        "without the code, so do not give it to anyone.",
    },
}


class SendError(Exception):
    """The service did not take the message, or could not be reached."""


@dataclass(frozen=True)
class PhoneCheck:
    """A code Tawked has sent and is waiting to check."""

    provider_id: str
    expires_at: datetime


@dataclass(frozen=True)
class PhoneAnswer:
    verdict: str  # "right", "wrong", or "closed": this check takes no more tries
    tries_left: Optional[int] = None  # after a wrong code, when Tawked says it


def prints_codes() -> bool:
    """On a developer's computer the code can be printed instead of sent.

    Only with the local SQLite file, so that this setting can never leak codes
    into the logs of the live site.
    """
    return os.environ.get("PRINT_LOGIN_CODES") == "1" and DATABASE_URL.startswith("sqlite")


def email_is_on() -> bool:
    return prints_codes() or bool(os.environ.get("BREVO_API_KEY") and os.environ.get("MAIL_FROM"))


def phone_is_on() -> bool:
    return prints_codes() or bool(os.environ.get("TAWKED_API_KEY"))


def _post(url: str, headers: dict, body: dict) -> httpx2.Response:
    try:
        return httpx2.post(url, headers=headers, json=body, timeout=TIMEOUT_SECONDS)
    except httpx2.HTTPError as error:
        # The type only: the message can hold the address it was sent to.
        log.error("sign-in code: %s did not answer (%s)", url, type(error).__name__)
        raise SendError() from error


def _refused(service: str, response: httpx2.Response) -> SendError:
    """Log why, in the service's own error code, and nothing about the person."""
    try:
        answer = response.json()
        reason = answer.get("code") or answer.get("error")
    except (ValueError, AttributeError):
        reason = None
    log.error("sign-in code: %s refused, status %s, %s", service, response.status_code, reason)
    return SendError()


def email_message(code: str, minutes: int, language: str) -> dict[str, str]:
    """The subject and body of the email, as Brevo's fields."""
    words = {
        key: text.format(site=SITE_NAME, code=code, minutes=minutes)
        for key, text in EMAIL_WORDS[language].items()
    }
    direction = "rtl" if language == "ar" else "ltr"
    html = (
        f'<div lang="{language}" dir="{direction}" '
        'style="font:16px/1.7 Tahoma,Arial,sans-serif;color:#1d3345;max-width:440px">'
        f"<p>{escape(words['lead'])}</p>"
        '<p dir="ltr" style="font-size:32px;font-weight:bold;letter-spacing:6px;'
        f'margin:8px 0;text-align:{"right" if language == "ar" else "left"}">{escape(code)}</p>'
        f"<p>{escape(words['how'])}</p>"
        f'<p style="color:#365063">{escape(words["warning"])}</p>'
        "</div>"
    )
    text = f"{words['lead']}: {code}\n\n{words['how']}\n{words['warning']}\n"
    return {"subject": words["subject"], "htmlContent": html, "textContent": text}


def send_email_code(address: str, code: str, minutes: int, language: str) -> None:
    if prints_codes():
        log.warning("sign-in code for %s: %s", address, code)
        return
    response = _post(
        BREVO_URL,
        {"api-key": os.environ["BREVO_API_KEY"], "accept": "application/json"},
        {
            "sender": {"name": SITE_NAME, "email": os.environ["MAIL_FROM"]},
            "to": [{"email": address}],
            **email_message(code, minutes, language),
        },
    )
    if response.status_code != 201:
        raise _refused("Brevo", response)


def _tawked_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {os.environ['TAWKED_API_KEY']}"}


def start_phone_check(number: str, language: str, now: datetime) -> PhoneCheck:
    response = _post(f"{TAWKED_URL}/start", _tawked_headers(), {"to": number, "lang": language})
    if response.status_code != 201:
        raise _refused("Tawked", response)
    answer = response.json()
    try:
        expires_at = datetime.fromisoformat(answer["expires_at"])
    except (KeyError, TypeError, ValueError):
        expires_at = None
    if expires_at is None or expires_at.tzinfo is None:
        expires_at = now + timedelta(minutes=5)
    return PhoneCheck(provider_id=str(answer["id"]), expires_at=expires_at)


def check_phone_code(provider_id: str, code: str) -> PhoneAnswer:
    response = _post(f"{TAWKED_URL}/check", _tawked_headers(), {"id": provider_id, "code": code})
    if response.status_code == 404:
        return PhoneAnswer("closed")
    if response.status_code != 200:
        raise _refused("Tawked", response)
    answer = response.json()
    if answer.get("verified") is True:
        return PhoneAnswer("right")
    if answer.get("status") == "invalid_code":
        return PhoneAnswer("wrong", answer.get("attempts_remaining"))
    return PhoneAnswer("closed")
