"""Load data/merchants.csv into the database.

Run from the project root (after python -m backend.load_mcc):
    python -m backend.load_merchants

The whole file is checked first; if any row is wrong nothing is saved.

Idempotent: a merchant is found by its English name. A merchant that users
have already promoted to "confirmed" is left alone, so re-running the loader
never throws away their corrections.
"""

import csv
import sys
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.database import PROJECT_ROOT, SessionLocal, engine
from backend.load_mcc import read_text
from backend.recommend import CATEGORY_FALLBACK
from backend.models import Base, Category, MccCode, Merchant

MERCHANTS_CSV_PATH = PROJECT_ROOT / "data" / "merchants.csv"
REQUIRED_COLUMNS = [
    "name_ar",
    "name_en",
    "business_type",
    "estimated_mcc",
    "category",
    "classification_source",
]
SOURCES = {"official", "estimated", "confirmed"}


def read_merchant_rows(path: Path) -> list[dict]:
    reader = csv.DictReader(read_text(path).splitlines())
    missing = [c for c in REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
    if missing:
        raise ValueError(f"merchants.csv is missing columns: {', '.join(missing)}")
    return [{key: (value or "").strip() for key, value in row.items()} for row in reader]


def check_rows(
    rows: list[dict], mcc_category: dict[str, str], category_codes: set[str]
) -> list[str]:
    """Return every problem in the file. Line numbers match the CSV file."""
    errors = []
    seen_names: set[str] = set()
    for line_number, row in enumerate(rows, start=2):  # line 1 is the header
        where = f"line {line_number} ({row['name_en'] or '?'})"
        for column in ("name_ar", "name_en", "category"):
            if not row[column]:
                errors.append(f'{where}: "{column}" is empty')
        key = row["name_en"].lower()
        if key in seen_names:
            errors.append(f"{where}: this English name appears twice")
        seen_names.add(key)

        if row["classification_source"] not in SOURCES:
            errors.append(
                f'{where}: classification_source is "{row["classification_source"]}"; '
                f"it must be one of: {', '.join(sorted(SOURCES))}"
            )
        if row["category"] and row["category"] not in category_codes:
            errors.append(f'{where}: unknown category "{row["category"]}"')

        mcc = row["estimated_mcc"]
        if mcc:
            if mcc not in mcc_category:
                errors.append(f'{where}: MCC "{mcc}" is not in the MCC list')
            elif mcc_category[mcc] != row["category"] and (
                # A delivery app is MCC 5814 (dining) but has a category of its
                # own that falls back to dining: both agree.
                CATEGORY_FALLBACK.get(row["category"]) != mcc_category[mcc]
            ):
                errors.append(
                    f'{where}: MCC {mcc} belongs to "{mcc_category[mcc]}" in '
                    f'category_mapping.yaml, but the row says "{row["category"]}"'
                )
    return errors


def upsert_merchants(
    session: Session, rows: list[dict], category_ids: dict[str, int]
) -> tuple[int, int, int]:
    """Returns (inserted, updated, skipped because users confirmed them)."""
    existing = {m.name_en.lower(): m for m in session.scalars(select(Merchant))}
    inserted = updated = skipped = 0
    for row in rows:
        merchant = existing.get(row["name_en"].lower())
        if merchant is None:
            merchant = Merchant(name_en=row["name_en"])
            session.add(merchant)
            inserted += 1
        elif merchant.classification_source == "confirmed":
            skipped += 1
            continue
        else:
            updated += 1
        merchant.name_ar = row["name_ar"]
        merchant.name_en = row["name_en"]
        merchant.category_id = category_ids[row["category"]]
        merchant.mcc = row["estimated_mcc"] or None
        merchant.classification_source = row["classification_source"]
    return inserted, updated, skipped


def main() -> int:
    rows = read_merchant_rows(MERCHANTS_CSV_PATH)
    Base.metadata.create_all(engine)

    with SessionLocal() as session:
        categories = session.scalars(select(Category)).all()
        if not categories:
            print("Categories are not in the database. Run: python -m backend.load_mcc")
            return 1
        category_ids = {c.code: c.id for c in categories}
        id_to_code = {c.id: c.code for c in categories}
        mcc_category = {
            m.mcc: id_to_code[m.category_id] for m in session.scalars(select(MccCode))
        }

        errors = check_rows(rows, mcc_category, set(category_ids))
        if errors:
            print(f"merchants.csv has {len(errors)} error(s). Nothing was saved.")
            for message in errors:
                print(f"    - {message}")
            return 1

        inserted, updated, skipped = upsert_merchants(session, rows, category_ids)
        session.commit()
        total = len(session.scalars(select(Merchant)).all())

    print(f"Rows in file: {len(rows)}")
    print(f"Inserted: {inserted}, updated: {updated}, kept as confirmed: {skipped}")
    print(f"Merchants in database: {total}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
