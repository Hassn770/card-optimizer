"""The notes that a bank does not make clear: data/tips.json and the card pages."""

import json
import re
from datetime import date, datetime, timedelta, timezone
from html import unescape

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend import tips
from backend.main import app, get_today
from backend.models import Card
from backend.validate_cards import find_card_files

NOTES = tips.read_file()
CARDS = {path.stem: json.loads(path.read_text(encoding="utf-8"))["card"] for path in find_card_files([])}


@pytest.fixture(scope="module")
def ids(real_database):
    """{the name of the file: the number of the card}"""
    with Session(real_database) as session:
        numbers = {(card.bank.code, card.name_en): card.id for card in session.scalars(select(Card))}
    return {stem: numbers[tips._key(stem)] for stem in CARDS}


def written_on(post):
    """The number of a post on X holds the moment it was written, in
    milliseconds since 4 November 2010."""
    moment = (int(post.rsplit("/", 1)[1]) >> 22) + 1288834974657
    return datetime.fromtimestamp(moment / 1000, timezone(timedelta(hours=3))).date()


# --------------------------------------------------------------- the file


def test_every_note_names_its_cards_and_keeps_its_post():
    for note in NOTES:
        assert re.fullmatch(r"https://x\.com/\w+/status/\d+", note["post"]), note["text"][0]
        assert note.get("check_url", "https://").startswith("https://")  # who else says so
        if note["cards"] != tips.ANY_CREDIT_CARD:
            assert note["cards"] and len(set(note["cards"])) == len(note["cards"]), note["text"][0]
            assert set(note["cards"]) <= set(CARDS), note["text"][0]


def test_a_note_was_checked_after_its_post():
    assert written_on("https://x.com/credit_cards_sa/status/2086454299593265235") == date(2026, 8, 9)
    for note in NOTES:
        checked_on = date.fromisoformat(note["checked_on"])
        assert date(2024, 1, 1) < written_on(note["post"]) <= checked_on
        assert date.fromisoformat(note.get("until", "2099-01-01")) >= checked_on


def test_both_languages_say_the_same_numbers():
    def amounts(text):
        # Up to 12 one language may use a word: "شهر واحد" is "1 month".
        found = {n.replace(",", "") for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}
        return found - {str(n) for n in range(13)}

    for note in NOTES:
        arabic, english = note["text"]
        assert amounts(arabic) == amounts(english), arabic
        assert not re.search("[\u0600-\u06ff]", english), english
        assert not re.search("[\u2013\u2014]", arabic + english), arabic


# --------------------------------------------------------------- the pages


@pytest.fixture
def page(site, ids):
    """A card's page, by the name of its file. Percentages stand in a <bdi> of
    their own, which would cut the sentences in two."""
    def read(stem, lang=""):
        answer = site.get(f"{lang}/card/{ids[stem]}", follow_redirects=True)
        assert answer.status_code == 200
        return re.sub(r"</?bdi[^>]*>", "", unescape(answer.text))

    return read


def test_every_note_is_on_the_page_of_its_cards_and_on_no_other(page):
    for stem, card in CARDS.items():
        def is_for_it(note):
            return (note["cards"] == card["card_type"]
                    or note["cards"] != tips.ANY_CREDIT_CARD and stem in note["cards"])

        for place, lang in enumerate(("", "/en")):
            text = page(stem, lang)
            shown = {note["text"][place] for note in NOTES if note["text"][place] in text}
            assert shown == {note["text"][place] for note in NOTES if is_for_it(note)}, (stem, lang)


def test_a_page_shows_a_note_without_where_it_came_from(page):
    accounts = {note["post"].split("/")[3] for note in NOTES}
    for stem in CARDS:
        text = page(stem)
        assert "x.com/" not in text, stem
        assert not [account for account in accounts if account in text], stem


def test_a_note_leaves_the_page_after_its_last_day(page):
    ending = next(note for note in NOTES if note.get("until") == "2026-12-31")

    def is_there(day):
        app.dependency_overrides[get_today] = lambda: day
        return ending["text"][1] in page(ending["cards"][0], "/en")

    assert is_there(date(2026, 12, 31))
    assert not is_there(date(2027, 1, 1))
