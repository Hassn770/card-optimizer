"""The offers: what banks give to people who take a card, and the discounts
shops give when you pay with one.

They are written by hand in data/offers.json. Each one holds the bank's own
page it was read on, the day of the reading and the day it ends, so an offer
that has ended leaves the site by itself. The offers that a person approved on
the admin page (the Offer table) stand among them.

Every sentence is a pair: (Arabic, English).
"""

import json
from dataclasses import dataclass, replace
from datetime import date
from functools import lru_cache
from typing import Any, Iterable, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from backend.database import PROJECT_ROOT
from backend.models import Merchant, Offer
from backend.names import slug
from backend.wording import number

FILE = PROJECT_ROOT / "data" / "offers.json"

Words = tuple[str, str]

# The parts of the list of shops, in the order the page shows them, each with
# the kind of spending whose drawing it borrows.
TOPICS = {
    "food": (("مطاعم وكافيهات", "Food and coffee"), "dining"),
    "shopping": (("تسوق", "Shopping"), "online_shopping"),
    "travel": (("سفر وفنادق", "Travel and hotels"), "travel"),
    "fun": (("ترفيه", "Going out"), "entertainment"),
    "services": (("صحة وخدمات", "Health and services"), "pharmacy"),
}

# Where an offer from the admin page belongs, by its shop's category. Every
# category that is not here is a service.
TOPIC_OF = {
    "groceries": "food", "dining": "food", "food_delivery": "food",
    "fashion": "shopping", "electronics": "shopping", "online_shopping": "shopping",
    "travel": "travel", "ride_hailing": "travel", "public_transport": "travel",
    "entertainment": "fun", "gaming": "fun",
}


@dataclass(frozen=True)
class CardOffer:
    """Something the bank gives with the card itself: no yearly fee, points."""

    bank: str
    cards: tuple[str, ...]  # their English names, as in data/cards
    deal: Words
    text: tuple[Words, ...]
    end: date
    source_url: str
    verified_at: date
    start: Optional[date] = None  # None: the bank does not say
    watch: Optional[Words] = None  # what to ask about before taking it


@dataclass(frozen=True)
class ShopOffer:
    """What one bank's cards get in a shop."""

    bank: str
    deal: Words
    cards: Words
    text: Words
    end: date
    source_url: str
    verified_at: date
    start: Optional[date] = None
    code: Optional[str] = None
    wallets: Optional[bool] = None  # does Apple Pay count? None: the bank does not say


@dataclass(frozen=True)
class Shop:
    name: Words
    topic: str
    offers: tuple[ShopOffer, ...]

    @property
    def id(self) -> str:
        """Its place on the page: /offers#costa-coffee"""
        return slug(self.name[1])


@dataclass(frozen=True)
class Offers:
    """The offers of one day, the newest first."""

    cards: tuple[CardOffer, ...] = ()
    shops: tuple[Shop, ...] = ()

    def __bool__(self) -> bool:
        return bool(self.cards or self.shops)

    @property
    def topics(self) -> list[tuple[str, Words, str, list[Shop]]]:
        """(code, name, drawing, shops) of every part that has a shop."""
        parts = [
            (code, name, drawing, [shop for shop in self.shops if shop.topic == code])
            for code, (name, drawing) in TOPICS.items()
        ]
        return [part for part in parts if part[3]]

    @property
    def banks(self) -> set[str]:
        return {offer.bank for offer in self._all()}

    @property
    def checked_on(self) -> Optional[date]:
        """Every one of them was read on its bank's page that day or later."""
        return min((offer.verified_at for offer in self._all()), default=None)

    def _all(self) -> Iterable[CardOffer | ShopOffer]:
        yield from self.cards
        for shop in self.shops:
            yield from shop.offers


# ---------------------------------------------------------------------------
# The file
# ---------------------------------------------------------------------------


def _fixed(key: str, value: Any) -> Any:
    """Dates as dates and lists as tuples: what is kept in memory is shared by
    every request, so nothing in it may change."""
    if key in ("start", "end", "verified_at"):
        return date.fromisoformat(value)
    return tuple(_fixed("", item) for item in value) if isinstance(value, list) else value


def _made(kind: type, row: dict) -> Any:
    return kind(**{key: _fixed(key, value) for key, value in row.items()})


@lru_cache(maxsize=1)
def read_file() -> dict:
    """Everything in the file, with the offers that have ended."""
    data = json.loads(FILE.read_text(encoding="utf-8"))
    return {
        "cards": tuple(_made(CardOffer, row) for row in data["cards"]),
        "shops": tuple(
            Shop(tuple(row["shop"]), row["kind"], tuple(_made(ShopOffer, o) for o in row["offers"]))
            for row in data["shops"]
        ),
        "lists": data["lists"],  # each bank's own list of all its offers
    }


# ---------------------------------------------------------------------------
# The admin page
# ---------------------------------------------------------------------------


def _from_database(offer: Offer) -> ShopOffer:
    percent = number(offer.discount_percent)
    ar, en = [offer.title_ar.rstrip(". ") + "."], []
    if offer.max_discount_sar is not None:
        ar.append(f"الخصم بحد أقصى {number(offer.max_discount_sar)} ريال.")
        en.append(f"At most {number(offer.max_discount_sar)} riyals off.")
    if offer.min_spend_sar is not None:
        ar.append(f"للمشتريات من {number(offer.min_spend_sar)} ريال فأكثر.")
        en.append(f"On purchases of {number(offer.min_spend_sar)} riyals or more.")
    if offer.stacks_with_cashback:
        ar.append("يُضاف إلى كاش باك البطاقة.")
        en.append("It comes on top of the card's own cashback.")
    else:
        ar.append("بدلاً من كاش باك البطاقة.")
        en.append("It replaces the card's own cashback.")
    return ShopOffer(
        bank=offer.bank.code,
        deal=(f"خصم {percent}%", f"{percent}% off"),
        cards=("، ".join(card.name_ar for card in offer.cards),
               ", ".join(card.name_en for card in offer.cards)),
        text=(" ".join(ar), " ".join(en)),
        code=offer.promo_code,
        start=offer.start_date,
        end=offer.end_date,
        source_url=offer.source_url,
        verified_at=offer.verified_at,
    )


def _approved(session: Session, today: date) -> list[Shop]:
    rows = session.scalars(
        select(Offer)
        .where(Offer.status == "approved", Offer.start_date <= today, Offer.end_date >= today)
        .options(
            selectinload(Offer.cards),
            selectinload(Offer.bank),
            selectinload(Offer.merchant).selectinload(Merchant.category),
        )
        .order_by(Offer.id)
    )
    return [
        Shop((row.merchant.name_ar, row.merchant.name_en),
             TOPIC_OF.get(row.merchant.category.code, "services"), (_from_database(row),))
        for row in rows
    ]


# ---------------------------------------------------------------------------
# Today's offers
# ---------------------------------------------------------------------------


def is_running(offer: CardOffer | ShopOffer, today: date) -> bool:
    return offer.end >= today and (offer.start is None or offer.start <= today)


def _started(offers: Iterable[CardOffer | ShopOffer]) -> date:
    return max(offer.start or date.min for offer in offers)


def current_offers(session: Session, today: date) -> Offers:
    file = read_file()
    shops: dict[str, Shop] = {}  # one entry for each shop, whoever wrote its offers
    for shop in (*file["shops"], *_approved(session, today)):
        running = tuple(offer for offer in shop.offers if is_running(offer, today))
        if not running:
            continue
        known = shops.get(shop.id)
        shops[shop.id] = (
            replace(known, offers=known.offers + running) if known else replace(shop, offers=running)
        )
    cards = [offer for offer in file["cards"] if is_running(offer, today)]
    return Offers(
        cards=tuple(sorted(cards, key=lambda offer: _started([offer]), reverse=True)),
        shops=tuple(sorted(shops.values(), key=lambda shop: _started(shop.offers), reverse=True)),
    )
