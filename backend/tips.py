"""Notes about the cards that their banks do not make clear: data/tips.json.

How to use a card well, or what to watch out for, in our own words. They come
from what card holders write on X. The page shows the note alone, so a note
that we could not confirm says so in its own words. The file keeps the post
that each one comes from, for whoever checks it again.
"""

import json
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from typing import Optional

from backend.database import PROJECT_ROOT

TIPS_PATH = PROJECT_ROOT / "data" / "tips.json"

# Instead of a list of cards: the note is for every card of this type.
ANY_CREDIT_CARD = "credit"


@dataclass(frozen=True)
class Tip:
    text: tuple[str, str]  # Arabic, English
    until: Optional[date]  # the last day it is true, when that is known


def read_file() -> list[dict]:
    return json.loads(TIPS_PATH.read_text(encoding="utf-8"))["tips"]


@lru_cache(maxsize=1)
def _all_tips() -> dict[object, list[Tip]]:
    """The notes of each card, by its bank and English name, which is how the
    database knows it, and under "credit" those for any credit card."""
    found: dict[object, list[Tip]] = {}
    for row in read_file():
        tip = Tip(
            text=tuple(row["text"]),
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
    """The notes for this card, and those for any card of its type."""
    tips = _all_tips()
    own, general = tips.get((bank, name_en), []), tips.get(card_type, [])
    return tuple([tip for tip in some if not tip.until or tip.until >= today] for some in (own, general))
