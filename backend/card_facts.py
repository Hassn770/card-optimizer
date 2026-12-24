"""What a card's own page says about it: every figure, with its source.

The facts are read and put in order here; the words are in
templates/card.html.
"""

import json
import re
from collections import Counter
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_DOWN, Decimal
from typing import Any, Optional
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from backend.database import PROJECT_ROOT
from backend.models import Card, CashbackRule
from backend.names import MONTHS, SHOPS

STALE_AFTER_DAYS = 60  # same window as the card validator

# The notes on the cards are written in Arabic; this has them in English.
_ENGLISH: dict[str, str] = json.loads(
    (PROJECT_ROOT / "data" / "translations_en.json").read_text(encoding="utf-8")
)


def oldest_verified(card: Card) -> date:
    """The oldest "last verified" date among the card and all its facts."""
    dates = [card.verified_at] + [
        item.verified_at
        for items in (card.cashback_rules, card.fees, card.spending_limits, card.exclusions)
        for item in items
    ]
    return min(dates)


def is_stale(card: Card, today: date) -> bool:
    return (today - oldest_verified(card)).days > STALE_AFTER_DAYS


def in_both(text_ar: str) -> list[Optional[str]]:
    return [text_ar, _ENGLISH.get(text_ar)]


_UNTIL = re.compile(r"(?:حتى|إلى) (\d{1,2})(?:[-/](\d{1,2})[-/]| ([\u0621-\u064a]+) )(\d{4})")


def has_ended(text_ar: str, today: date) -> bool:
    """Whether a note is about an offer that is over: "... حتى 31 ديسمبر 2026".
    Nobody has to come back and delete it on the day after."""
    ends = [
        date(int(year), int(number) if number else MONTHS["ar"].index(name) + 1, int(day))
        for day, number, name, year in _UNTIL.findall(text_ar)
        if number or name in MONTHS["ar"]
    ]
    return bool(ends) and max(ends) < today


@dataclass(frozen=True)
class Source:
    url: str
    checked_on: date

    @property
    def site(self) -> str:
        return (urlsplit(self.url).hostname or "").removeprefix("www.")


@dataclass
class Section:
    """Facts mostly share one source. That one is written once, under them; a
    fact from somewhere else carries its own."""

    rows: list[dict[str, Any]]
    source: Optional[Source] = None

    def __post_init__(self) -> None:
        sources = Counter(row["source"] for row in self.rows if row.get("source"))
        if sources:
            self.source = sources.most_common(1)[0][0]
            for row in self.rows:
                if row.get("source") == self.source:
                    row["source"] = None


@dataclass
class CardFacts:
    rates: Section
    fees: Section
    limits: Section
    excluded: Section
    pros: list[list[Optional[str]]]
    cons: list[list[Optional[str]]]
    names: list[str]  # the official ones
    bank_page: Optional[str]  # the card's page on the bank's site, if it is a page
    checked_on: date
    needs_check: bool


def _source(item: Any) -> Source:
    return Source(item.source_url, item.verified_at)


def _to_halala(value: Optional[Decimal]) -> Optional[Decimal]:
    return None if value is None else value.quantize(Decimal("0.01"), rounding=ROUND_DOWN)


def _rates(card: Card) -> list[dict[str, Any]]:
    """One row for each rate and limit. Kinds that get the same share a row;
    each says whether they share the limit too, or have one each."""
    rows: dict[tuple, dict[str, Any]] = {}
    groups: dict[str, set[tuple]] = {}  # the rows that share one limit
    for rule in sorted(card.cashback_rules, key=_highest, reverse=True):
        shops = [SHOPS.get(name, (name, name)) for name in json.loads(rule.merchants_json or "[]")]
        kind = rule.category.code if rule.category else None
        tiers = [[Decimal(value) for value in tier] for tier in json.loads(rule.tiers_json or "[]")]
        alone = rule.id if (shops or kind is None) else None
        key = (rule.rate_percent, rule.points_per_sar, rule.monthly_cap_sar, rule.cap_group,
               rule.per_transaction_cap_sar, rule.min_transaction_sar, rule.tiers_json, alone)
        groups.setdefault(rule.cap_group or "", set()).add(key)
        row = rows.setdefault(key, {
            "kinds": [],
            "shops": shops,
            "rate": rule.rate_percent.quantize(Decimal("0.01"), rounding=ROUND_DOWN),
            "points": rule.points_per_sar,
            "cap": None if any(len(tier) > 2 for tier in tiers) else _to_halala(rule.monthly_cap_sar),
            "has_cap": rule.monthly_cap_sar is not None or any(len(tier) > 2 for tier in tiers),
            "group": rule.cap_group,
            "purchase_cap": _to_halala(rule.per_transaction_cap_sar),
            "min_purchase": rule.min_transaction_sar,
            "tiers": tiers,
            "source": _source(rule),
        })
        if kind:
            row["kinds"].append(kind)
    for row in rows.values():
        # "each": one limit for each kind in the row. "row": one for all of
        # them. "rows": one for this row and others together.
        row["limit_for"] = (
            "each" if not row["group"] else "row" if len(groups[row["group"]]) == 1 else "rows"
        )
    # The rate for everything else reads best at the end.
    return sorted(rows.values(), key=lambda row: not (row["kinds"] or row["shops"]))


def _highest(rule: CashbackRule) -> Decimal:
    tiers = json.loads(rule.tiers_json or "[]")
    return max([rule.rate_percent] + [Decimal(tier[1]) for tier in tiers])


def card_facts(session: Session, card_id: int, today: date) -> CardFacts:
    card = session.scalars(
        select(Card)
        .where(Card.id == card_id)
        .options(
            selectinload(Card.cashback_rules).selectinload(CashbackRule.category),
            selectinload(Card.fees),
            selectinload(Card.spending_limits),
            selectinload(Card.exclusions),
            selectinload(Card.notes),
        )
    ).one()
    notes = [
        note for note in sorted(card.notes, key=lambda note: (note.sort_order, note.id))
        if not has_ended(note.text_ar, today)
    ]
    fee_order = ("annual", "monthly", "issue", "foreign_transaction", "extra_currency",
                 "cash_advance", "late_payment", "card_replacement")
    fees = sorted(
        card.fees,
        key=lambda fee: fee_order.index(fee.fee_type) if fee.fee_type in fee_order else 99,
    )
    limits = [
        {"type": limit.limit_type, "amount": limit.amount_sar, "source": _source(limit)}
        for limit in card.spending_limits
    ]
    if card.total_monthly_cap_sar is not None:
        limits.insert(0, {
            "type": "total_cap",
            "amount": _to_halala(card.total_monthly_cap_sar),
            "tiers": [[Decimal(value) for value in tier]
                      for tier in json.loads(card.total_cap_tiers_json or "[]")],
            "source": _source(card),
        })
    return CardFacts(
        rates=Section(_rates(card)),
        fees=Section([
            {"type": fee.fee_type, "amount": fee.amount, "unit": fee.unit, "source": _source(fee)}
            for fee in fees
        ]),
        limits=Section(limits),
        excluded=Section([
            {"text": in_both(exclusion.description_ar), "source": _source(exclusion)}
            for exclusion in card.exclusions
        ]),
        pros=[in_both(note.text_ar) for note in notes if note.kind == "pro"],
        cons=[in_both(note.text_ar) for note in notes if note.kind == "con"],
        names=[card.name_ar, card.name_en],
        bank_page=None if urlsplit(card.source_url).path.lower().endswith(".pdf") else card.source_url,
        checked_on=oldest_verified(card),
        needs_check=is_stale(card, today),
    )
