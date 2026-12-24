"""What an endpoint needs handed to it: a database session, the date and time,
and the visitor's address.

They live here, not in main.py, so that every file with endpoints can use them.
Tests replace the ones marked "Depends" (a test database, a fixed date)
without touching the code.
"""

import os
from datetime import date, datetime, timezone
from typing import Iterator

from fastapi import Request
from sqlalchemy.orm import Session

from backend.database import SessionLocal


def get_session() -> Iterator[Session]:
    """One database session per request, always closed afterwards."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def get_today() -> date:
    return date.today()


def get_now() -> datetime:
    return datetime.now(timezone.utc)


# The header that holds the visitor's real IP, set by a proxy we trust. Empty
# means "use the address of the direct connection". X-Forwarded-For is never
# read: Render's proxy appends to it instead of replacing it, so its first
# entry is whatever the visitor typed. On Render set CLIENT_IP_HEADER to
# CF-Connecting-IP: Cloudflare, which sits in front of Render, writes it itself
# and turns away a request that brings one (tried on the live site, December
# 2026). A request that brings its own True-Client-IP is let through.
CLIENT_IP_HEADER = os.environ.get("CLIENT_IP_HEADER", "").strip().lower()


def client_ip(request: Request) -> str:
    if CLIENT_IP_HEADER:
        value = request.headers.get(CLIENT_IP_HEADER, "").strip()
        if value:
            return value
    return request.client.host if request.client else "unknown"
