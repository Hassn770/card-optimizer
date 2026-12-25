"""Save validated card JSON files into the database.

Run from the project root (after backend.load_mcc and backend.points):
    python -m backend.load_cards                      all files in data/cards/
    python -m backend.load_cards path/to/card.json    specific files

Every file is validated first. If any file has an error, nothing at all is
saved: a half-loaded database is worse than an empty one.

Idempotent: a bank is found by its code and a card by (bank, English name).
An existing card keeps its row and id, and its rules, fees, limits, exclusions
and notes are replaced by what the file says now.
"""

import json
import sys
from datetime import date
from decimal import Decimal
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.database import SessionLocal, engine
from backend.models import (
    Bank,
    Base,
    Card,
    CardExclusion,
    CardFee,
    CardNote,
    CardSpendingLimit,
    CashbackRule,
    Category,
    PointProgram,
)
from backend.points import cap_in_sar, rate_percent
from backend.validate_cards import find_card_files, load_reference_data, validate_file


def _tier_row(tier: dict) -> list[str]:
    """[min spend, rate], plus the tier's own monthly cap when the file gives one."""
    row = [str(tier["min_monthly_spend_sar"]), str(tier["rate_percent"])]
    if tier.get("monthly_cap_sar") is not None:
        row.append(str(tier["monthly_cap_sar"]))
    return row


def _money(value) -> Optional[Decimal]:
    """JSON number -> Decimal, going through str so 2.5 does not become 2.4999..."""
    return None if value is None else Decimal(str(value))


def _source(item: dict) -> dict:
    return {
        "source_url": item["source_url"].strip(),
        "verified_at": date.fromisoformat(item["verified_at"].strip()),
    }


def _json(value) -> Optional[str]:
    return json.dumps(value) if value else None


def _changes(rule: dict, program: Optional[PointProgram]) -> Optional[str]:
    """The rates a bank announced ahead of time, worked out like today's."""
    return _json([
        {
            "from": change["from"],
            "rate_percent": str(
                rate_percent(_money(change["points_per_sar"]), program.value_sar)
                if program else _money(change["rate_percent"])
            ),
            "points_per_sar": str(change["points_per_sar"]) if program else None,
        }
        for change in sorted(rule.get("changes") or [], key=lambda change: change["from"])
    ])


def _reward(rule: dict, program: Optional[PointProgram]) -> dict:
    """What a rule pays, in riyals. A points card states points, so its rate and
    its caps are worked out here from what a point of its programme is worth."""
    if program is None:
        return {
            "rate_percent": _money(rule["rate_percent"]),
            "monthly_cap_sar": _money(rule["monthly_cap_sar"]),
            "per_transaction_cap_sar": _money(rule.get("per_transaction_cap_sar")),
        }
    points = _money(rule["points_per_sar"])
    return {
        "points_per_sar": points,
        "rate_percent": rate_percent(points, program.value_sar),
        "monthly_cap_sar": cap_in_sar(_money(rule.get("monthly_cap_points")), program.value_sar),
        "per_transaction_cap_sar": cap_in_sar(
            _money(rule.get("per_transaction_cap_points")), program.value_sar
        ),
    }


def save_card(
    session: Session,
    data: dict,
    category_ids: dict[str, int],
    programs: dict[str, PointProgram],
) -> str:
    """Insert or update one card. Returns "inserted" or "updated"."""
    bank_data = data["bank"]
    bank = session.scalar(select(Bank).where(Bank.code == bank_data["code"]))
    if bank is None:
        bank = Bank(code=bank_data["code"])
        session.add(bank)
    bank.name_ar = bank_data["name_ar"]
    bank.name_en = bank_data["name_en"]
    bank.website_url = bank_data["website_url"]

    card_data = data["card"]
    card = None
    if bank.id is not None:  # a brand-new bank cannot have cards yet
        card = session.scalar(
            select(Card).where(
                Card.bank_id == bank.id, Card.name_en == card_data["name_en"]
            )
        )
    action = "updated"
    if card is None:
        card = Card(bank=bank, name_en=card_data["name_en"])
        session.add(card)
        action = "inserted"

    card.name_ar = card_data["name_ar"]
    card.card_type = card_data["card_type"]
    card.total_monthly_cap_sar = _money(card_data["total_monthly_cap_sar"])
    cap_tiers = card_data.get("total_monthly_cap_tiers")
    card.total_cap_tiers_json = (
        json.dumps([[str(t["min_monthly_spend_sar"]), str(t["cap_sar"])] for t in cap_tiers])
        if cap_tiers
        else None
    )
    card.reward_type = card_data.get("reward_type") or None
    program = programs[card_data["program"]] if card_data.get("program") else None
    card.point_program = program
    card.image = card_data.get("image") or None
    card.credit_limit_rule_json = _json(card_data.get("credit_limit_rule"))
    card.choice_json = _json(card_data.get("choice"))
    card.source_url = _source(card_data)["source_url"]
    card.verified_at = _source(card_data)["verified_at"]

    # Replace the card's child rows with what the file says now.
    # Emptying a list deletes its rows (the delete-orphan cascade on Card).
    # The flush sends those DELETEs to the database right away. Without it,
    # SQLAlchemy would send the new INSERTs first, and the new rule for
    # "dining" would collide with the old one on the unique constraint.
    if action == "updated":
        for children in (
            card.cashback_rules,
            card.fees,
            card.spending_limits,
            card.exclusions,
            card.notes,
        ):
            children.clear()
        session.flush()

    card.cashback_rules = [
        CashbackRule(
            category_id=category_ids[rule["category"]] if rule["category"] else None,
            **_reward(rule, program),
            min_transaction_sar=_money(rule.get("min_transaction_sar")),
            cap_group=(rule.get("cap_group") or None),
            tiers_json=(
                json.dumps(
                    [_tier_row(t) for t in rule["tiers"]]
                )
                if rule.get("tiers")
                else None
            ),
            merchants_json=(
                json.dumps([m.strip() for m in rule["merchants"]], ensure_ascii=False)
                if rule.get("merchants")
                else None
            ),
            changes_json=_changes(rule, program),
            **_source(rule),
        )
        for rule in data["cashback_rules"]
    ]
    card.fees = [
        CardFee(
            fee_type=fee["fee_type"],
            amount=_money(fee["amount"]),
            unit=fee["unit"],
            vat_included=fee.get("vat_included"),
            **_source(fee),
        )
        for fee in data["fees"]
    ]
    card.spending_limits = [
        CardSpendingLimit(
            limit_type=limit["limit_type"],
            amount_sar=_money(limit["amount_sar"]),
            **_source(limit),
        )
        for limit in data["spending_limits"]
    ]
    card.exclusions = [
        CardExclusion(
            mcc=exclusion["mcc"],
            category_id=(
                category_ids[exclusion["category"]] if exclusion["category"] else None
            ),
            description_ar=exclusion["description_ar"].strip(),
            **_source(exclusion),
        )
        for exclusion in data["exclusions"]
    ]
    card.notes = [
        CardNote(kind=kind, text_ar=text.strip(), sort_order=order)
        for kind, key in (("pro", "pros"), ("con", "cons"))
        for order, text in enumerate(data[key])
    ]
    session.flush()
    return action


def remove_cards_without_files(session, files: list[dict]) -> list[str]:
    """Delete cards that no file describes any more. Returns their names.

    Cards are matched the way save_card finds them: bank code + English name.
    Deleting a card also deletes its rules, fees, limits, exclusions and notes
    (the delete-orphan cascade) and its rows in offer_cards.
    """
    wanted = {(d["bank"]["code"], d["card"]["name_en"]) for d in files}
    removed = []
    for card in session.scalars(select(Card)).all():
        if (card.bank.code, card.name_en) not in wanted:
            removed.append(f"{card.bank.code}: {card.name_en}")
            session.delete(card)
    session.flush()
    return removed


def main() -> int:
    paths = find_card_files(sys.argv[1:])
    if not paths:
        print("No card files found.")
        return 1

    # Step 1: validate everything before touching the database.
    reference = load_reference_data()
    known_categories, _, known_programs = reference
    today = date.today()
    valid_files = []
    failed = 0
    for path in paths:
        data, errors = validate_file(path, today, *reference)
        if errors:
            failed += 1
            print(f"INVALID  {path}  ({len(errors)} errors)")
            for message in errors:
                print(f"    - {message}")
        else:
            valid_files.append((path, data))
    if failed:
        print(f"\nNothing was saved: fix the {failed} invalid file(s) first.")
        return 1

    # Step 2: save everything in one transaction.
    Base.metadata.create_all(engine)
    with SessionLocal() as session:
        category_ids = {c.code: c.id for c in session.scalars(select(Category))}
        if not known_categories <= set(category_ids):
            print("Categories are not in the database. Run: python -m backend.load_mcc")
            return 1
        programs = {p.code: p for p in session.scalars(select(PointProgram))}
        if not known_programs <= set(programs):
            print("Point programmes are not in the database. Run: python -m backend.points")
            return 1
        for path, data in valid_files:
            action = save_card(session, data, category_ids, programs)
            print(f"{action:<9}{path}")
        if not sys.argv[1:]:
            # A full load: a card whose file was deleted must leave the site.
            for card in remove_cards_without_files(session, [data for _, data in valid_files]):
                print(f"removed  {card}")
        session.commit()
        total = len(session.scalars(select(Card)).all())

    print(f"\nCards in database: {total}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
