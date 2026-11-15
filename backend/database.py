"""Database connection setup.

One place that knows where the database lives. Every other file imports
`engine` and `SessionLocal` from here, so switching from SQLite to PostgreSQL
later means changing DATABASE_URL only.
"""

import os
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

# Project root = the folder that contains backend/
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "card_optimizer.db"

# An environment variable wins, so deployment can point at PostgreSQL
# without touching the code.
DATABASE_URL = os.environ.get("DATABASE_URL", f"sqlite:///{DEFAULT_DB_PATH}")

# SQLite normally refuses to be used from a thread other than the one that
# opened it. FastAPI handles requests in several threads, so that check is
# turned off; each request still gets its own session, which keeps it safe.
_connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=_connect_args)

# A session is one conversation with the database: open it, do the work,
# commit, close.
SessionLocal = sessionmaker(bind=engine)


@event.listens_for(Engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection, connection_record):
    """SQLite ignores foreign keys unless asked on every connection.

    Without this, a card could point at a bank id that does not exist.
    PostgreSQL enforces foreign keys by default, so this only runs for SQLite.
    """
    if type(dbapi_connection).__module__.startswith("sqlite3"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()
