"""Load categories and the official MCC list into the database.

Run from the project root:
    python -m backend.load_mcc

Inputs:
    data/mcc_codes.csv          the MCC list (github.com/greggles/mcc-codes)
    data/category_mapping.yaml  which MCC belongs to which of our categories

Idempotent: running it twice leaves the database exactly as running it once.
Each row is looked up by its natural key (category code, MCC) and updated if
it exists or inserted if it does not. Nothing is ever inserted blindly.
"""

import csv
import sys
from pathlib import Path

import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.database import PROJECT_ROOT, SessionLocal, engine
from backend.models import Base, Category, MccCode

MCC_CSV_PATH = PROJECT_ROOT / "data" / "mcc_codes.csv"
MAPPING_PATH = PROJECT_ROOT / "data" / "category_mapping.yaml"


class MappingError(Exception):
    """The mapping file is wrong. The message says what to fix."""


def read_text(path: Path) -> str:
    """Read a text file as UTF-8, falling back to Windows-1252.

    The upstream CSV contains a few Windows-1252 dashes and apostrophes that
    are not valid UTF-8.
    """
    raw = path.read_bytes()
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252")


def expand_entry(entry: str) -> list[str]:
    """Turn "5411" into ["5411"] and "5811-5814" into the four codes."""
    entry = str(entry).strip()
    parts = entry.split("-")
    if len(parts) == 1:
        start = end = parts[0]
    elif len(parts) == 2:
        start, end = parts
    else:
        raise MappingError(f'"{entry}" is not a code or a range like "5811-5814".')
    for code in (start, end):
        if len(code) != 4 or not code.isdigit():
            raise MappingError(
                f'"{entry}": MCC codes must be exactly 4 digits, in quotes.'
            )
    if int(start) > int(end):
        raise MappingError(f'"{entry}": the range start is greater than its end.')
    return [f"{number:04d}" for number in range(int(start), int(end) + 1)]


def load_mapping(path: Path) -> tuple[list[dict], dict[str, str], str]:
    """Read the YAML file.

    Returns (categories, mcc -> category code, default category code).
    """
    config = yaml.safe_load(path.read_text(encoding="utf-8"))
    categories = config.get("categories") or []
    default_code = config.get("default_category")

    category_codes = [category["code"] for category in categories]
    if len(category_codes) != len(set(category_codes)):
        raise MappingError("A category code is listed twice.")
    if default_code not in category_codes:
        raise MappingError(
            f'default_category "{default_code}" is not one of the categories.'
        )

    mcc_to_category: dict[str, str] = {}
    for category in categories:
        for field in ("code", "name_ar", "name_en"):
            if not category.get(field):
                raise MappingError(f'A category is missing "{field}": {category}')
        for entry in category.get("mcc") or []:
            for mcc in expand_entry(entry):
                if mcc in mcc_to_category:
                    raise MappingError(
                        f"MCC {mcc} is claimed by both "
                        f'"{mcc_to_category[mcc]}" and "{category["code"]}".'
                    )
                mcc_to_category[mcc] = category["code"]
    return categories, mcc_to_category, default_code


def read_mcc_rows(path: Path) -> list[tuple[str, str]]:
    """Return (mcc, description) for every row in the CSV."""
    reader = csv.DictReader(read_text(path).splitlines())
    rows = []
    for line in reader:
        mcc = line["mcc"].strip().zfill(4)
        description = " ".join(line["edited_description"].split())
        rows.append((mcc, description))
    return rows


def upsert_categories(session: Session, categories: list[dict]) -> dict[str, int]:
    """Insert or update each category. Returns category code -> id."""
    existing = {c.code: c for c in session.scalars(select(Category))}
    for item in categories:
        category = existing.get(item["code"])
        if category is None:
            category = Category(code=item["code"])
            session.add(category)
            existing[item["code"]] = category
        category.name_ar = item["name_ar"]
        category.name_en = item["name_en"]
    session.flush()  # sends the inserts so new categories get their ids
    return {code: category.id for code, category in existing.items()}


def upsert_mcc_codes(
    session: Session,
    rows: list[tuple[str, str]],
    mcc_to_category: dict[str, str],
    default_code: str,
    category_ids: dict[str, int],
) -> tuple[int, int]:
    """Insert or update each MCC. Returns (inserted, updated)."""
    existing = {m.mcc: m for m in session.scalars(select(MccCode))}
    inserted = updated = 0
    for mcc, description in rows:
        category_id = category_ids[mcc_to_category.get(mcc, default_code)]
        record = existing.get(mcc)
        if record is None:
            session.add(
                MccCode(mcc=mcc, description=description, category_id=category_id)
            )
            inserted += 1
        elif record.description != description or record.category_id != category_id:
            record.description = description
            record.category_id = category_id
            updated += 1
    return inserted, updated


def main() -> int:
    try:
        categories, mcc_to_category, default_code = load_mapping(MAPPING_PATH)
    except MappingError as error:
        print(f"Mapping file error: {error}")
        return 1

    rows = read_mcc_rows(MCC_CSV_PATH)
    Base.metadata.create_all(engine)

    # One transaction: either everything is saved or nothing is.
    with SessionLocal() as session:
        category_ids = upsert_categories(session, categories)
        inserted, updated = upsert_mcc_codes(
            session, rows, mcc_to_category, default_code, category_ids
        )
        session.commit()
        total = len(session.scalars(select(MccCode)).all())

    print(f"Categories: {len(categories)}")
    print(f"MCC codes in file: {len(rows)}")
    print(f"Inserted: {inserted}, updated: {updated}, unchanged: {len(rows) - inserted - updated}")
    print(f"MCC codes in database: {total}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
