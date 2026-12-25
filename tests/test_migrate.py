"""The schema update run on every deploy (backend/migrate.py)."""

from sqlalchemy import create_engine, inspect, text

from backend.migrate import NEW_CARD_COLUMNS, NEW_FEE_COLUMNS, NEW_RULE_COLUMNS, main as migrate


def old_database(tmp_path):
    """A database as the Day 13 code created it: no new columns, no 'prepaid'."""
    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with engine.begin() as connection:
        connection.execute(text(
            "CREATE TABLE cards (id INTEGER PRIMARY KEY, card_type VARCHAR(10), "
            "CONSTRAINT ck_cards_card_type CHECK (card_type IN ('credit', 'mada')))"
        ))
        connection.execute(text(
            "CREATE TABLE cashback_rules (id INTEGER PRIMARY KEY, card_id INTEGER, "
            "rate_percent NUMERIC(5, 2), monthly_cap_sar NUMERIC(10, 2))"
        ))
        connection.execute(text(
            "CREATE TABLE card_fees (id INTEGER PRIMARY KEY, card_id INTEGER, amount NUMERIC(10, 2))"
        ))
    return engine


def test_migrate_adds_columns_and_allows_prepaid(tmp_path):
    engine = old_database(tmp_path)

    migrate(engine)

    for table, new in (
        ("cashback_rules", NEW_RULE_COLUMNS), ("cards", NEW_CARD_COLUMNS), ("card_fees", NEW_FEE_COLUMNS),
    ):
        assert set(new) <= {c["name"] for c in inspect(engine).get_columns(table)}
    with engine.begin() as connection:
        sql = connection.execute(
            text("SELECT sql FROM sqlite_master WHERE name = 'cards'")
        ).scalar()
    assert "prepaid" in sql


def test_migrate_twice_changes_nothing(tmp_path, capsys):
    engine = old_database(tmp_path)
    migrate(engine)
    capsys.readouterr()

    migrate(engine)

    assert "up to date" in capsys.readouterr().out
