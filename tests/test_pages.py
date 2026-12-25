"""The pages: every address opens in both languages, with what it promises.

They run on the real cards, because what breaks a page is a real card: a fee
the bank never published, a limit that three kinds share, a picture that
stands upright.
"""

import json
import re
import xml.etree.ElementTree as ET
from datetime import date
from html import unescape

import pytest

import backend.pages as pages
from backend.catalog import PICTURES
from backend.database import PROJECT_ROOT
from backend.main import PAGE_EVENTS, app, get_today
from backend.names import BANK_LOGOS, BANKS, KINDS, SHOPS, short_card_names

PATHS = ["/", "/get-card", "/offers", "/compare", "/pay", "/my-cards", "/account", "/cards",
         "/points", "/about", "/privacy"]
FRONTEND = PROJECT_ROOT / "frontend"
SOURCES = sorted([
    *(PROJECT_ROOT / "templates").glob("*.html"), *FRONTEND.glob("*.html"),
    *FRONTEND.glob("js/*.js"), *FRONTEND.glob("css/*.css"),
])


def words(html):
    """What a person reads on a page: no tags, scripts or repeated spaces."""
    html = re.sub(r"<(script|style)\b.*?</\1>", " ", html, flags=re.S)
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", html))).strip()


# ------------------------------------------------------------- every page


@pytest.mark.parametrize("path", PATHS)
def test_a_page_opens_in_arabic_and_in_english(site, path):
    arabic, english = site.get(path), site.get("/en" + path)

    assert (arabic.status_code, english.status_code) == (200, 200)
    assert '<html lang="ar" dir="rtl"' in arabic.text
    assert '<html lang="en" dir="ltr"' in english.text
    for page in (arabic.text, english.text):
        assert page.count("<h1") == 1
        assert f'hreflang="ar" href="{pages.SITE_URL}{path}"' in page
        assert f'hreflang="en" href="{pages.SITE_URL}/en{path}"' in page
        [name] = re.findall(r'data-page="([^"]*)"', page)
        assert name in PAGE_EVENTS  # else its visits are not counted
    # Links stay in the language of the page.
    assert not re.findall(r'<a (?![^>]*hreflang)[^>]*href="/(?!en/)[^"]*"', english.text)


def test_the_scripts_ask_only_for_what_the_server_has():
    known = {re.sub(r"\{\w+\}", "x", path) for path in app.openapi()["paths"]}
    asked = set()
    for script in FRONTEND.glob("js/*.js"):
        text = re.sub(r"\$\{[^}]*\}", "x", script.read_text(encoding="utf-8"))
        asked |= set(re.findall(r'["`](/api/[^"`?]+)', text))
        if script.name == "admin.js":  # its ask() puts /api/ in front
            asked |= {"/api/" + path for path in re.findall(r'ask\(["`]([^"`?]+)', text)}
    assert len(asked) > 15
    assert {path + "x" if path.endswith("/") else path for path in asked} <= known


# Words of one dialect. The site is written in simple standard Arabic, which
# everyone in the country reads without effort.
DIALECT = re.compile(
    r"(?<![\u0621-\u0652])[وف]?(?:اللي|وش|ليش|وين|مو|بس|لين|الحين|عشان|شي|شوي|هذي|هال\w+|ما فيه|ما فيها|"
    r"مثل ما|قبل ما|تلقى|يطلع|تطلع|شوف|تشوف|تبي|تسوي|تسوى|ياخذ|تاخذ|برا|بكرة|[تي]رجّع)(?![\u0621-\u0652])"
)


def test_the_site_speaks_plainly():
    """What the site itself says: not the notes about each card in data/cards."""
    written = [file for file in SOURCES if file.name not in ("admin.html", "admin.js")]
    written += [PROJECT_ROOT / "backend" / name for name in
                ("names.py", "wording.py", "pages.py", "account_api.py", "code_senders.py")]
    written += [PROJECT_ROOT / "data" / name for name in ("offers.json", "point_programs.json", "tips.json")]
    for file in written:
        for number, line in enumerate(file.read_text(encoding="utf-8").splitlines(), 1):
            assert not DIALECT.search(line), f"{file.name}:{number}: {line.strip()}"
            assert "\u2014" not in line, f"{file.name}:{number}: a long dash"


def test_an_english_page_has_no_arabic_left_in_it(site):
    for path in PATHS:
        page = re.sub(r'<(a|b|bdi)\b[^>]*lang="ar"[^>]*>.*?</\1>', "", site.get("/en" + path).text)
        assert not re.findall(r"[\u0621-\u064a]+", words(page)), path


def test_every_card_has_a_page_in_both_languages(site):
    cards = site.get("/api/catalog").json()["cards"]
    assert len(cards) > 100
    for card in cards:
        path = pages.card_path(card)
        for address in (path, "/en" + path):
            page = site.get(address)
            assert page.status_code == 200, address
            assert f'data-card="{card["id"]}"' in page.text
            assert re.search(r'class="from">\s*<a href="https://', page.text), address
            assert not re.search(r"\b(None|nan|undefined)\b", words(page.text)), address
            if "fee" not in card:
                assert ("غير منشورة" if address == path else "not published") in page.text


def test_a_card_page_gives_each_figure_with_its_source_and_date(client):
    page = client.get("/card/1-dining").text

    text = words(page)
    assert "5%" in text and "1%" in text
    assert "بحد أقصى \u20c1 100" in text
    assert "الرسوم السنوية \u20c1 300" in text
    assert "الحد الأدنى للصرف بها في الشهر \u20c1 1,000" in text
    assert "الوقود مستثنى" in text
    assert "نسبة عالية في المطاعم" in text and "رسوم سنوية" in text
    # The fee comes from another page than the rest, checked on another day.
    assert 'href="https://example.com/fees"' in page
    assert "1 نوفمبر 2026" in text and "15 نوفمبر 2026" in text


def test_old_figures_on_a_card_page_say_so(client):
    warning = "قد تكون تغيّرت، فتأكد من البنك"
    assert warning not in client.get("/card/1-dining").text
    app.dependency_overrides[get_today] = lambda: date(2027, 2, 1)
    assert warning in client.get("/card/1-dining").text


# -------------------------------------------------------------- addresses


@pytest.mark.parametrize("old, new", [
    ("/index.html", "/"), ("/recommend.html", "/pay"), ("/wallet.html", "/my-cards"),
    ("/savings.html", "/my-cards"), ("/compare.html", "/compare"), ("/banks.html", "/cards"),
    ("/card.html?id=57", "/card/57"), ("/card.html?id=<b>", "/cards"), ("/card.html", "/cards"),
    ("/bank.html?code=SNB", "/cards?bank=SNB"), ("/bank.html?code=//evil.example", "/cards"),
    ("/en", "/en/"),
])
def test_an_old_address_leads_to_the_new_one(site, old, new):
    answer = site.get(old)
    assert (answer.status_code, answer.headers["location"]) == (301, new)


def test_a_card_address_counts_only_the_number(site):
    [card] = [c for c in site.get("/api/catalog").json()["cards"] if c["id"] == 57]
    path = pages.card_path(card)
    for old in ("/card/57", "/card/57-its-old-name"):
        assert site.get(old).headers["location"] == path
        assert site.get("/en" + old).headers["location"] == "/en" + path
    for wrong in ("/card/99999", "/card/57abc", "/card/abc", "/card/-57", "/card/" + "9" * 30):
        assert site.get(wrong).status_code == 404, wrong


def test_an_unknown_address_gets_a_page_or_an_answer(site):
    person = {"Accept": "text/html"}
    assert "هذه الصفحة غير موجودة" in site.get("/nothing", headers=person).text
    assert "This page does not exist" in site.get("/en/nothing", headers=person).text
    script = site.get("/api/nothing", headers=person)
    assert (script.status_code, script.headers["content-type"]) == (404, "application/json")


def test_home_opens_in_the_language_chosen_last_time(site):
    assert site.get("/").status_code == 200
    answer = site.get("/", headers={"Cookie": "lang=en"})
    assert (answer.status_code, answer.headers["location"]) == (302, "/en/")
    assert answer.headers["cache-control"] == "no-store"
    assert site.get("/").headers["vary"] == "Cookie"
    # Only the home page: a link someone sent opens in its own language.
    assert site.get("/compare", headers={"Cookie": "lang=en"}).status_code == 200


def test_search_engines_are_given_every_page(site):
    assert f"Sitemap: {pages.SITE_URL}/sitemap.xml" in site.get("/robots.txt").text
    rows = ET.fromstring(site.get("/sitemap.xml").content)
    found = [row[0].text for row in rows]
    cards = site.get("/api/catalog").json()["cards"]
    assert len(found) == len(set(found)) == 2 * (9 + len(cards))
    for address in found[:20]:
        assert site.get(address.removeprefix(pages.SITE_URL)).status_code == 200


# --------------------------------------------------- what a browser may keep


def test_an_unchanged_page_is_not_sent_again(site):
    first = site.get("/compare")
    assert first.headers["cache-control"] == "no-cache"
    again = site.get("/compare", headers={"If-None-Match": first.headers["etag"]})
    assert (again.status_code, again.content) == (304, b"")


def test_scripts_and_styles_are_kept_until_they_change(site):
    page = site.get("/compare").text
    files = re.findall(r'(?:src|href)="(/v/[^"]+)"', page)
    assert any(file.endswith("/js/compare.js") for file in files)
    assert any(file.endswith("/css/style.css") for file in files)
    for file in files:
        answer = site.get(file)
        assert answer.status_code == 200, file
        assert "immutable" in answer.headers["cache-control"]
    # An open page from before the last deployment still gets its scripts, but
    # its browser must not keep the new file at the old address.
    old = site.get("/v/0123456789ab/js/compare.js")
    assert (old.status_code, old.headers["cache-control"]) == (200, "no-cache")


def test_the_page_names_the_catalog_it_was_made_with(site):
    [address] = re.findall(r'data-catalog="([^"]+)"', site.get("/compare").text)
    assert "immutable" in site.get(address).headers["cache-control"]
    assert site.get("/api/catalog?v=older").headers["cache-control"] == "no-cache"
    assert site.get("/api/catalog").headers["cache-control"] == "no-cache"


def test_pictures_and_fonts_are_kept_for_a_day(site):
    for path in ("/img/cards/sab_noon.webp", "/img/banks/rajhi.svg", "/fonts/rubik-arabic.woff2"):
        assert site.get(path).headers["cache-control"] == "public, max-age=86400", path


# ----------------------------------------------------- what a page is made of


def test_a_page_asks_no_other_server_for_anything(site):
    """A font from Google would send every visitor's address to Google."""
    for path in PATHS:
        page = site.get(path).text
        loaded = re.findall(r'<(?:script|img|source|iframe)\b[^>]*\bsrc="([^"]+)"', page)
        loaded += re.findall(r'<link rel="(?:stylesheet|preload|modulepreload|icon)"[^>]*href="([^"]+)"', page)
        assert loaded and all(address.startswith("/") for address in loaded), path
        assert site.get(path).headers["content-security-policy"].startswith("default-src 'self'")
    for file in SOURCES:
        assert "fonts.g" not in file.read_text(encoding="utf-8"), file.name


def test_amounts_use_the_riyal_sign(site):
    """Phones do not have the sign (U+20C1) yet, so the site brings its own font."""
    assert site.get("/fonts/riyal.woff2").status_code == 200
    assert "U+20C1" in (FRONTEND / "css/style.css").read_text(encoding="utf-8")
    assert "\\u20c1" in (FRONTEND / "js/words.js").read_text(encoding="utf-8")
    for file in SOURCES:
        assert "ر.س" not in file.read_text(encoding="utf-8"), file.name


def test_every_picture_a_card_names_is_there_with_its_small_copy(site):
    cards = site.get("/api/catalog").json()["cards"]
    named = {card["image"] for card in cards if "image" in card}
    assert named
    for name in named:
        assert (PICTURES / name).is_file(), name
        # The wallet shows many at once: it takes the small ones.
        assert name.endswith(".svg") or (PICTURES / "small" / name).is_file(), name


def test_every_bank_kind_and_shop_has_its_names(site):
    """A card file may bring a new bank: its page needs a name and a logo."""
    catalog = site.get("/api/catalog").json()
    for bank in catalog["banks"]:
        assert bank["code"] in BANKS and bank["code"] in BANK_LOGOS, bank
        assert (FRONTEND / "img/banks" / BANK_LOGOS[bank["code"]]).is_file()
    assert {kind["code"] for kind in catalog["categories"]} == set(KINDS)
    shops = {tuple(shop) for card in catalog["cards"] for rule in card.get("rules", [])
             for shop in rule.get("shops", [])}
    assert shops <= set(SHOPS.values())


# ------------------------------------------------------------- get a card


def test_a_suggested_card_can_be_asked_for(site):
    """Every card /get-card can show has a page at its bank, and a known fee."""
    page = site.get("/get-card").text
    [choices] = re.findall(r'<script type="application/json" id="choices">(.*?)</script>', page, re.S)
    choices = {int(card_id): choice for card_id, choice in json.loads(choices).items()}
    cards = {card["id"]: card for card in site.get("/api/catalog").json()["cards"]}
    assert len(choices) > 100
    for card_id, choice in choices.items():
        assert cards[card_id]["type"] == "credit" and "fee" in cards[card_id]
        assert choice["page"].startswith("https://") and ".pdf" not in choice["page"].lower()
    # The offers on the cards come with them.
    assert any("offers" in choice for choice in choices.values())


def test_cards_that_few_can_have_are_not_suggested(site):
    page = site.get("/get-card").text
    ids = app.state.catalog.ids
    # A card that was renamed in data/cards would be suggested again unnoticed.
    assert pages.NOT_FOR_EVERYONE | set(pages.CONDITIONS) <= set(ids)
    for key in pages.NOT_FOR_EVERYONE:
        assert f'"{ids[key]}": {{' not in page


# ----------------------------------------------------------------- offers


def test_the_offers_page_shows_only_what_runs_today(client):
    text = words(client.get("/offers").text)
    assert "عرض معتمد" in text and "FAKE10" in text
    assert "عرض قيد المراجعة" not in text
    # With an offer running, every page links to it.
    assert 'href="/offers"' in client.get("/about").text


def test_without_offers_the_page_says_so_and_nothing_links_to_it(site):
    app.dependency_overrides[get_today] = lambda: date(2030, 1, 1)  # all of them have ended
    assert "لا توجد عروض الآن" in site.get("/offers").text
    assert 'href="/offers"' not in site.get("/about").text


# --------------------------------------------------------- words and numbers


def test_short_names_drop_what_every_card_has():
    names = short_card_names([
        ("SNB", "بطاقة الأهلي فيزا سيجنتشر الائتمانية", "SNB Visa Signature Credit Card"),
        ("SAB", "بطاقة لايت", "SAB Lite Card"),
    ])
    assert names == [["الأهلي فيزا سيجنتشر", "Visa Signature"], ["بطاقة لايت", "Lite"]]


def test_two_cards_of_one_bank_never_get_the_same_name(site):
    seen = set()
    for card in site.get("/api/catalog").json()["cards"]:
        for name in card["name"]:
            assert (card["bank"], name) not in seen, name
        seen.update((card["bank"], name) for name in set(card["name"]))


@pytest.mark.parametrize("n, arabic, english", [
    (1, "نقطة", "1 point"), (2, "نقطتين", "2 points"), (3, "3 نقاط", "3 points"),
    (10, "10 نقاط", "10 points"), (11, "11 نقطة", "11 points"), (103, "103 نقاط", "103 points"),
    (250, "250 نقطة", "250 points"), (1.5, "1.5 نقطة", "1.5 points"),
    (1000, "1,000 نقطة", "1,000 points"),
])
def test_things_are_counted_as_people_say_it(n, arabic, english):
    assert pages.count("ar", n, pages.POINTS) == arabic
    assert pages.count("en", n, pages.POINTS) == english


def test_what_makes_one_riyal():
    assert pages.for_one_riyal("ar", {"value": 0.004, "unit": "point"}) == "250 نقطة"
    assert pages.for_one_riyal("en", {"value": 0.0943, "unit": "mile"}) == "10.6 miles"


def test_numbers_and_dates():
    assert pages.number(1725.5) == "1,725.5"
    assert pages.number(-3) == "\u22123"
    assert pages.number(1000000) == "1,000,000"
    assert pages.long_date("ar", date(2026, 12, 24)) == "24 ديسمبر 2026"
    assert pages.long_date("en", date(2026, 12, 24)) == "24 December 2026"
    assert "\u20c1</i>12" in pages.riyals("ar", 12)  # the sign is left of the number


@pytest.mark.parametrize("path", ["/", "/points", "/en/points"])
def test_the_points_converter_arrives_with_an_example_worked_out(site, path):
    html = site.get(path).text
    bars = re.findall(r'<li data-program="(\w+)"[^>]*style="--w:([\d.]+)"', html)
    assert len(bars) == 11 and bars[0] == ("icsab", "1.000")
    assert [float(width) for _, width in bars] == sorted((float(width) for _, width in bars), reverse=True)
    assert re.search(r'<option value="mokafaa" selected>', html)
    assert re.search(r'id="points-worth"[^>]*><bdi[^>]*><i[^>]*>.</i>200<', html)  # 50,000 at 250 for a riyal


def test_a_page_is_told_whether_there_are_cards(run_script):
    """Its first words depend on it: see .if-cards in style.css."""
    assert run_script("store.js", """
        const has = () => document.documentElement.attributes.has("data-has-cards"), seen = [];
        script.setCard(7, true); seen.push(has());
        script.setCard(7, false); seen.push(has());
        return seen;
    """) == [True, False]


def test_the_points_page_shows_that_more_points_can_be_worth_the_same(site):
    """The example is picked from the cards, so it has to stay a good one."""
    from backend.main import app

    site.get("/points")
    many, few = pages.same_value_pair(app.state.catalog)
    many_rule, few_rule = pages.base_rule(many), pages.base_rule(few)
    assert many_rule["points"] >= 2 * few_rule["points"]
    assert many_rule["rate"] == pytest.approx(few_rule["rate"], rel=0.05)
    assert many["bank"] != few["bank"]
