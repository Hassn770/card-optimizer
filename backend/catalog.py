"""Every card in one small file, for the pages that compare them.

Comparing 152 cards while a slider moves has to be instant, so the pages do it
in the browser (frontend/js/engine.js). This is what they need for it: the
rates, caps, fees and names, without the sources and notes, which only a
card's own page shows (GET /api/cards/{id}).

A value that is missing means "none" or "not known"; what each one means is
written next to it below. Names are [Arabic, English].
"""

import json
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from backend.models import Bank, Card, CardFee, CashbackRule, Category, PointProgram
from backend.recommend import CATEGORY_FALLBACK


def _number(value: Optional[Decimal]) -> Optional[float]:
    return None if value is None else float(value)


def _short(**values: Any) -> dict:
    """Leave out what is empty: most cards have no caps, tiers or exclusions."""
    return {key: value for key, value in values.items() if value is not None and value != []}


def _tiers(text: Optional[str]) -> list:
    return [[_number(Decimal(value)) for value in tier] for tier in json.loads(text or "[]")]


def _rule(rule: CashbackRule) -> dict:
    return _short(
        category=rule.category.code if rule.category else None,  # missing: every category
        rate=_number(rule.rate_percent),
        points=_number(rule.points_per_sar),  # per riyal, on points cards
        cap=_number(rule.monthly_cap_sar),
        purchase_cap=_number(rule.per_transaction_cap_sar),
        min_purchase=_number(rule.min_transaction_sar),
        group=rule.cap_group,  # rules of one group share one cap
        tiers=_tiers(rule.tiers_json),  # [from this much a month, rate, cap if it has its own]
        shops=json.loads(rule.merchants_json or "[]"),  # only in these shops
    )


def _fee(fees: list[CardFee], fee_type: str, unit: str) -> Optional[float]:
    amounts = [fee.amount for fee in fees if fee.fee_type == fee_type and fee.unit == unit]
    return _number(sum(amounts, Decimal("0"))) if amounts else None


def _card(card: Card, category_codes: dict[int, str]) -> dict:
    minimums = [
        limit.amount_sar for limit in card.spending_limits
        if limit.limit_type == "min_monthly_spend"
    ]
    return _short(
        id=card.id,
        bank=card.bank.code,
        name=[card.name_ar, card.name_en],
        type=card.card_type,
        reward=card.reward_type or "cashback",
        program=card.point_program.code if card.point_program else None,
        image=card.image,
        fee=_fee(card.fees, "annual", "SAR"),  # a year; missing: the bank does not say
        abroad_fee=_fee(card.fees, "foreign_transaction", "percent"),  # missing: not known
        min_month=_number(max(minimums, default=None)),  # pays nothing below this
        cap=_number(card.total_monthly_cap_sar),
        cap_tiers=_tiers(card.total_cap_tiers_json),  # [from this much a month, cap]
        excluded=sorted(
            {category_codes[e.category_id] for e in card.exclusions if e.category_id}
        ),
        rules=[_rule(rule) for rule in sorted(card.cashback_rules, key=lambda r: r.id)],
    )


def build_catalog(session: Session) -> dict:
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
    return {
        "banks": [
            {"code": bank.code, "name": [bank.name_ar, bank.name_en]}
            for bank in session.scalars(select(Bank).order_by(Bank.name_en))
        ],
        "categories": [
            _short(
                code=category.code,
                name=[category.name_ar, category.name_en],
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
            }
            for program in session.scalars(select(PointProgram).order_by(PointProgram.id))
        ],
        "cards": [_card(card, category_codes) for card in cards],
        "checked_on": max((card.verified_at for card in cards), default=None),
    }


def catalog_bytes(session: Session) -> bytes:
    text = json.dumps(
        build_catalog(session), ensure_ascii=False, separators=(",", ":"), default=str
    )
    return text.encode("utf-8")
