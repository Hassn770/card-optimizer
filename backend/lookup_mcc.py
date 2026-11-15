"""Look up one or more MCC codes.

Run from the project root:
    python -m backend.lookup_mcc 5411 5812 0742
"""

import sys
from typing import Optional

from backend.database import SessionLocal
from backend.models import MccCode


def lookup_mcc(mcc: str) -> Optional[dict]:
    """Return the description and our category for an MCC, or None if unknown."""
    with SessionLocal() as session:
        record = session.get(MccCode, mcc.strip().zfill(4))
        if record is None:
            return None
        return {
            "mcc": record.mcc,
            "description": record.description,
            "category_code": record.category.code,
            "category_name_ar": record.category.name_ar,
            "category_name_en": record.category.name_en,
        }


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python -m backend.lookup_mcc 5411 [more codes]")
        return 1
    # Windows consoles default to a legacy encoding that cannot print Arabic.
    sys.stdout.reconfigure(encoding="utf-8")
    for mcc in sys.argv[1:]:
        result = lookup_mcc(mcc)
        if result is None:
            print(f"{mcc}: not found")
        else:
            print(
                f"{result['mcc']}: {result['description']} "
                f"-> {result['category_code']} ({result['category_name_ar']})"
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
