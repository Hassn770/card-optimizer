"""Bring an existing database up to the current models. Run by seed.py.

create_all() creates missing tables but never changes a table that exists, so
a database made before a column was added (the live PostgreSQL one, or a
local SQLite file) would break on the first query that reads the new column.

This file makes the changes the card data needed, and nothing else:
1. new optional columns on cashback_rules, cards and card_fees;
2. "prepaid" as an allowed card_type;
3. more digits for the rates and caps on cashback_rules.

Each step checks first, so running it twice changes nothing. There is no
general migration tool here on purpose: for a bigger change, use Alembic.

Run from the project root:
    python -m backend.migrate
"""

import sys

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

from backend.database import engine as default_engine
from backend.models import Base

NEW_RULE_COLUMNS = {
    "per_transaction_cap_sar": "NUMERIC(10, 2)",
    "min_transaction_sar": "NUMERIC(10, 2)",
    "cap_group": "VARCHAR(40)",
    "tiers_json": "TEXT",
    "merchants_json": "TEXT",
    "points_per_sar": "NUMERIC(10, 4)",
    "changes_json": "TEXT",
}

NEW_CARD_COLUMNS = {
    "reward_type": "VARCHAR(10)",
    "total_cap_tiers_json": "TEXT",
    "image": "VARCHAR(80)",
    "point_program_id": "INTEGER REFERENCES point_programs(id)",
    "credit_limit_rule_json": "TEXT",
    "choice_json": "TEXT",
}

NEW_FEE_COLUMNS = {"vat_included": "BOOLEAN"}

SIX_DECIMAL_COLUMNS = {
    "rate_percent": "NUMERIC(9, 6)",
    "monthly_cap_sar": "NUMERIC(14, 6)",
    "per_transaction_cap_sar": "NUMERIC(14, 6)",
}

CARD_TYPE_CHECK = "card_type IN ('credit', 'mada', 'prepaid')"


def add_missing_columns(engine: Engine, table: str, columns: dict) -> list[str]:
    existing = {c["name"] for c in inspect(engine).get_columns(table)}
    added = []
    with engine.begin() as connection:
        for name, sql_type in columns.items():
            if name not in existing:
                connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {sql_type}"))
                added.append(name)
    return added


def add_missing_rule_columns(engine: Engine) -> list[str]:
    return add_missing_columns(engine, "cashback_rules", NEW_RULE_COLUMNS)


def allow_prepaid_cards(engine: Engine) -> bool:
    """Widen the card_type check. Returns True if it changed anything."""
    if engine.dialect.name == "postgresql":
        with engine.begin() as connection:
            current = connection.execute(
                text(
                    "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
                    "WHERE conname = 'ck_cards_card_type'"
                )
            ).scalar()
            if current is not None and "prepaid" in current:
                return False
            connection.execute(
                text("ALTER TABLE cards DROP CONSTRAINT IF EXISTS ck_cards_card_type")
            )
            connection.execute(
                text(f"ALTER TABLE cards ADD CONSTRAINT ck_cards_card_type CHECK ({CARD_TYPE_CHECK})")
            )
        return True

    if engine.dialect.name == "sqlite":
        # SQLite cannot change a CHECK constraint in place. The table is
        # rebuilt only while it holds no cards, so no data can be lost.
        with engine.begin() as connection:
            sql = connection.execute(
                text("SELECT sql FROM sqlite_master WHERE type='table' AND name='cards'")
            ).scalar()
            if sql is None or "prepaid" in sql:
                return False
            if connection.execute(text("SELECT COUNT(*) FROM cards")).scalar():
                raise RuntimeError(
                    "The cards table has rows and does not allow 'prepaid'. "
                    "Back up data/card_optimizer.db, delete it and run "
                    "python -m backend.seed again."
                )
            connection.execute(text("PRAGMA foreign_keys=OFF"))
            for table in ("offer_cards", "card_notes", "card_exclusions",
                          "card_spending_limits", "card_fees", "cashback_rules", "cards"):
                connection.execute(text(f"DROP TABLE IF EXISTS {table}"))
        Base.metadata.create_all(engine)
        return True

    return False


def keep_six_decimals(engine: Engine) -> list[str]:
    """Give the rates and caps six decimals. Returns the columns it changed.

    SQLite keeps whatever number it is given, so only PostgreSQL needs this.
    """
    if engine.dialect.name != "postgresql":
        return []
    changed = []
    with engine.begin() as connection:
        rows = connection.execute(
            text(
                "SELECT column_name, numeric_scale FROM information_schema.columns "
                "WHERE table_schema = current_schema() AND table_name = 'cashback_rules'"
            )
        )
        scales = {name: scale for name, scale in rows}
        for name, sql_type in SIX_DECIMAL_COLUMNS.items():
            if scales[name] < 6:
                connection.execute(
                    text(f"ALTER TABLE cashback_rules ALTER COLUMN {name} TYPE {sql_type}")
                )
                changed.append(name)
    return changed


def main(engine: Engine = default_engine) -> int:
    Base.metadata.create_all(engine)
    added = add_missing_rule_columns(engine)
    print(f"cashback_rules: added columns {added}" if added else "cashback_rules: up to date")
    print("cards: now allows 'prepaid'" if allow_prepaid_cards(engine) else "cards: up to date")
    for table, columns in (("cards", NEW_CARD_COLUMNS), ("card_fees", NEW_FEE_COLUMNS)):
        added = add_missing_columns(engine, table, columns)
        if added:
            print(f"{table}: added columns {added}")
    changed = keep_six_decimals(engine)
    if changed:
        print(f"cashback_rules: now six decimals in {changed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
