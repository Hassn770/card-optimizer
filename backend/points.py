"""What a point is worth: the rewards programmes in data/point_programs.json.

A card file says how many points it gives for each riyal, because that is what
the bank publishes. What one point is worth belongs to the programme, not to
the card, so it is written once per programme and every card of it follows.

    points per riyal x value of a point x 100 = the rate in percent

"basis" says where the value comes from, and the site shows it:
    bank      the bank states it
    partner   a partner of the programme states it (a shop that takes the points)
    estimate  ours, worked out from voucher prices or conversion rates

Run from the project root, before load_cards:
    python -m backend.points
"""

import sys
from datetime import date
from decimal import Decimal
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.database import SessionLocal, engine
from backend.models import Base, PointProgram
from backend.validate_cards import PROGRAMS_PATH, read_programs, validate_programs


SIX_PLACES = Decimal("0.000001")  # what the database columns keep


def rate_percent(points_per_sar: Decimal, value_sar: Decimal) -> Decimal:
    """3 points per riyal x 0.004 riyal each = 1.2 percent."""
    return (points_per_sar * value_sar * 100).quantize(SIX_PLACES)


def cap_in_sar(points: Optional[Decimal], value_sar: Decimal) -> Optional[Decimal]:
    """A cap the bank states in points, in riyals."""
    return None if points is None else (points * value_sar).quantize(SIX_PLACES)


def save_programs(session: Session, programs: list[dict]) -> None:
    """Insert or update every programme, found by its code."""
    known = {program.code: program for program in session.scalars(select(PointProgram))}
    for data in programs:
        program = known.get(data["code"])
        if program is None:
            program = PointProgram(code=data["code"])
            session.add(program)
        for key in ("name_ar", "name_en", "unit", "basis", "note_ar", "note_en", "source_url"):
            setattr(program, key, data[key])
        program.value_sar = Decimal(str(data["value_sar"]))
        program.verified_at = date.fromisoformat(data["verified_at"])
    session.flush()


def main() -> int:
    programs = read_programs()
    errors = validate_programs(programs, date.today())
    if errors:
        print(f"INVALID  {PROGRAMS_PATH.name}  ({len(errors)} errors)")
        for message in errors:
            print(f"    - {message}")
        return 1
    Base.metadata.create_all(engine)
    with SessionLocal() as session:
        save_programs(session, programs)
        session.commit()
    print(f"Point programmes in database: {len(programs)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
