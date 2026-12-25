"""What the card accounts on X say about the cards: data/tips.json.

A tip is something the bank does not say clearly: how to use the card well, or
what to watch out for. Each one is in our own words and links to the post it
comes from, so it is clear who says it. Where the bank or the central bank
says the same, it links to that too.
"""

import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from typing import Optional

from backend.database import PROJECT_ROOT

TIPS_PATH = PROJECT_ROOT / "data" / "tips.json"

RIYADH = timezone(timedelta(hours=3))

# Instead of a list of cards: the tip is for every card of this type.
ANY_CREDIT_CARD = "credit"

# Under a tip that nobody but its author confirms.
THEIR_WORD = ("هذا كلام صاحب الحساب وليس كلام البنك", "This is what the account says, not the bank")


@dataclass(frozen=True)
class Tip:
    text: tuple[str, str]  # Arabic, English
    name: str  # of the account, in Arabic
    post: str
    check: tuple[str, str]  # what else says so
    check_url: Optional[str]
    until: Optional[date]  # the last day it is true, when that is known

    @property
    def handle(self) -> str:
        return _handle(self.post)

    @property
    def posted_on(self) -> date:
        """The number of a post on X holds the moment it was written, in
        milliseconds since 4 November 2010."""
        moment = (int(self.post.rsplit("/", 1)[1]) >> 22) + 1288834974657
        return datetime.fromtimestamp(moment / 1000, RIYADH).date()


def _handle(post: str) -> str:
    """https://x.com/mg_cvv/status/2030083122768052594: mg_cvv"""
    return post.split("/")[3]


def read_file() -> dict:
    return json.loads(TIPS_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _all_tips() -> dict[object, list[Tip]]:
    """The tips of each card, by its bank and English name, which is how the
    database knows it, and under "credit" those for any credit card."""
    file = read_file()
    found: dict[object, list[Tip]] = {}
    for row in file["tips"]:
        handle = _handle(row["post"])
        tip = Tip(
            text=tuple(row["text"]),
            name=file["people"][handle],
            post=row["post"],
            check=tuple(row.get("check", THEIR_WORD)),
            check_url=row.get("check_url"),
            until=date.fromisoformat(row["until"]) if "until" in row else None,
        )
        keys = [ANY_CREDIT_CARD] if row["cards"] == ANY_CREDIT_CARD else map(_key, row["cards"])
        for key in keys:
            found.setdefault(key, []).append(tip)
    return found


@lru_cache(maxsize=None)
def _key(file_name: str) -> tuple[str, str]:
    path = PROJECT_ROOT / "data" / "cards" / f"{file_name}.json"
    file = json.loads(path.read_text(encoding="utf-8"))
    return file["bank"]["code"], file["card"]["name_en"]


def tips_for(bank: str, name_en: str, card_type: str, today: date) -> tuple[list[Tip], list[Tip]]:
    """The tips for this card, and those for any card of its type."""
    tips = _all_tips()
    own, general = tips.get((bank, name_en), []), tips.get(card_type, [])
    return tuple([tip for tip in some if not tip.until or tip.until >= today] for some in (own, general))
