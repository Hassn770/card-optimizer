"""Merchant search that tolerates Arabic spelling variants, English and typos.

Run from the project root:
    python -m backend.search جرير
    python -m backend.search jareer

How it works, in three steps:

1. Normalize. The query and every merchant name are reduced to one plain form
   (see normalize), so differences that do not matter to a human stop
   mattering to the computer.

2. Score. Each merchant gets a score from 0 to 100 against the query:
     100  the query equals the whole name or one of its words
      90  a word of the name starts with the query (for live suggestions:
          "jar" should already find Jarir), or every word of the name is in
          the query ("dunkin donuts" finds Dunkin)
     else a similarity score from rapidfuzz, taken against the whole name
          and against each word, keeping the best.
   The similarity counts edits: how many single-letter changes (insert,
   delete, replace, or swap two neighbours) turn one text into the other.
       similarity = 100 * (1 - edits / length of the longer text)
   "jareer" -> "jarir" needs 2 edits (replace e with i, delete e) and the
   longer word has 6 letters, so 100 * (1 - 2/6) = 66.7.
   Two English words with the same consonants ("jareer", "jarir" -> "jrr")
   score 85, because English spellings of Arabic names differ in vowels.
   Words shorter than 4 letters are never fuzzy-matched: one edit in a
   3-letter word is a different word ("بنك" is not "بن").

3. Filter and rank. Merchants scoring below MATCH_THRESHOLD are dropped, the
   rest are returned best first.

search_merchants is a pure function: the merchant list is passed in, so it
can be tested without a database.
"""

import re
import sys
import unicodedata
from dataclasses import dataclass
from typing import Iterable, Protocol

from rapidfuzz.distance import OSA

# Chosen by experiment on the 50 merchants, not by feeling. Out of 64 honest
# queries the weakest correct match scored 77.8 ("carfour"). Out of 23
# unrelated queries the strongest wrong match scored 60 ("data"), apart from
# one-letter-off real words such as "moon" for Noon (75), which no threshold
# can tell from a typo. 70 sits in the gap between the two groups.
MATCH_THRESHOLD = 70
PREFIX_SCORE = 90
MIN_PREFIX_LENGTH = 2
MIN_FUZZY_LENGTH = 4
SAME_CONSONANTS_SCORE = 85
_VOWELS = re.compile("[aeiouy]")

# Arabic diacritics (tashkeel), the superscript alef, and the tatweel "ـ".
_DIACRITICS = re.compile("[ً-ٰٟـ]")
_NOT_LETTER_OR_DIGIT = re.compile(r"[^\w\s]|_")
_LETTER_MAP = str.maketrans(
    {
        "أ": "ا",
        "إ": "ا",
        "آ": "ا",
        "ٱ": "ا",
        "ة": "ه",
        "ى": "ي",
        "ؤ": "و",
        "ئ": "ي",
    }
)


def normalize(text: str) -> str:
    """Reduce text to a plain form for comparison.

    - Arabic: remove diacritics and tatweel, unify alef forms (أ إ آ -> ا),
      taa marbuta (ة -> ه), alef maqsura (ى -> ي), and drop the article "ال"
      from the start of words, because people type "الدريس" and "دريس" alike.
    - English: lowercase, and strip accents.
    - Both: punctuation removed, spaces collapsed.
    """
    text = unicodedata.normalize("NFKC", text).lower()
    text = _DIACRITICS.sub("", text)
    text = text.translate(_LETTER_MAP)
    # Strip accents from Latin letters ("café" -> "cafe").
    text = "".join(
        ch for ch in unicodedata.normalize("NFD", text) if not unicodedata.combining(ch)
    )
    text = text.replace("'", "").replace("’", "")  # "McDonald's" -> "mcdonalds"
    text = _NOT_LETTER_OR_DIGIT.sub(" ", text)
    words = [_strip_article(word) for word in text.split()]
    return " ".join(words)


def _strip_article(word: str) -> str:
    """ "الدريس" -> "دريس". Kept if the rest would be too short to mean anything."""
    if word.startswith("ال") and len(word) >= 5:
        return word[2:]
    return word


def score_name(query: str, name: str) -> float:
    """Score one normalized name against a normalized query, 0 to 100."""
    if not query or not name:
        return 0.0
    words = name.split()
    if query == name or query in words:
        return 100.0
    if len(query) >= MIN_PREFIX_LENGTH and (
        name.startswith(query) or any(word.startswith(query) for word in words)
    ):
        return float(PREFIX_SCORE)

    query_words = query.split()
    if len(query_words) > 1 and all(word in query_words for word in words):
        return float(PREFIX_SCORE)

    # Compare word by word, so that "jareer" can match the "jarir" in
    # "jarir bookstore". Each query word takes its best-matching name word,
    # and the query's score is the average: every typed word has to find a
    # partner, so "pizza hut" does not match "maestro pizza" on "pizza" alone.
    word_scores = [
        max(_word_similarity(query_word, word) for word in words)
        for query_word in query_words
    ]
    by_words = sum(word_scores) / len(word_scores)
    return max(_similarity(query, name), by_words)


def _word_similarity(a: str, b: str) -> float:
    if a == b:
        return 100.0
    if _same_consonants(a, b):
        return float(SAME_CONSONANTS_SCORE)
    return _similarity(a, b)


def _same_consonants(a: str, b: str) -> bool:
    """True when two Latin words differ only in their vowels.

    Arabic names have no single English spelling, and the spellings differ
    almost only in vowels: jarir / jareer, othaim / othaym. Dropping the
    vowels leaves "jrr" for both. Needs at least 3 consonants, otherwise
    short words like "nike" and "nuke" would count as the same.
    """
    if not (a.isascii() and b.isascii()):
        return False
    skeleton_a = _VOWELS.sub("", a)
    skeleton_b = _VOWELS.sub("", b)
    return len(skeleton_a) >= 3 and skeleton_a == skeleton_b


def _similarity(a: str, b: str) -> float:
    """0 to 100. Zero when either text is too short to fuzzy-match safely."""
    if len(a) < MIN_FUZZY_LENGTH or len(b) < MIN_FUZZY_LENGTH:
        return 0.0
    return OSA.normalized_similarity(a, b) * 100


class HasNames(Protocol):
    """Anything with these two attributes can be searched (e.g. a Merchant)."""

    name_ar: str
    name_en: str


@dataclass
class SearchResult:
    merchant: HasNames
    score: float


def search_merchants(
    query: str,
    merchants: Iterable[HasNames],
    limit: int = 5,
    threshold: float = MATCH_THRESHOLD,
) -> list[SearchResult]:
    """Return the merchants that match the query, best first."""
    normalized_query = normalize(query)
    if not normalized_query:
        return []

    results = []
    for merchant in merchants:
        score = max(
            score_name(normalized_query, normalize(merchant.name_ar)),
            score_name(normalized_query, normalize(merchant.name_en)),
        )
        if score >= threshold:
            results.append(SearchResult(merchant=merchant, score=score))

    # Best score first; equal scores are ordered by name so the result is
    # always the same for the same input.
    results.sort(key=lambda result: (-result.score, result.merchant.name_en.lower()))
    return results[:limit]


def main() -> int:
    from sqlalchemy import select
    from sqlalchemy.orm import joinedload

    from backend.database import SessionLocal
    from backend.models import Merchant

    if len(sys.argv) < 2:
        print("Usage: python -m backend.search <merchant name>")
        return 1
    sys.stdout.reconfigure(encoding="utf-8")
    query = " ".join(sys.argv[1:])

    with SessionLocal() as session:
        merchants = session.scalars(
            select(Merchant).options(joinedload(Merchant.category))
        ).all()
        results = search_merchants(query, merchants)
        if not results:
            print(f'No merchant matches "{query}"')
            return 0
        for result in results:
            merchant = result.merchant
            print(
                f"{result.score:5.1f}  {merchant.name_en} / {merchant.name_ar}  "
                f"[{merchant.category.code}, MCC {merchant.mcc}, "
                f"{merchant.classification_source}]"
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
