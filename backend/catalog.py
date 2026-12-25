"""Every card in one small file, for the pages that compare them.

Comparing 152 cards while a slider moves has to be instant, so the pages do it
in the browser (frontend/js/engine.js). This is what they need for it: the
rates, caps, fees and names, without the sources and notes, which only a
card's own page shows (see card_facts.py).

A value that is missing means "none" or "not known"; what each one means is
written next to it below. Names are [Arabic, English].
"""

import hashlib
import json
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, Optional

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from backend.database import PROJECT_ROOT
from backend.deps import get_session, get_today
from backend.models import Bank, Card, CardFee, CashbackRule, Category, PointProgram
from backend.names import BANKS, KINDS, SHOPS, short_card_names
from backend.recommend import CATEGORY_FALLBACK

PICTURES = PROJECT_ROOT / "frontend" / "img" / "cards"


def rates_day(today: date) -> date:
    """The day whose rates stand for the year ahead, which is what the pages
    work out: a rate that is about to change counts as what it will be for most
    of that year."""
    return today + timedelta(days=183)


def _number(value: Optional[Decimal]) -> Optional[float]:
    return None if value is None else float(value)


def _short(**values: Any) -> dict:
    """Leave out what is empty: most cards have no caps, tiers or exclusions."""
    return {key: value for key, value in values.items() if value is not None and value != []}


def _tiers(text: Optional[str]) -> list:
    return [[_number(Decimal(value)) for value in tier] for tier in json.loads(text or "[]")]


def _rule(rule: CashbackRule, day: date) -> dict:
    rate, points = rule.rate_on(day)
    return _short(
        category=rule.category.code if rule.category else None,  # missing: every category
        rate=_number(rate),
        points=_number(points),  # per riyal, on points cards
        cap=_number(rule.monthly_cap_sar),
        purchase_cap=_number(rule.per_transaction_cap_sar),
        min_purchase=_number(rule.min_transaction_sar),
        group=rule.cap_group,  # rules of one group share one cap
        tiers=_tiers(rule.tiers_json),  # [from this much a month, rate, cap if it has its own]
        shops=[SHOPS.get(name, (name, name))  # only in these shops
               for name in json.loads(rule.merchants_json or "[]")],
    )


def _fee(fees: list[CardFee], fee_type: str, unit: str) -> Optional[float]:
    amounts = [fee.charged for fee in fees if fee.fee_type == fee_type and fee.unit == unit]
    return _number(sum(amounts, Decimal("0"))) if amounts else None


def is_upright(picture: Path) -> bool:
    """Whether a card's picture is taller than it is wide: a few cards are
    printed that way, and the wallet has to lay them on their side."""
    try:
        with picture.open("rb") as file:
            head = file.read(30)
    except OSError:
        return False
    kind = head[12:16]  # the three ways a WebP file writes its size
    if kind == b"VP8X":
        width, height = (int.from_bytes(head[at:at + 3], "little") for at in (24, 27))
    elif kind == b"VP8L":
        bits = int.from_bytes(head[21:25], "little")
        width, height = bits & 0x3FFF, bits >> 14 & 0x3FFF
    elif kind == b"VP8 ":
        width, height = (int.from_bytes(head[at:at + 2], "little") & 0x3FFF for at in (26, 28))
    else:  # an SVG: all of them are wide
        return False
    return height > width


def _choice(card: Card) -> Optional[dict]:
    """The rates whose kinds the owner chooses. The rules of those kinds hold the
    lowest of them."""
    choice = json.loads(card.choice_json or "null")
    return choice and {"rates": choice["rates"], "kinds": choice["categories"]}


def _card(card: Card, name: list[str], category_codes: dict[int, str], day: date) -> dict:
    minimums = [
        limit.amount_sar for limit in card.spending_limits
        if limit.limit_type == "min_monthly_spend"
    ]
    return _short(
        id=card.id,
        bank=card.bank.code,
        name=name,
        type=card.card_type,
        reward=card.reward_type or "cashback",
        program=card.point_program.code if card.point_program else None,
        image=card.image,
        upright=(card.image is not None and is_upright(PICTURES / card.image)) or None,
        fee=_fee(card.fees, "annual", "SAR"),  # a year; missing: the bank does not say
        # With the VAT, where the bank adds it on top. Missing: not known.
        abroad_fee=_fee(card.fees, "foreign_transaction", "percent"),
        min_month=_number(max(minimums, default=None)),  # pays nothing below this
        cap=_number(card.total_monthly_cap_sar),
        cap_tiers=_tiers(card.total_cap_tiers_json),  # [from this much a month, cap]
        # "all" or "local": what earns nothing above the credit limit in a month.
        limit_stops=json.loads(card.credit_limit_rule_json or "{}").get("applies_to"),
        choice=_choice(card),
        excluded=sorted(
            {category_codes[e.category_id] for e in card.exclusions if e.category_id}
        ),
        rules=[_rule(rule, day) for rule in sorted(card.cashback_rules, key=lambda r: r.id)],
    )


def build_catalog(session: Session, today: date) -> dict:
    categories = session.scalars(select(Category).order_by(Category.id)).all()
    category_codes = {category.id: category.code for category in categories}
    cards = session.scalars(
        select(Card)
        .order_by(Card.id)
        .options(
            selectinload(Card.bank),
            selectinload(Card.fees),
            selectinload(Card.spending_limits),
            selectinload(Card.exclusions),
            selectinload(Card.point_program),
            selectinload(Card.cashback_rules).selectinload(CashbackRule.category),
        )
    ).all()
    names = short_card_names([(card.bank.code, card.name_ar, card.name_en) for card in cards])
    order = {code: place for place, code in enumerate(KINDS)}
    categories = sorted(categories, key=lambda c: order.get(c.code, len(order)))
    return {
        "banks": [
            {"code": bank.code, "name": BANKS.get(bank.code, (bank.name_ar, bank.name_en))}
            for bank in session.scalars(select(Bank).order_by(Bank.name_en))
        ],
        "categories": [
            _short(
                code=category.code,
                name=KINDS.get(category.code, (category.name_ar, category.name_en)),
                # A card with no rule for this category uses its rule for that one.
                wider=CATEGORY_FALLBACK.get(category.code),
            )
            for category in categories
        ],
        "programs": [
            {
                "code": program.code,
                "name": [program.name_ar, program.name_en],
                "unit": program.unit,
                "value": _number(program.value_sar),
                "basis": program.basis,
                "note": [program.note_ar, program.note_en],
                "source": program.source_url,
                "checked_on": program.verified_at,
            }
            for program in session.scalars(select(PointProgram).order_by(PointProgram.id))
        ],
        "cards": [
            _card(card, name, category_codes, rates_day(today)) for card, name in zip(cards, names)
        ],
        "checked_on": max((card.verified_at for card in cards), default=None),
    }


@dataclass(frozen=True)
class Catalog:
    data: dict
    content: bytes  # the same, written as JSON
    tag: str  # changes when the content does
    day: date
    # Only for the pages the server writes:
    ids: dict[tuple[str, str], int]  # (bank code, full English name) -> id
    bank_pages: dict[int, str]  # id -> where the card is on the bank's own site


# The figures of some cards come from a PDF. This is where their bank shows them.
PAGE_INSTEAD_OF_PDF = {
    "RAJHI": "https://www.alrajhibank.com.sa/Personal/Cards/Cashback-Cards",
}


def get_catalog(
    request: Request, session: Session = Depends(get_session), today: date = Depends(get_today)
) -> Catalog:
    """The cards change only with a deployment, which starts a new process, or
    on the day a new rate starts. So the catalog is built once a day and kept."""
    state = request.app.state
    if getattr(state, "catalog", None) is None or state.catalog.day != today:
        data = build_catalog(session, today)
        content = json.dumps(
            data, ensure_ascii=False, separators=(",", ":"), default=str
        ).encode("utf-8")
        rows = session.execute(
            select(Card.id, Card.name_en, Card.source_url, Bank.code, Bank.website_url).join(Card.bank)
        ).all()
        state.catalog = Catalog(
            data,
            content,
            hashlib.sha256(content).hexdigest()[:20],
            today,
            ids={(row.code, row.name_en): row.id for row in rows},
            bank_pages={
                row.id: PAGE_INSTEAD_OF_PDF.get(row.code, row.website_url)
                if ".pdf" in row.source_url.lower() else row.source_url
                for row in rows
            },
        )
    return state.catalog
