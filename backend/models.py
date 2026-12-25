"""Database tables, written as SQLAlchemy models.

Rules that apply to every table:
- Money and percentages are Numeric (exact decimals), never Float.
- Fixed sets of values ("credit"/"mada") are plain strings guarded by a CHECK
  constraint, so the same schema works on SQLite and PostgreSQL.
- Every row that states a fact taken from a bank carries source_url and
  verified_at (see SourcedMixin).
"""

import json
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
    TypeDecorator,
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


class UtcDateTime(TypeDecorator):
    """A moment in UTC. SQLite forgets the time zone, so it is put back on
    reading; without it, comparing the value with "now" would fail."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_result_value(self, value, dialect):
        if value is not None and value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value


# Shared column types
Money = Numeric(10, 2)  # up to 99,999,999.99 SAR
Percent = Numeric(5, 2)  # 0.00 to 100.00
# Points are worth fractions of a halala, so what they come to (a rate of
# 0.170068%, a cap of 0.170068 SAR) needs more digits than a bank ever prints.
Rate = Numeric(9, 6)
Cap = Numeric(14, 6)

# Banks state most of their percentage fees before this tax, which is charged on
# the fee itself: 2% becomes 2.3%.
WITH_VAT = Decimal("1.15")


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
    # Set when the bank writes that a month's spending above the credit limit
    # earns nothing, as JSON text: {"applies_to": "all" or "local", "source_url",
    # "verified_at"}. NULL = its terms do not say so.
    credit_limit_rule_json: Mapped[Optional[str]] = mapped_column(Text)
    # Set when the owner decides which kind gets which rate, as JSON text:
    # {"rates": [10, 3, 3, 2, 2], "categories": [...], "source_url", "verified_at"}.
    # The cashback rules of those kinds then hold the lowest of the rates.
    choice_json: Mapped[Optional[str]] = mapped_column(Text)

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
    # New rates the bank announced ahead of time, earliest first, as JSON text:
    # [{"from": "2027-01-01", "rate_percent": "1.25", "points_per_sar": "0.25"}].
    changes_json: Mapped[Optional[str]] = mapped_column(Text)

    card: Mapped["Card"] = relationship(back_populates="cashback_rules")
    category: Mapped[Optional["Category"]] = relationship()

    @property
    def changes(self) -> list[tuple[date, Decimal, Optional[Decimal]]]:
        """(first day, rate, points a riyal) of each announced change."""
        return [
            (
                date.fromisoformat(change["from"]),
                Decimal(change["rate_percent"]),
                Decimal(change["points_per_sar"]) if change["points_per_sar"] else None,
            )
            for change in json.loads(self.changes_json or "[]")
        ]

    def rate_on(self, day: date) -> tuple[Decimal, Optional[Decimal]]:
        """(rate, points a riyal) on that day."""
        now = (self.rate_percent, self.points_per_sar)
        for first_day, rate, points in self.changes:
            if first_day <= day:
                now = (rate, points)
        return now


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
    # Percentages only: whether the figure has the 15% VAT in it already. NULL =
    # the bank does not say. Amounts in riyals are always kept with the VAT.
    vat_included: Mapped[Optional[bool]] = mapped_column(Boolean)

    card: Mapped["Card"] = relationship(back_populates="fees")

    @property
    def charged(self) -> Decimal:
        """What the person pays, with the VAT when the bank adds it on top."""
        return self.amount * WITH_VAT if self.vat_included is False else self.amount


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


# ---------------------------------------------------------------------------
# Accounts (backend/accounts.py). The only tables with personal data: an email
# or a mobile number, the cards a person says they own, and the purchases they
# recorded. No password, no card number, no name. Deleting the user row deletes
# the rest with it, in the database itself.
# ---------------------------------------------------------------------------


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("email IS NOT NULL OR phone IS NOT NULL", name="ck_users_has_contact"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[Optional[str]] = mapped_column(String(254), unique=True)
    phone: Mapped[Optional[str]] = mapped_column(String(16), unique=True)  # "+9665XXXXXXXX"
    # Their usual month as JSON text, {category code: riyals}. NULL = not given.
    mix_json: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utc_now)


class LoginCode(Base):
    """One code sent to an email or a phone. Rows are deleted after a day."""

    __tablename__ = "login_codes"

    id: Mapped[int] = mapped_column(primary_key=True)
    # The browser that asked holds the challenge; the code goes to the person.
    # Signing in takes both. Only their fingerprints are kept here.
    challenge_hash: Mapped[str] = mapped_column(String(64), unique=True)
    kind: Mapped[str] = mapped_column(String(5))  # "email" or "phone"
    contact: Mapped[str] = mapped_column(String(254), index=True)
    # Contact + clock minute. Unique, so a hundred requests sent at the same
    # instant still send one message.
    slot: Mapped[str] = mapped_column(String(280), unique=True)
    code_hash: Mapped[Optional[str]] = mapped_column(String(64))
    # Set instead of code_hash when the SMS service makes and checks the code.
    provider_id: Mapped[Optional[str]] = mapped_column(String(100))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime)
    expires_at: Mapped[datetime] = mapped_column(UtcDateTime)
    used_at: Mapped[Optional[datetime]] = mapped_column(UtcDateTime)


class UserSession(Base):
    """One signed-in browser. The cookie holds the token; this row holds only
    its fingerprint, so a leaked database signs nobody in."""

    __tablename__ = "user_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime)
    expires_at: Mapped[datetime] = mapped_column(UtcDateTime)


class UserCard(Base):
    """A card product the user says they own. Never a card number."""

    __tablename__ = "user_cards"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    # CASCADE: a card whose file is removed from data/cards leaves the site,
    # and somebody owning it must not stop that.
    card_id: Mapped[int] = mapped_column(
        ForeignKey("cards.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class Purchase(Base):
    """A purchase the user recorded. Together they are the user's history."""

    __tablename__ = "purchases"
    __table_args__ = (
        CheckConstraint("amount_sar > 0", name="ck_purchases_amount_positive"),
    )

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    # Made by the browser, so sending the same purchase twice records it once.
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    bought_on: Mapped[date] = mapped_column(Date)
    # NULL when the card or the shop has since left the site: the purchase
    # still happened, so the row stays.
    card_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("cards.id", ondelete="SET NULL"), index=True
    )
    merchant_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("merchants.id", ondelete="SET NULL"), index=True
    )
    category_code: Mapped[str] = mapped_column(String(30))
    is_international: Mapped[bool] = mapped_column(Boolean, default=False)
    amount_sar: Mapped[Decimal] = mapped_column(Money)
    # What it paid back. Below zero when a foreign fee took more than that.
    returned_sar: Mapped[Decimal] = mapped_column(Money)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=_utc_now)

    merchant: Mapped[Optional["Merchant"]] = relationship()

    @property
    def shop(self) -> Optional[tuple[str, str]]:
        return (self.merchant.name_ar, self.merchant.name_en) if self.merchant else None
