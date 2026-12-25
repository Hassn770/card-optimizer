"""Validate card JSON files before anything is saved.

Run from the project root:
    python -m backend.validate_cards                      all files in data/cards/
    python -m backend.validate_cards path/to/card.json    specific files

validate_card() is a pure function: it receives the data, today's date and the
known categories, MCC codes and point programmes, and returns a list of error
messages. An empty list means the file is valid. It collects every error
instead of stopping at the first one, so a file can be fixed in one pass.

validate_programs() does the same for data/point_programs.json.
"""

import json
import re
import sys
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Optional

from backend.database import PROJECT_ROOT
from backend.load_mcc import MAPPING_PATH, MCC_CSV_PATH, load_mapping, read_mcc_rows

CARDS_DIR = PROJECT_ROOT / "data" / "cards"
PROGRAMS_PATH = PROJECT_ROOT / "data" / "point_programs.json"

MAX_AGE_DAYS = 60
CARD_TYPES = {"credit", "mada", "prepaid"}
FEE_UNITS = {"SAR", "percent"}
FEE_TYPES = {
    "annual",
    "foreign_transaction",
    "cash_advance",
    "late_payment",
    "card_replacement",
    "issue",  # once, when the card is made
    "monthly",
    "extra_currency",  # for each currency added to a prepaid card
    "other",
}
LIMIT_TYPES = {
    "min_monthly_spend",
    "min_credit_limit",
    "max_credit_limit",
    "min_salary",
    "other",
}

# What earns nothing above the credit limit: all spending, or local only.
LIMIT_APPLIES_TO = {"all", "local"}

POINT_UNITS = {"point", "mile", "riyal"}
# Who says what a point is worth: the bank, a partner shop, or us.
VALUE_BASES = {"bank", "partner", "estimate"}

CARD_IMAGES_DIR = Path(__file__).resolve().parent.parent / "frontend" / "img" / "cards"

MISSING = object()  # marks "key not present", which is different from null


def check_points_rule(check: "_Checker", rule: dict, where: str) -> None:
    """A points card states points only. What they are worth in riyals is worked
    out from the programme when the card is loaded, so it is never typed here."""
    check.amount(rule, "points_per_sar", where)
    for key in ("monthly_cap_points", "per_transaction_cap_points"):
        if key in rule:
            check.amount(rule, key, where, nullable=True)
    for key in ("rate_percent", "monthly_cap_sar", "per_transaction_cap_sar", "tiers"):
        if key in rule:
            check.error(where, f'"{key}" does not belong on a points card: state points instead')


def check_changes(check: "_Checker", rule: dict, is_points: bool, where: str) -> None:
    """Rates the bank announced ahead of time: [{"from": "2027-01-01", ...}]."""
    changes = rule.get("changes")
    if changes is None:
        return
    if not isinstance(changes, list) or not changes:
        check.error(where, '"changes" must be a non-empty list or null')
        return
    for number, change in enumerate(changes, start=1):
        change_where = f"{where}.changes[{number}]"
        if not isinstance(change, dict):
            check.error(change_where, "must be an object { }")
            continue
        if to_date(change.get("from")) is None:
            check.error(change_where, f'"from" is {change.get("from")!r}; use the form YYYY-MM-DD')
        if is_points:
            check.amount(change, "points_per_sar", change_where)
        else:
            check.percent(change, "rate_percent", change_where)
    if rule.get("tiers"):
        check.error(where, '"changes" cannot be used together with "tiers"')


def check_credit_limit_rule(check: "_Checker", card: dict) -> None:
    """Set when the bank's terms say that spending above the credit limit earns
    nothing. Left out when they do not."""
    rule = card.get("credit_limit_rule")
    if rule is None:
        return
    where = "card.credit_limit_rule"
    if not isinstance(rule, dict):
        check.error(where, "must be an object { } or null")
        return
    if card.get("card_type") != "credit":
        check.error(where, "belongs on credit cards only")
    check.choice(rule, "applies_to", LIMIT_APPLIES_TO, where)
    check.source(rule, where)


def check_choice(check: "_Checker", card: dict, rules: list) -> None:
    """A card whose owner decides which category gets which rate."""
    choice = card.get("choice")
    if choice is None:
        return
    where = "card.choice"
    if not isinstance(choice, dict):
        check.error(where, "must be an object { } or null")
        return
    check.source(choice, where)
    if card.get("reward_type") not in (None, "cashback"):
        check.error(where, "belongs on cashback cards only")
    rates = choice.get("rates")
    numbers = [to_decimal(rate) for rate in rates] if isinstance(rates, list) else []
    if not numbers or not all(number is not None and 0 < number <= 100 for number in numbers):
        check.error(where, '"rates" must be a list of percentages, one for each category')
        return
    categories = choice.get("categories")
    if (
        not isinstance(categories, list)
        or len(categories) != len(numbers)
        or len(set(map(str, categories))) != len(categories)
    ):
        check.error(where, '"categories" must name as many different categories as there are rates')
        return
    own = {rule.get("category"): rule for rule in rules if isinstance(rule, dict)}
    for category in categories:
        if to_decimal(own.get(category, {}).get("rate_percent")) != min(numbers):
            check.error(
                where, f"{category!r} needs a cashback rule with the lowest rate, {min(numbers)}%"
            )
    # The page shows them as one: "one kind at 10%, at most 250 a month".
    limits = [
        [own.get(category, {}).get(key) for key in ("monthly_cap_sar", "cap_group", "tiers")]
        for category in categories
    ]
    if any(limit != limits[0] for limit in limits):
        check.error(where, "the rules of its categories must have the same limits")


def check_vat(check: "_Checker", fee: dict, where: str) -> None:
    """Whether a percentage fee has the VAT in it already: true, false (the bank
    adds 15% of the fee) or null (it does not say). It has to be answered."""
    is_rate = fee.get("unit") == "percent" and to_decimal(fee.get("amount")) != 0
    if not is_rate:
        if "vat_included" in fee:
            check.error(where, '"vat_included" is for percentage fees above zero only')
    elif check.get(fee, "vat_included", where) not in (True, False, None, MISSING):
        check.error(where, '"vat_included" must be true, false, or null when the bank does not say')


def check_optional_rule_fields(check: "_Checker", rule: dict, where: str) -> None:
    """Fields only some cards need. Each may be left out."""
    for key in ("per_transaction_cap_sar", "min_transaction_sar"):
        if key in rule:
            check.amount(rule, key, where, nullable=True)
    group = rule.get("cap_group")
    if group is not None and (not isinstance(group, str) or not group.strip()):
        check.error(where, '"cap_group" must be non-empty text or null')
    tiers = rule.get("tiers")
    if tiers is not None:
        if not isinstance(tiers, list) or not tiers:
            check.error(where, '"tiers" must be a non-empty list or null')
        else:
            for number, tier in enumerate(tiers, start=1):
                tier_where = f"{where}.tiers[{number}]"
                if not isinstance(tier, dict):
                    check.error(tier_where, "must be an object { }")
                    continue
                check.amount(tier, "min_monthly_spend_sar", tier_where)
                check.percent(tier, "rate_percent", tier_where)
                if "monthly_cap_sar" in tier:
                    check.amount(tier, "monthly_cap_sar", tier_where, nullable=True)
    merchants = rule.get("merchants")
    if merchants is not None and (
        not isinstance(merchants, list)
        or not merchants
        or not all(isinstance(m, str) and m.strip() for m in merchants)
    ):
        check.error(where, '"merchants" must be a non-empty list of names or null')


def to_decimal(value: Any) -> Optional[Decimal]:
    """Convert a JSON number to Decimal. Returns None if it is not a number."""
    # bool is a subclass of int in Python, so True would pass as 1.
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    try:
        number = Decimal(str(value).strip())
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


def to_date(value: Any) -> Optional[date]:
    """Convert "2026-11-15" to a date. Returns None if it is not a valid date."""
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        return None


class _Checker:
    """Collects errors, each prefixed with where in the file it was found."""

    def __init__(self, today: date):
        self.today = today
        self.errors: list[str] = []

    def error(self, where: str, message: str) -> None:
        self.errors.append(f"{where}: {message}")

    def get(self, obj: dict, key: str, where: str) -> Any:
        """Return obj[key], or MISSING (and record an error) if the key is absent."""
        if key not in obj:
            self.error(where, f'missing field "{key}"')
            return MISSING
        return obj[key]

    def text(self, obj: dict, key: str, where: str) -> None:
        value = self.get(obj, key, where)
        if value is MISSING:
            return
        if not isinstance(value, str) or not value.strip():
            self.error(where, f'"{key}" must be non-empty text')

    def choice(self, obj: dict, key: str, allowed: set, where: str) -> None:
        value = self.get(obj, key, where)
        if value is MISSING:
            return
        if not isinstance(value, str) or value not in allowed:
            options = ", ".join(sorted(allowed))
            self.error(where, f'"{key}" is {value!r}; it must be one of: {options}')

    def amount(
        self, obj: dict, key: str, where: str, *, nullable: bool = False
    ) -> Optional[Decimal]:
        """A money amount: a number that is not negative."""
        value = self.get(obj, key, where)
        if value is MISSING:
            return None
        if value is None:
            if not nullable:
                self.error(where, f'"{key}" cannot be null')
            return None
        number = to_decimal(value)
        if number is None:
            self.error(where, f'"{key}" is {value!r}; it must be a number')
        elif number < 0:
            self.error(where, f'"{key}" is {number}; it cannot be negative')
        return number

    def percent(self, obj: dict, key: str, where: str) -> None:
        number = self.amount(obj, key, where)
        if number is not None and number > 100:
            self.error(where, f'"{key}" is {number}%; a rate cannot be above 100%')

    def source(self, obj: dict, where: str) -> None:
        """Every bank fact needs a source_url and a recent verified_at."""
        url = obj.get("source_url")
        if not isinstance(url, str) or not url.strip():
            self.error(where, 'missing "source_url": every fact needs its source')
        elif not url.startswith(("http://", "https://")):
            self.error(where, f'"source_url" is {url!r}; it must start with https://')

        raw = obj.get("verified_at")
        if raw is None or raw == "":
            self.error(where, 'missing "verified_at"')
            return
        verified = to_date(raw)
        if verified is None:
            self.error(where, f'"verified_at" is {raw!r}; use the form YYYY-MM-DD')
            return
        age = (self.today - verified).days
        if age < 0:
            self.error(where, f'"verified_at" is {verified}, which is in the future')
        elif age > MAX_AGE_DAYS:
            self.error(
                where,
                f'"verified_at" is {verified}, {age} days ago; data older than '
                f"{MAX_AGE_DAYS} days must be checked again on the bank's website",
            )


def validate_programs(programs: Any, today: date) -> list[str]:
    """Return every problem found in point_programs.json. Empty list = valid."""
    if not isinstance(programs, list) or not programs:
        return ["file: must be a list of programmes [ { ... } ]"]
    check = _Checker(today)
    seen: set = set()
    for index, program in enumerate(programs, start=1):
        where = f"programs[{index}]"
        if not isinstance(program, dict):
            check.error(where, "must be an object { }")
            continue
        for key, limit in (("code", 20), ("name_ar", 100), ("name_en", 100),
                           ("note_ar", 300), ("note_en", 300), ("source_url", 500)):
            check.text(program, key, where)
            if isinstance(program.get(key), str) and len(program[key]) > limit:
                check.error(where, f'"{key}" is longer than {limit} characters')
        check.choice(program, "unit", POINT_UNITS, where)
        check.choice(program, "basis", VALUE_BASES, where)
        if check.amount(program, "value_sar", where) == 0:
            check.error(where, '"value_sar" must be more than zero')
        if program.get("code") in seen:
            check.error(where, f"{program['code']!r} is in the file twice")
        seen.add(program.get("code"))
        check.source(program, where)
    return check.errors


def validate_card(
    data: Any,
    today: date,
    known_categories: set[str],
    known_mccs: set[str],
    known_programs: set[str],
) -> list[str]:
    """Return every problem found in one card file. Empty list = valid."""
    check = _Checker(today)

    if not isinstance(data, dict):
        return ["file: the top level must be a JSON object { ... }"]

    # --- top-level sections ---
    sections: dict[str, Any] = {}
    for key, expected in (
        ("bank", dict),
        ("card", dict),
        ("cashback_rules", list),
        ("fees", list),
        ("spending_limits", list),
        ("exclusions", list),
        ("pros", list),
        ("cons", list),
    ):
        value = check.get(data, key, "file")
        if value is MISSING:
            continue
        if not isinstance(value, expected):
            kind = "an object { }" if expected is dict else "a list [ ]"
            check.error("file", f'"{key}" must be {kind}')
            continue
        sections[key] = value

    # --- bank ---
    bank = sections.get("bank")
    if bank is not None:
        for key in ("code", "name_ar", "name_en", "website_url"):
            check.text(bank, key, "bank")

    # --- card ---
    card = sections.get("card")
    if card is not None:
        check.text(card, "name_ar", "card")
        check.text(card, "name_en", "card")
        check.choice(card, "card_type", CARD_TYPES, "card")
        check.amount(card, "total_monthly_cap_sar", "card", nullable=True)
        cap_tiers = card.get("total_monthly_cap_tiers")
        if cap_tiers is not None:
            if not isinstance(cap_tiers, list) or not cap_tiers:
                check.error("card", '"total_monthly_cap_tiers" must be a non-empty list or null')
            else:
                for number, tier in enumerate(cap_tiers, start=1):
                    tier_where = f"card.total_monthly_cap_tiers[{number}]"
                    if not isinstance(tier, dict):
                        check.error(tier_where, "must be an object { }")
                        continue
                    check.amount(tier, "min_monthly_spend_sar", tier_where)
                    check.amount(tier, "cap_sar", tier_where)
        image = card.get("image")
        if image is not None and (
            not isinstance(image, str)
            or not re.fullmatch(r"[a-z0-9_]{1,74}\.(webp|svg)", image)
            or not (CARD_IMAGES_DIR / image).is_file()
        ):
            check.error("card", f'"image" must name a .webp or .svg file in frontend/img/cards: {image!r}')
        reward_type = card.get("reward_type")
        if reward_type not in (None, "cashback", "points", "none"):
            check.error("card", '"reward_type" must be "cashback", "points" or "none"')
        rules = data.get("cashback_rules") if isinstance(data.get("cashback_rules"), list) else []
        program = card.get("program")
        if reward_type == "points" and (
            not isinstance(program, str) or program not in known_programs
        ):
            options = ", ".join(sorted(known_programs))
            check.error("card", f'"program" is {program!r}; a points card must name one of: {options}')
        if reward_type != "points" and program is not None:
            check.error("card", '"program" belongs on points cards only')
        if reward_type == "none" and rules:
            check.error("card", 'a card with reward_type "none" must have no cashback_rules')
        check_credit_limit_rule(check, card)
        check_choice(check, card, rules)
        check.source(card, "card")

    # --- cashback rules ---
    is_points = (card or {}).get("reward_type") == "points"
    seen_categories: set = set()
    plain_categories: set = set()
    for index, rule in enumerate(sections.get("cashback_rules", []), start=1):
        where = f"cashback_rules[{index}]"
        if not isinstance(rule, dict):
            check.error(where, "must be an object { }")
            continue
        category = check.get(rule, "category", where)
        if category is not MISSING:
            if category is not None and (
                not isinstance(category, str) or category not in known_categories
            ):
                options = ", ".join(sorted(known_categories))
                check.error(
                    where,
                    f'unknown category {category!r}; use null for the base rate '
                    f"or one of: {options}",
                )
            else:
                merchants = rule.get("merchants") or []
                key = (category, tuple(sorted(str(m).lower() for m in merchants)) if isinstance(merchants, list) else ())
                if key in seen_categories:
                    label = "the base rate (null)" if category is None else repr(category)
                    check.error(where, f"a second rule for {label}; one rule per category")
                seen_categories.add(key)
                # The database keeps one rule per category, so a rule for named
                # merchants must not reuse a category another rule has.
                if category is not None:
                    if category in plain_categories:
                        check.error(
                            where,
                            f"category {category!r} is used by another rule; give the rule "
                            'for named merchants "category": null',
                        )
                    plain_categories.add(category)
        if is_points:
            check_points_rule(check, rule, where)
        else:
            check.percent(rule, "rate_percent", where)
            check.amount(rule, "monthly_cap_sar", where, nullable=True)
        check_optional_rule_fields(check, rule, where)
        check_changes(check, rule, is_points, where)
        check.source(rule, where)

    # --- fees ---
    for index, fee in enumerate(sections.get("fees", []), start=1):
        where = f"fees[{index}]"
        if not isinstance(fee, dict):
            check.error(where, "must be an object { }")
            continue
        check.choice(fee, "fee_type", FEE_TYPES, where)
        check.choice(fee, "unit", FEE_UNITS, where)
        if fee.get("unit") == "percent":
            check.percent(fee, "amount", where)
        else:
            check.amount(fee, "amount", where)
        check_vat(check, fee, where)
        check.source(fee, where)

    # --- spending limits ---
    for index, limit in enumerate(sections.get("spending_limits", []), start=1):
        where = f"spending_limits[{index}]"
        if not isinstance(limit, dict):
            check.error(where, "must be an object { }")
            continue
        check.choice(limit, "limit_type", LIMIT_TYPES, where)
        check.amount(limit, "amount_sar", where)
        check.source(limit, where)

    # --- exclusions ---
    for index, exclusion in enumerate(sections.get("exclusions", []), start=1):
        where = f"exclusions[{index}]"
        if not isinstance(exclusion, dict):
            check.error(where, "must be an object { }")
            continue
        mcc = check.get(exclusion, "mcc", where)
        category = check.get(exclusion, "category", where)
        if mcc is None and category is None:
            check.error(
                where,
                'set "mcc" or "category"; an exclusion with neither cannot be '
                "applied by the recommendation engine",
            )
        if mcc is not MISSING and mcc is not None and (
            not isinstance(mcc, str) or mcc not in known_mccs
        ):
            check.error(where, f"unknown MCC {mcc!r}; it must be a 4-digit code in quotes")
        if category is not MISSING and category is not None and (
            not isinstance(category, str) or category not in known_categories
        ):
            check.error(where, f"unknown category {category!r}")
        check.text(exclusion, "description_ar", where)
        check.source(exclusion, where)

    # --- pros and cons ---
    for key in ("pros", "cons"):
        for index, note in enumerate(sections.get(key, []), start=1):
            if not isinstance(note, str) or not note.strip():
                check.error(f"{key}[{index}]", "must be non-empty text")

    # --- text lengths: the database columns are this long, and PostgreSQL
    # (unlike SQLite) refuses longer text ---
    def too_long(value, limit, where):
        if isinstance(value, str) and len(value) > limit:
            check.error(where, f"text is {len(value)} characters; the limit is {limit}")

    if bank is not None:
        for key in ("name_ar", "name_en"):
            too_long(bank.get(key), 100, f"bank.{key}")
        too_long(bank.get("code"), 20, "bank.code")
    if card is not None:
        for key in ("name_ar", "name_en"):
            too_long(card.get(key), 150, f"card.{key}")
    for key in ("pros", "cons"):
        for index, note in enumerate(sections.get(key, []), start=1):
            too_long(note, 300, f"{key}[{index}]")
    for index, exclusion in enumerate(sections.get("exclusions", []), start=1):
        if isinstance(exclusion, dict):
            too_long(exclusion.get("description_ar"), 300, f"exclusions[{index}]")
    for name in ("card", "cashback_rules", "fees", "spending_limits", "exclusions"):
        items = [sections.get(name)] if name == "card" else sections.get(name, [])
        for index, item in enumerate(items or [], start=1):
            if isinstance(item, dict):
                too_long(item.get("source_url"), 500, f"{name}[{index}].source_url")
                too_long(item.get("cap_group"), 40, f"{name}[{index}].cap_group")

    return check.errors


def read_programs(path: Path = PROGRAMS_PATH) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def load_reference_data() -> tuple[set[str], set[str], set[str]]:
    """The codes a card file may use: categories, MCCs and point programmes."""
    categories, _, _ = load_mapping(MAPPING_PATH)
    known_categories = {category["code"] for category in categories}
    known_mccs = {mcc for mcc, _ in read_mcc_rows(MCC_CSV_PATH)}
    known_programs = {program["code"] for program in read_programs()}
    return known_categories, known_mccs, known_programs


def validate_file(
    path: Path, today: date, *reference: set[str]
) -> tuple[Any, list[str]]:
    """Read and validate one file. Returns (data, errors).

    reference: what load_reference_data() returned.
    """
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return None, ["file: not found"]
    except json.JSONDecodeError as error:
        return None, [
            f"file: not valid JSON (line {error.lineno}, column {error.colno}): {error.msg}"
        ]
    return data, validate_card(data, today, *reference)


WARN_DAYS_BEFORE_EXPIRY = 14


def oldest_verified_dates(paths: list[Path]) -> list[tuple[Path, date]]:
    """Each card file with the oldest "verified_at" found anywhere inside it."""
    found = []
    for path in paths:
        text = path.read_text(encoding="utf-8")
        dates = [to_date(d) for d in re.findall(r'"verified_at":\s*"([^"]+)"', text)]
        dates = [d for d in dates if d is not None]
        if dates:
            found.append((path, min(dates)))
    return found


def expiry_warnings(paths: list[Path], today: date) -> list[str]:
    """Files whose data will be too old to load within WARN_DAYS_BEFORE_EXPIRY days.

    After MAX_AGE_DAYS a file is rejected at deploy time and its card stops
    being updated, so this is the reminder to check the bank's site again.
    """
    messages = []
    for path, oldest in oldest_verified_dates(paths):
        days_left = MAX_AGE_DAYS - (today - oldest).days
        if days_left <= WARN_DAYS_BEFORE_EXPIRY:
            state = "EXPIRED" if days_left < 0 else f"expires in {days_left} days"
            messages.append(f"{path.name}: verified {oldest}, {state}")
    return messages


def find_card_files(arguments: list[str]) -> list[Path]:
    """Files named on the command line, or every .json file in data/cards/."""
    if arguments:
        return [Path(argument) for argument in arguments]
    return sorted(CARDS_DIR.glob("*.json"))


def main() -> int:
    paths = find_card_files(sys.argv[1:])
    if not paths:
        print(f"No card files found in {CARDS_DIR}")
        return 1

    reference = load_reference_data()
    today = date.today()
    failed = 0
    for path in paths:
        _, errors = validate_file(path, today, *reference)
        if errors:
            failed += 1
            print(f"INVALID  {path}  ({len(errors)} errors)")
            for message in errors:
                print(f"    - {message}")
        else:
            print(f"OK       {path}")

    print(f"\n{len(paths) - failed} valid, {failed} invalid")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
