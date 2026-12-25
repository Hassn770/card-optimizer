"""The tips of the card accounts on X: data/tips.json and the card pages."""

import json
import re
from datetime import date
from html import unescape

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend import tips
from backend.main import app, get_today
from backend.models import Card
from backend.validate_cards import find_card_files

FILE = tips.read_file()
CARDS = {path.stem: json.loads(path.read_text(encoding="utf-8"))["card"] for path in find_card_files([])}


@pytest.fixture(scope="module")
def ids(real_database):
    """{the name of the file: the number of the card}"""
    with Session(real_database) as session:
        numbers = {(card.bank.code, card.name_en): card.id for card in session.scalars(select(Card))}
    return {stem: numbers[tips._key(stem)] for stem in CARDS}


def written_on(post):
    return tips.Tip(("", ""), "", post, ("", ""), None, None).posted_on


def texts():
    """Every sentence in the file, in Arabic and English."""
    for tip in FILE["tips"]:
        yield tip["text"]
        if "check" in tip:
            yield tip["check"]


# --------------------------------------------------------------- the file


def test_every_tip_names_its_cards_and_who_said_it():
    said = set()
    for tip in FILE["tips"]:
        said.add(re.fullmatch(r"https://x\.com/(\w+)/status/\d+", tip["post"])[1])
        if tip["cards"] != tips.ANY_CREDIT_CARD:
            assert tip["cards"] and len(set(tip["cards"])) == len(tip["cards"]), tip["text"][0]
            assert set(tip["cards"]) <= set(CARDS), tip["text"][0]
    assert said == set(FILE["people"])  # nobody without a name, no name without a tip


def test_a_tip_was_checked_after_it_was_written():
    for tip in FILE["tips"]:
        checked_on = date.fromisoformat(tip["checked_on"])
        assert date(2024, 1, 1) < written_on(tip["post"]) <= checked_on
        assert date.fromisoformat(tip.get("until", "2099-01-01")) >= checked_on


def test_what_else_says_so_has_a_link():
    for tip in FILE["tips"]:
        assert ("check_url" in tip) <= ("check" in tip), tip["text"][0]
        assert tip.get("check_url", "https://").startswith("https://")


def test_both_languages_say_the_same_numbers():
    def amounts(text):
        # Up to 12 one language may use a word: "شهر واحد" is "1 month".
        found = {n.replace(",", "") for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}
        return found - {str(n) for n in range(13)}

    for arabic, english in texts():
        assert amounts(arabic) == amounts(english), arabic
        assert not re.search("[\u0600-\u06ff]", english), english
        assert not re.search("[\u2013\u2014]", arabic + english), arabic


def test_the_day_of_a_post_is_in_its_number():
    assert written_on("https://x.com/credit_cards_sa/status/2086454299593265235") == date(2026, 8, 9)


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


def test_every_tip_is_on_the_page_of_its_cards_and_on_no_other(page):
    link = re.compile(r'href="(https://x\.com/\w+/status/\d+)"')
    for stem, card in CARDS.items():
        expected = [tip for tip in FILE["tips"]
                    if tip["cards"] == card["card_type"]
                    or tip["cards"] != tips.ANY_CREDIT_CARD and stem in tip["cards"]]
        links = sorted(url for tip in expected for url in (tip["post"], tip.get("check_url", ""))
                       if "/status/" in url)
        for place, lang in enumerate(("", "/en")):
            text = page(stem, lang)
            assert [tip for tip in expected if tip["text"][place] not in text] == [], (stem, lang)
            assert sorted(link.findall(text)) == links, (stem, lang)


def test_a_tip_that_only_its_author_says_is_marked(page):
    alone = next(tip for tip in FILE["tips"]
                 if "check" not in tip and tip["cards"] != tips.ANY_CREDIT_CARD)
    for lang, words in zip(("", "/en"), tips.THEIR_WORD):
        assert words in page(alone["cards"][0], lang)


def test_a_tip_leaves_the_page_after_its_last_day(page):
    ending = next(tip for tip in FILE["tips"] if tip.get("until") == "2026-12-31")

    def is_there(day):
        app.dependency_overrides[get_today] = lambda: day
        return ending["text"][1] in page(ending["cards"][0], "/en")

    assert is_there(date(2026, 12, 31))
    assert not is_there(date(2027, 1, 1))
