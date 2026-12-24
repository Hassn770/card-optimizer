"""Database tables, written as SQLAlchemy models.

Rules that apply to every table:
- Money and percentages are Numeric (exact decimals), never Float.
- Fixed sets of values ("credit"/"mada") are plain strings guarded by a CHECK
  constraint, so the same schema works on SQLite and PostgreSQL.
- Every row that states a fact taken from a bank carries source_url and
  verified_at (see SourcedMixin).
"""

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Parent of all models. Base.metadata knows every table."""


class SourcedMixin:
    """Adds the two columns every bank fact must carry.

    A mixin is a small class whose columns are copied into each model that
    inherits from it, so the two columns are written once, not eight times.
    """

    source_url: Mapped[str] = mapped_column(String(500))
    verified_at: Mapped[date] = mapped_column(Date)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


# Shared column types
Money = Numeric(10, 2)  # up to 99,999,999.99 SAR
Percent = Numeric(5, 2)  # 0.00 to 100.00
# Points are worth fractions of a halala, so what they come to (a rate of
# 0.170068%, a cap of 0.170068 SAR) needs more digits than a bank ever prints.
Rate = Numeric(9, 6)
Cap = Numeric(14, 6)


class Bank(Base):
    __tablename__ = "banks"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)  # e.g. "SNB"
    name_ar: Mapped[str] = mapped_column(String(100))
    name_en: Mapped[str] = mapped_column(String(100))
    website_url: Mapped[str] = mapped_column(String(500))

    cards: Mapped[list["Card"]] = relationship(back_populates="bank")
    offers: Mapped[list["Offer"]] = relationship(back_populates="bank")


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(30), unique=True)  # e.g. "fuel"
    name_ar: Mapped[str] = mapped_column(String(100))
    name_en: Mapped[str] = mapped_column(String(100))


class MccCode(Base):
    __tablename__ = "mcc_codes"

    # A string, not an integer: some codes start with zero ("0742").
    mcc: Mapped[str] = mapped_column(String(4), primary_key=True)
    description: Mapped[str] = mapped_column(String(300))
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"))

    category: Mapped["Category"] = relationship()


class PointProgram(SourcedMixin, Base):
    """A rewards programme and what one of its points is worth in riyals.

    Loaded from data/point_programs.json (see backend/points.py).
    """

    __tablename__ = "point_programs"
    __table_args__ = (
        CheckConstraint("value_sar > 0", name="ck_point_programs_value_positive"),
        CheckConstraint("unit IN ('point', 'mile', 'riyal')", name="ck_point_programs_unit"),
        CheckConstraint(
            "basis IN ('bank', 'partner', 'estimate')", name="ck_point_programs_basis"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name_ar: Mapped[str] = mapped_column(String(100))
    name_en: Mapped[str] = mapped_column(String(100))
    unit: Mapped[str] = mapped_column(String(10))  # "point", "mile" or "riyal"
    value_sar: Mapped[Decimal] = mapped_column(Numeric(12, 8))
    # Who says so: "bank", "partner" or "estimate" (ours).
    basis: Mapped[str] = mapped_column(String(10))
    note_ar: Mapped[str] = mapped_column(String(300))
    note_en: Mapped[str] = mapped_column(String(300))


class Card(SourcedMixin, Base):
    __tablename__ = "cards"
    __table_args__ = (
        CheckConstraint(
            "card_type IN ('credit', 'mada', 'prepaid')", name="ck_cards_card_type"
        ),
        CheckConstraint(
            "total_monthly_cap_sar IS NULL OR total_monthly_cap_sar >= 0",
            name="ck_cards_total_cap_not_negative",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    bank_id: Mapped[int] = mapped_column(ForeignKey("banks.id"))
    name_ar: Mapped[str] = mapped_column(String(150))
    name_en: Mapped[str] = mapped_column(String(150))
    card_type: Mapped[str] = mapped_column(String(10))
    # Cap on the card's total cashback per month. NULL = no card-level cap.
    total_monthly_cap_sar: Mapped[Optional[Decimal]] = mapped_column(Money)
    # [[min monthly spend, cap], ...] as JSON text: a total cap that rises with
    # the month's spending. Null = total_monthly_cap_sar always.
    total_cap_tiers_json: Mapped[Optional[str]] = mapped_column(Text)
    # "points" when the card earns points: its rates are then what the points
    # are worth (points per SAR x the programme's value of a point), so they
    # compare with cashback cards. NULL = cashback.
    reward_type: Mapped[Optional[str]] = mapped_column(String(10))
    # The programme a points card belongs to. NULL for every other card.
    point_program_id: Mapped[Optional[int]] = mapped_column(ForeignKey("point_programs.id"))
    # File name in frontend/img/cards, the bank's own picture of the card.
    # NULL = no official picture; the page draws a plain card instead.
    image: Mapped[Optional[str]] = mapped_column(String(80))

    bank: Mapped["Bank"] = relationship(back_populates="cards")
    point_program: Mapped[Optional["PointProgram"]] = relationship()
    cashback_rules: Mapped[list["CashbackRule"]] = relationship(
        back_populates="card", cascade="all, delete-orphan"
    )
    fees: Mapped[list["CardFee"]] = relationship(
        back_populates="card", cascade="all, delete-orphan"
    )
    spending_limits: Mapped[list["CardSpendingLimit"]] = relationship(
        back_populates="card", cascade="all, delete-orphan"
    )
    exclusions: Mapped[list["CardExclusion"]] = relationship(
        back_populates="card", cascade="all, delete-orphan"
    )
    notes: Mapped[list["CardNote"]] = relationship(
        back_populates="card", cascade="all, delete-orphan"
    )
    offers: Mapped[list["Offer"]] = relationship(
        secondary="offer_cards", back_populates="cards"
    )


class CashbackRule(SourcedMixin, Base):
    """Cashback rate of one card in one category.

    category_id NULL means the card's base rate: it applies to every category
    that has no rule of its own.
    """

    __tablename__ = "cashback_rules"
    __table_args__ = (
        UniqueConstraint("card_id", "category_id", name="uq_cashback_card_category"),
        CheckConstraint(
            "rate_percent >= 0 AND rate_percent <= 100", name="ck_cashback_rate_range"
        ),
        CheckConstraint(
            "monthly_cap_sar IS NULL OR monthly_cap_sar >= 0",
            name="ck_cashback_cap_not_negative",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    card_id: Mapped[int] = mapped_column(ForeignKey("cards.id"))
    category_id: Mapped[Optional[int]] = mapped_column(ForeignKey("categories.id"))
    rate_percent: Mapped[Decimal] = mapped_column(Rate)
    # Cap for this category alone. NULL = no cap on this rule.
    monthly_cap_sar: Mapped[Optional[Decimal]] = mapped_column(Cap)
    # Most cashback one purchase can earn (e.g. 0.25 SAR at fuel stations).
    per_transaction_cap_sar: Mapped[Optional[Decimal]] = mapped_column(Cap)
    # Purchases below this amount do not get this rule's rate.
    min_transaction_sar: Mapped[Optional[Decimal]] = mapped_column(Money)
    # Rules with the same group name share one monthly cap.
    cap_group: Mapped[Optional[str]] = mapped_column(String(40))
    # JSON list of [min monthly spend, rate]: the rate depends on the card's
    # total spending this month. NULL = rate_percent always.
    tiers_json: Mapped[Optional[str]] = mapped_column(Text)
    # JSON list of English merchant names. Set = the rule applies only to them.
    merchants_json: Mapped[Optional[str]] = mapped_column(Text)
    # Points per riyal as the bank states them, on points cards only.
    # rate_percent is worked out from it when the card is loaded.
    points_per_sar: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 4))

    card: Mapped["Card"] = relationship(back_populates="cashback_rules")
    category: Mapped[Optional["Category"]] = relationship()


class CardFee(SourcedMixin, Base):
    __tablename__ = "card_fees"
    __table_args__ = (
        CheckConstraint("unit IN ('SAR', 'percent')", name="ck_card_fees_unit"),
        CheckConstraint("amount >= 0", name="ck_card_fees_amount_not_negative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    card_id: Mapped[int] = mapped_column(ForeignKey("cards.id"))
    fee_type: Mapped[str] = mapped_column(String(50))  # e.g. "annual"
    amount: Mapped[Decimal] = mapped_column(Money)
    unit: Mapped[str] = mapped_column(String(10))

    card: Mapped["Card"] = relationship(back_populates="fees")


class CardSpendingLimit(SourcedMixin, Base):
    __tablename__ = "card_spending_limits"
    __table_args__ = (
        CheckConstraint("amount_sar >= 0", name="ck_card_limits_amount_not_negative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    card_id: Mapped[int] = mapped_column(ForeignKey("cards.id"))
    limit_type: Mapped[str] = mapped_column(String(50))  # e.g. "min_monthly_spend"
    amount_sar: Mapped[Decimal] = mapped_column(Money)

    card: Mapped["Card"] = relationship(back_populates="spending_limits")


class CardExclusion(SourcedMixin, Base):
    """A kind of transaction that earns no cashback on this card.

    It must name an MCC or a category, otherwise the recommendation engine
    could not apply it automatically.
    """

    __tablename__ = "card_exclusions"
    __table_args__ = (
        CheckConstraint(
            "mcc IS NOT NULL OR category_id IS NOT NULL",
            name="ck_card_exclusions_has_target",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    card_id: Mapped[int] = mapped_column(ForeignKey("cards.id"))
    mcc: Mapped[Optional[str]] = mapped_column(ForeignKey("mcc_codes.mcc"))
    category_id: Mapped[Optional[int]] = mapped_column(ForeignKey("categories.id"))
    description_ar: Mapped[str] = mapped_column(String(300))

    card: Mapped["Card"] = relationship(back_populates="exclusions")


class CardNote(Base):
    """A pro or a con. This is our opinion, not a bank fact, so no source."""

    __tablename__ = "card_notes"
    __table_args__ = (
        CheckConstraint("kind IN ('pro', 'con')", name="ck_card_notes_kind"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    card_id: Mapped[int] = mapped_column(ForeignKey("cards.id"))
    kind: Mapped[str] = mapped_column(String(3))
    text_ar: Mapped[str] = mapped_column(String(300))
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    card: Mapped["Card"] = relationship(back_populates="notes")


class Merchant(Base):
    __tablename__ = "merchants"
    __table_args__ = (
        CheckConstraint(
            "classification_source IN ('official', 'estimated', 'confirmed')",
            name="ck_merchants_classification_source",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name_ar: Mapped[str] = mapped_column(String(150))
    name_en: Mapped[str] = mapped_column(String(150))
    # The category the engine uses. Stored here, not derived from the MCC,
    # because user corrections arrive as a category.
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"))
    mcc: Mapped[Optional[str]] = mapped_column(ForeignKey("mcc_codes.mcc"))
    classification_source: Mapped[str] = mapped_column(String(10), default="estimated")

    category: Mapped["Category"] = relationship()
    corrections: Mapped[list["MerchantCorrection"]] = relationship(
        back_populates="merchant", cascade="all, delete-orphan"
    )
    offers: Mapped[list["Offer"]] = relationship(back_populates="merchant")


class MerchantCorrection(Base):
    __tablename__ = "merchant_corrections"
    __table_args__ = (
        # One vote per device per merchant.
        UniqueConstraint("merchant_id", "device_hash", name="uq_correction_per_device"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    merchant_id: Mapped[int] = mapped_column(ForeignKey("merchants.id"))
    reported_category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"))
    device_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utc_now)

    merchant: Mapped["Merchant"] = relationship(back_populates="corrections")
    reported_category: Mapped["Category"] = relationship()


class Offer(SourcedMixin, Base):
    __tablename__ = "offers"
    __table_args__ = (
        CheckConstraint(
            "discount_percent > 0 AND discount_percent <= 100",
            name="ck_offers_discount_range",
        ),
        CheckConstraint("end_date >= start_date", name="ck_offers_dates_in_order"),
        CheckConstraint(
            "max_discount_sar IS NULL OR max_discount_sar >= 0",
            name="ck_offers_max_discount_not_negative",
        ),
        CheckConstraint(
            "min_spend_sar IS NULL OR min_spend_sar >= 0",
            name="ck_offers_min_spend_not_negative",
        ),
        CheckConstraint(
            "status IN ('pending_review', 'approved', 'rejected')",
            name="ck_offers_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    bank_id: Mapped[int] = mapped_column(ForeignKey("banks.id"))
    merchant_id: Mapped[int] = mapped_column(ForeignKey("merchants.id"))
    title_ar: Mapped[str] = mapped_column(String(200))
    discount_percent: Mapped[Decimal] = mapped_column(Percent)
    max_discount_sar: Mapped[Optional[Decimal]] = mapped_column(Money)
    min_spend_sar: Mapped[Optional[Decimal]] = mapped_column(Money)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    promo_code: Mapped[Optional[str]] = mapped_column(String(50))
    stacks_with_cashback: Mapped[bool] = mapped_column(Boolean, default=False)
    # Only "approved" offers may reach the recommendation engine.
    status: Mapped[str] = mapped_column(String(20), default="pending_review")

    bank: Mapped["Bank"] = relationship(back_populates="offers")
    merchant: Mapped["Merchant"] = relationship(back_populates="offers")
    cards: Mapped[list["Card"]] = relationship(
        secondary="offer_cards", back_populates="offers"
    )


class OfferCard(Base):
    """Join table: which cards are eligible for which offer (many-to-many)."""

    __tablename__ = "offer_cards"

    offer_id: Mapped[int] = mapped_column(ForeignKey("offers.id"), primary_key=True)
    card_id: Mapped[int] = mapped_column(ForeignKey("cards.id"), primary_key=True)


class UsageCount(Base):
    """How many times something happened on one day. Nothing else.

    No IP address, no device id, no cookie, no page a person followed: one
    row per (day, event) with a number. Enough to report real totals
    ("how many recommendations were made") without tracking anyone.
    """

    __tablename__ = "usage_counts"
    __table_args__ = (UniqueConstraint("day", "event", name="uq_usage_day_event"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    day: Mapped[date] = mapped_column(Date)
    event: Mapped[str] = mapped_column(String(40))
    count: Mapped[int] = mapped_column(Integer, default=0)
