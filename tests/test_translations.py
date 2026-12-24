"""The notes on the cards, in both languages.

They are written in Arabic in data/cards; data/translations_en.json has each of
them in English. Without its English a note would show in Arabic on the
English page.
"""

import json
import re
from datetime import date

import pytest

from backend.card_facts import has_ended
from backend.database import PROJECT_ROOT
from backend.validate_cards import find_card_files

ENGLISH = json.loads((PROJECT_ROOT / "data/translations_en.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def notes():
    """{the Arabic: the files it is in}"""
    found = {}
    for path in find_card_files([]):
        card = json.loads(path.read_text(encoding="utf-8"))
        texts = card["pros"] + card["cons"] + [e["description_ar"] for e in card["exclusions"]]
        for text in texts:
            found.setdefault(text, []).append(path.name)
    return found


def test_every_note_has_its_english(notes):
    assert {text: files for text, files in notes.items() if not ENGLISH.get(text)} == {}


def test_no_translation_is_left_without_its_note(notes):
    assert set(ENGLISH) - set(notes) == set()


def test_the_english_is_english():
    assert [text for text in ENGLISH.values() if re.search("[\u0600-\u06ff]", text)] == []


def test_visitors_do_not_read_notes_we_wrote_to_ourselves(notes):
    """"Stored as another fee" means nothing to someone choosing a card."""
    ours = re.compile("خز[ّن]|المخزن|سجلنا|سُجّل|مسجّل|يمث[ّل]|ممثلة|المشروع|التقرير")
    assert [text for text in notes if ours.search(text)] == []


def test_numbers_are_the_same_in_both_languages(notes):
    """A figure that changed in only one language would mislead half the visitors."""
    def amounts(text):
        found = {number.replace(",", "") for number in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}
        # Up to 12 one language may use a word: "نقطتان" is "2 points", and
        # 31-12-2026 is written with the name of the month.
        return found - {str(n) for n in range(13)}

    different = {
        arabic: amounts(arabic) ^ amounts(ENGLISH[arabic])
        for arabic in notes if amounts(arabic) != amounts(ENGLISH[arabic])
    }
    assert different == {}


@pytest.mark.parametrize("text, over", [
    ("عرض حتى 31-12-2026: استرداد رسوم الإصدار", True),
    ("كاونتر درجة الأعمال (حتى 31/12/2026)", True),
    ("رسم الإصدار معفى من 1 إلى 31 ديسمبر 2026 فقط", True),
    ("رسوم العمليات الدولية 0% عرضاً من 13 ديسمبر 2026 إلى 13 فبراير 2027", False),
    ("تأمين سفر حتى 90 يوماً", False),
    ("حسب شروط يوليو 2026", False),
])
def test_an_offer_leaves_the_page_when_it_ends(text, over):
    assert has_ended(text, date(2027, 1, 1)) is over
    assert has_ended(text, date(2026, 12, 31)) is False


def test_every_ending_in_the_notes_is_understood(notes):
    """"حتى نهاية ديسمبر 2026" would stay on the page for good."""
    for text in notes:
        if re.search(r"(حتى|إلى)[^،.؛:(]{0,20}20\d\d", text):
            assert has_ended(text, date(2099, 1, 1)), text
