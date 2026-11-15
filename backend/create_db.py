"""Create the database tables, then list what exists.

Run from the project root:
    python -m backend.create_db

Safe to run twice: create_all only creates tables that are missing and never
touches existing data.
"""

from sqlalchemy import inspect

from backend import models  # noqa: F401  (importing registers the tables on Base)
from backend.database import DATABASE_URL, engine
from backend.models import Base


def create_tables() -> None:
    Base.metadata.create_all(engine)


def print_tables() -> None:
    inspector = inspect(engine)
    table_names = sorted(inspector.get_table_names())
    print(f"Database: {DATABASE_URL}")
    print(f"Tables: {len(table_names)}\n")
    for table_name in table_names:
        print(table_name)
        for column in inspector.get_columns(table_name):
            nullable = "NULL" if column["nullable"] else "NOT NULL"
            print(f"    {column['name']:<24} {str(column['type']):<16} {nullable}")
        for fk in inspector.get_foreign_keys(table_name):
            source = ", ".join(fk["constrained_columns"])
            target = ", ".join(fk["referred_columns"])
            print(f"    FK {source} -> {fk['referred_table']}.{target}")
        print()


if __name__ == "__main__":
    create_tables()
    print_tables()
