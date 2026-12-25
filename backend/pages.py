"""The pages people open, written by the server in Arabic or in English.

Each page is one template in templates/. Arabic lives at /compare and English
at /en/compare. In a template both languages stand side by side,
{{ say("قارن", "Compare") }}, so nobody changes one and forgets the other.

What depends on the person (their cards, their month, the comparison) is drawn
in the browser by the scripts in frontend/js. What does not, like a card's
rates and fees, is already in the page: it shows without waiting for a script,
and search engines can read it.
"""

import os
import re
import time
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from functools import lru_cache
from hashlib import sha256
from typing import Any, Callable, Optional

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse, Response
from jinja2 import Environment, FileSystemLoader, StrictUndefined
from markupsafe import Markup, escape
from sqlalchemy.orm import Session

from backend import code_senders
from backend.card_facts import card_facts
from backend.catalog import Catalog, get_catalog
from backend.database import PROJECT_ROOT
from backend.deps import get_session, get_today
from backend.names import BANK_LOGOS, BANKS, BANKS_ALSO, CARD_TYPES, KINDS, MONTHS, slug
from backend.offers import CardOffer, Offers, current_offers, read_file
from backend.wording import LANGUAGES, MILES, POINTS, count, number

FRONTEND = PROJECT_ROOT / "frontend"

# Where the site lives, for the addresses search engines see. Render sets the
# second one by itself; SITE_URL is for a domain of our own.
SITE_URL = (
    os.environ.get("SITE_URL") or os.environ.get("RENDER_EXTERNAL_URL") or "http://127.0.0.1:8000"
).rstrip("/")

# Shown on the privacy page: whom to write to about one's data.
CONTACT_EMAIL = os.environ.get("CONTACT_EMAIL", "").strip()

templates = Environment(
    loader=FileSystemLoader(PROJECT_ROOT / "templates"),
    autoescape=True,
    undefined=StrictUndefined,  # a misspelt name is an error, not an empty space
    trim_blocks=True,
    lstrip_blocks=True,
)
templates.policies["json.dumps_kwargs"] = {"ensure_ascii": False}


@dataclass(frozen=True)
class NavItem:
    path: str
    name: tuple[str, str]
    icon: Optional[str] = None  # with one, it is in the bar at the bottom of a phone
    extra: bool = False  # in the header only when the window has room for every name


NAV = (
    NavItem("/", ("الرئيسية", "Home"), "M4 11l8-7 8 7v8a1 1 0 0 1-1 1h-4v-6H9v6H5a1 1 0 0 1-1-1z"),
    NavItem("/get-card", ("احصل على بطاقة", "Get a card")),
    NavItem("/offers", ("العروض", "Offers"), "M3 8a1.5 1.5 0 0 1 1.5-1.5h15A1.5 1.5 0 0 1 21 8v2.1a2 2 0 0 0 0 3.8V16a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 16v-2.1a2 2 0 0 0 0-3.8zM14.5 10v.6M14.5 13.4v.6"),
    NavItem("/compare", ("قارن", "Compare"), "M6 3h12v18l-3-2-3 2-3-2-3 2zM9.5 8h5M9.5 12h5"),
    NavItem("/pay", ("عند الدفع", "Pay"), "M4.5 11v8.5h15V11M3 9l2-5h14l2 5a3 3 0 0 1-6 0 3 3 0 0 1-6 0 3 3 0 0 1-6 0zM10 19.5V15h4v4.5"),
    NavItem("/my-cards", ("بطاقاتي", "My cards"), "M5 6h14a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2zM3 10.5h18M7 15h4"),
    NavItem("/cards", ("كل البطاقات", "All cards"), extra=True),
    NavItem("/points", ("النقاط", "Points"), extra=True),
)

# ---------------------------------------------------------------------------
# Scripts and styles
#
# Their address holds a version, /v/4f1c09.../js/site.js, so a browser can keep
# them for good: when one changes, the address changes too (see main.py).
# ---------------------------------------------------------------------------


def files_version() -> str:
    files = sorted([*FRONTEND.glob("js/*.js"), *FRONTEND.glob("css/*.css")])
    return _version(tuple((str(file), file.stat().st_mtime_ns) for file in files))


@lru_cache(maxsize=2)
def _version(files: tuple[tuple[str, int], ...]) -> str:
    digest = sha256()
    for path, _ in files:
        with open(path, "rb") as file:
            digest.update(file.read())
    return digest.hexdigest()[:12]


@lru_cache(maxsize=64)
def _with_imports(name: str, version: str) -> tuple[str, ...]:
    """A script and everything it imports, so the browser can ask for all of
    them at once instead of finding them one after the other."""
    found = [name]
    for script in found:
        text = (FRONTEND / "js" / script).read_text(encoding="utf-8")
        found += [other for other in re.findall(r'from "\./([\w-]+\.js)"', text) if other not in found]
    return tuple(dict.fromkeys(found))


def _file(path: str) -> str:
    return f"/v/{files_version()}/{path}"


def _script(name: str) -> Markup:
    imports = _with_imports(name, files_version())[1:]
    return Markup("\n  ").join(
        [Markup('<link rel="modulepreload" href="{}">').format(_file("js/" + other)) for other in imports]
        + [Markup('<script type="module" src="{}"></script>').format(_file("js/" + name))]
    )


# ---------------------------------------------------------------------------
# Words and numbers
# ---------------------------------------------------------------------------

def riyals(lang: str, value: Any, digits: int = 2) -> Markup:
    """The central bank's rule: the sign stands to the left of the number. A
    screen reader does not know the sign yet, so it gets the word."""
    return Markup(
        '<bdi class="sar" dir="ltr"><i aria-hidden="true">\u20c1</i>{}<span class="sr"> {}</span></bdi>'
    ).format(number(value, digits), "ريال" if lang == "ar" else "riyals")


def percent(value: Any) -> Markup:
    return Markup('<bdi dir="ltr">{}%</bdi>').format(number(value))


def with_percents(text: str) -> Markup:
    """A sentence someone wrote, with the sign of every percentage on the same
    side as percent() puts it. Arabic text would move it to the other side."""
    return Markup(re.sub(r"\d[\d.,]*%", r'<bdi dir="ltr">\g<0></bdi>', str(escape(text))))


def for_one_riyal(lang: str, program: dict) -> str:
    """0.004 riyals a point: "250 points"."""
    exact = 1 / program["value"]
    return count(lang, round(exact, 1) if exact < 20 else round(exact),
                 MILES if program["unit"] == "mile" else POINTS)


def for_spending(lang: str, points: Decimal, unit: str) -> str:
    """How fast points are earned, the way people say it: "a mile for every 4
    riyals", not "0.25 miles for each riyal"."""
    words = MILES if unit == "mile" else POINTS
    # Kept with four decimals, so 0.2353 is one for 4.25 riyals.
    riyals_each = round(4 / points) / Decimal(4)
    if points >= 1 or abs(riyals_each * points - 1) > Decimal("0.002"):
        return count(lang, points, words) + (" لكل ريال" if lang == "ar" else " for each riyal")
    (one, *_), (single, _) = words
    if lang == "ar":
        return f"{one} لكل {number(riyals_each)} ريال"
    return f"a {single} for every {number(riyals_each)} riyals"


def long_date(lang: str, day: date) -> str:
    return f"{day.day} {MONTHS[lang][day.month - 1]} {day.year}"


# The lowest and the highest yearly rate (APR) we found on the banks' own
# sites for a card that is not paid in full. The lowest is an example on
# Al Rajhi's page of prices, from 29 October 2026.
YEARLY_COST = (31, 44)

SOON = 7  # days


def ends_soon(lang: str, end: date, today: date) -> Optional[str]:
    """What an offer's last week says about it. None: it has longer than that."""
    left = (end - today).days
    if left > SOON:
        return None
    if lang == "ar":
        return ("ينتهي اليوم", "ينتهي غداً", "ينتهي بعد يومين")[left] if left < 3 else f"ينتهي بعد {left} أيام"
    return ("Ends today", "Ends tomorrow")[left] if left < 2 else f"Ends in {left} days"


def card_path(card: dict) -> str:
    return f"/card/{card['id']}-{slug(card['name'][1])}"


def address(path: str, lang: str) -> str:
    return path if lang == "ar" else "/en" + path


# ---------------------------------------------------------------------------
# Writing a page
# ---------------------------------------------------------------------------


def language_of(request: Request) -> str:
    return "en" if re.match(r"/en(/|$)", request.url.path) else "ar"


def render(
    request: Request,
    template: str,
    path: str,
    catalog: Optional[Catalog] = None,
    status: int = 200,
    **values: Any,
) -> Response:
    lang = language_of(request)
    at = LANGUAGES.index(lang)  # for names that come as [Arabic, English]
    html = templates.get_template(template).render(
        lang=lang,
        at=at,
        say=lambda ar, en: (ar, en)[at],
        path=path,
        link=lambda to: address(to, lang),
        card_path=lambda card: address(card_path(card), lang),
        url_ar=address(path, "ar"),
        url_en=address(path, "en"),
        site_url=SITE_URL,
        nav=NAV,
        file=_file,
        script=_script,
        sar=lambda value, digits=2: riyals(lang, value, digits),
        num=number,
        pct=percent,
        with_percents=with_percents,
        points=lambda n, unit="point": count(lang, n, MILES if unit == "mile" else POINTS),
        for_one_riyal=lambda program: for_one_riyal(lang, program),
        for_spending=lambda points, unit: for_spending(lang, points, unit),
        day=lambda value: long_date(lang, value),
        ends_soon=lambda end, today: ends_soon(lang, end, today),
        catalog=catalog,
        kinds=KINDS,
        banks=BANKS,
        bank_logos=BANK_LOGOS,
        card_types=CARD_TYPES,
        yearly_cost=YEARLY_COST,
        contact_email=CONTACT_EMAIL,
        sign_in={"email": code_senders.email_is_on(), "phone": code_senders.phone_is_on()},
        has_offers=bool(getattr(request.app.state, "offers", (0, None))[1]),
        **values,
    )
    tag = f'"{sha256(html.encode("utf-8")).hexdigest()[:20]}"'
    headers = {"Cache-Control": "no-cache", "ETag": tag}
    if status == 200 and tag in request.headers.get("if-none-match", ""):
        return Response(status_code=304, headers=headers)
    return HTMLResponse(html, status, headers)


OFFERS_KEPT_SECONDS = 600


def look_for_offers(
    request: Request,
    session: Session = Depends(get_session),
    today: date = Depends(get_today),
) -> None:
    """Keep the running offers at hand for every page: without any, no page
    links to them. Looked up at most every ten minutes, so that opening a page
    does not have to wait for the database."""
    state = request.app.state
    looked_at, _ = getattr(state, "offers", (None, None))
    if looked_at is None or time.monotonic() - looked_at > OFFERS_KEPT_SECONDS:
        state.offers = (time.monotonic(), current_offers(session, today))


router = APIRouter(include_in_schema=False, dependencies=[Depends(look_for_offers)])


def page(path: str) -> Callable:
    """Serve a function at this path in both languages."""

    def add(function: Callable) -> Callable:
        for lang in LANGUAGES:
            router.add_api_route(address(path, lang), function, methods=["GET", "HEAD"])
        return function

    return add


@page("/")
def home(
    request: Request,
    catalog: Catalog = Depends(get_catalog),
    today: date = Depends(get_today),
):
    if language_of(request) == "ar" and request.cookies.get("lang") == "en":
        # They chose English last time (the cookie is set by js/site.js).
        query = f"?{request.url.query}" if request.url.query else ""
        return RedirectResponse("/en/" + query, 302, {"Cache-Control": "no-store"})
    offers = request.app.state.offers[1]
    response = render(request, "home.html", "/", catalog, today=today,
                      card_count=len(catalog.data["cards"]),
                      card_offers=with_cards(catalog, offers), shops=offers.shops)
    response.headers["Vary"] = "Cookie"
    return response


def bank_choices(request: Request) -> list[tuple[str, str]]:
    """(code, name) of every bank, in the order of the page's alphabet."""
    at = LANGUAGES.index(language_of(request))
    return sorted(((code, names[at]) for code, names in BANKS.items()), key=lambda bank: bank[1].lower())


@page("/compare")
def compare(request: Request, catalog: Catalog = Depends(get_catalog)):
    return render(request, "compare.html", "/compare", catalog, bank_choices=bank_choices(request))


@page("/pay")
def pay(request: Request, catalog: Catalog = Depends(get_catalog)):
    return render(request, "pay.html", "/pay", catalog)


@page("/my-cards")
def my_cards(request: Request, catalog: Catalog = Depends(get_catalog)):
    return render(request, "my-cards.html", "/my-cards", catalog)


@page("/account")
def account(request: Request, catalog: Catalog = Depends(get_catalog)):
    return render(request, "account.html", "/account", catalog)


def base_rule(card: dict) -> Optional[dict]:
    """The rule for everything that has no rule of its own."""
    return next((r for r in card.get("rules", []) if "category" not in r and "shops" not in r), None)


def same_value_pair(catalog: Catalog) -> Optional[tuple[dict, dict]]:
    """Two cards that show why the number of points says nothing: the first
    gives several times the points of the second for each riyal, and both pay
    back about the same. Only programmes whose bank says what a point is worth."""
    stated = {program["code"] for program in catalog.data["programs"] if program["basis"] == "bank"}
    cards = [
        (rule["points"], rule["rate"], card) for card in catalog.data["cards"]
        if card.get("program") in stated and "image" in card
        and (rule := base_rule(card)) and rule.get("points", 0) >= 1
    ]
    pairs = [
        (many[0] / few[0], many[2], few[2]) for many in cards for few in cards
        if many[2]["bank"] != few[2]["bank"] and many[0] > 2 * few[0]
        and abs(few[1] / many[1] - 1) < 0.05
    ]
    return max(pairs, key=lambda pair: pair[0])[1:] if pairs else None


@page("/points")
def points(request: Request, catalog: Catalog = Depends(get_catalog)):
    return render(request, "points.html", "/points", catalog,
                  pair=same_value_pair(catalog), base_rule=base_rule)


@page("/about")
def about(request: Request, catalog: Catalog = Depends(get_catalog)):
    return render(request, "about.html", "/about", catalog)


PRIVACY_CHANGED_ON = date(2026, 12, 25)  # change it with templates/privacy.html


@page("/privacy")
def privacy(request: Request):
    return render(request, "privacy.html", "/privacy", changed_on=PRIVACY_CHANGED_ON)


def with_cards(catalog: Catalog, offers: Offers) -> list[tuple[CardOffer, list[dict]]]:
    """The offers on the cards themselves, each with its cards."""
    by_id = {card["id"]: card for card in catalog.data["cards"]}
    found = [
        (offer, [by_id[catalog.ids[offer.bank, name]]
                 for name in offer.cards if (offer.bank, name) in catalog.ids])
        for offer in offers.cards
    ]
    return [(offer, cards) for offer, cards in found if cards]


# What someone has to know before asking for one of these, besides what its
# figures say. (bank, English name as in data/cards)
CONDITIONS = {
    ("RIYAD", "Level Up Low Limit Digital Credit Card"): (
        "حدها الائتماني منخفض ولا يمكن رفعه.", "Its credit limit is low and cannot be raised."),
}

# Credit cards that most people cannot get, or cannot use as one, so /get-card
# does not suggest them. /compare still ranks them.
NOT_FOR_EVERYONE = {
    # For a Premier account: a salary of 40,000 riyals or a balance of 500,000.
    ("SAB", "SAB Premier Mastercard Credit Card"),
    # For an Advance account: an income of 20,000 riyals or a balance of 100,000.
    ("SAB", "SAB Advance Visa Credit Card"),
    # For the bank's Private and Diamond customers only.
    ("RIYAD", "World Elite Mastercard Islamic Credit Card"),
    ("RIYAD", "World Mastercard Islamic Credit Card"),
    # Its credit limit is one riyal: it is loaded before it is used.
    ("GIB", "meem Go Credit Card"),
}


@page("/get-card")
def get_card(request: Request, catalog: Catalog = Depends(get_catalog)):
    left_out = {catalog.ids.get(key) for key in NOT_FOR_EVERYONE}
    choices = {
        card["id"]: {"page": catalog.bank_pages[card["id"]]} for card in catalog.data["cards"]
        if card["type"] == "credit" and "fee" in card and card["id"] not in left_out
    }
    for key, sentence in CONDITIONS.items():
        if (card_id := catalog.ids.get(key)) in choices:
            choices[card_id]["condition"] = sentence
    for offer, cards in with_cards(catalog, request.app.state.offers[1]):
        for card in cards:
            if card["id"] in choices:
                choices[card["id"]].setdefault("offers", []).append(
                    {"deal": offer.deal, "until": offer.end.isoformat()})
    return render(request, "get-card.html", "/get-card", catalog, choices=choices)


@page("/offers")
def offers(
    request: Request,
    catalog: Catalog = Depends(get_catalog),
    session: Session = Depends(get_session),
    today: date = Depends(get_today),
):
    # Not the kept ones: an offer approved a moment ago has to be here.
    running = current_offers(session, today)
    request.app.state.offers = (time.monotonic(), running)
    return render(request, "offers.html", "/offers", catalog, today=today, offers=running,
                  card_offers=with_cards(catalog, running), bank_lists=read_file()["lists"])


def best_rate(card: dict) -> tuple[float, Optional[dict]]:
    """The highest rate the card can reach, and the rule that gives it."""
    best, best_rule = 0.0, None
    for rule in card.get("rules", []):
        rates = [rule["rate"]] + [tier[1] for tier in rule.get("tiers", [])]
        if rule.get("category") in card.get("choice", {}).get("kinds", []):
            rates += card["choice"]["rates"]
        rate = max(rates)
        if rate > best:
            best, best_rule = rate, rule
    return best, best_rule


@page("/cards")
def cards(request: Request, catalog: Catalog = Depends(get_catalog)):
    order = {code: place for place, code in enumerate(BANKS)}
    groups = [
        (bank, [card for card in catalog.data["cards"] if card["bank"] == bank["code"]])
        for bank in sorted(catalog.data["banks"], key=lambda bank: order.get(bank["code"], len(order)))
    ]
    return render(request, "cards.html", "/cards", catalog,
                  groups=[group for group in groups if group[1]],
                  banks_also=BANKS_ALSO, best_rate=best_rate)


@page("/card/{address_part}")
def card(
    address_part: str,
    request: Request,
    catalog: Catalog = Depends(get_catalog),
    session: Session = Depends(get_session),
    today: date = Depends(get_today),
):
    """/card/57-cashback-plus-platinum. Only the number counts, so an address
    keeps working when a card is renamed."""
    found = re.match(r"\d{1,9}(?=-|$)", address_part)
    card = next(
        (c for c in catalog.data["cards"] if found and c["id"] == int(found.group())), None
    )
    if card is None:
        return not_found(request)
    path = card_path(card)
    if path != f"/card/{address_part}":
        return RedirectResponse(address(path, language_of(request)), 301)
    return render(request, "card.html", path, catalog,
                  card=card, facts=card_facts(session, card["id"], today), best_rate=best_rate)


# ---------------------------------------------------------------------------
# When there is no page to show
# ---------------------------------------------------------------------------


def not_found(request: Request) -> Response:
    return render(request, "error.html", "/", status=404, code=404)


def not_working(request: Request) -> Response:
    """The database does not answer."""
    return render(request, "error.html", "/", status=503, code=503)


# ---------------------------------------------------------------------------
# Old addresses, and what search engines ask for
# ---------------------------------------------------------------------------

MOVED = {
    "/index.html": "/",
    "/recommend.html": "/pay",
    "/wallet.html": "/my-cards",
    "/savings.html": "/my-cards",
    "/compare.html": "/compare",
    "/cards.html": "/cards",
    "/banks.html": "/cards",
    "/offers.html": "/offers",
    "/about.html": "/about",
    "/en": "/en/",
}


def _moved(new: str) -> Callable:
    return lambda: RedirectResponse(new, 301)


for _old, _new in MOVED.items():
    router.add_api_route(_old, _moved(_new), methods=["GET", "HEAD"])


@router.get("/card.html")
def old_card(id: str = ""):
    return RedirectResponse(f"/card/{id}" if id.isascii() and id.isdigit() else "/cards", 301)


@router.get("/bank.html")
def old_bank(code: str = ""):
    return RedirectResponse(f"/cards?bank={code}" if code in BANKS else "/cards", 301)


@router.get("/robots.txt")
def robots():
    return PlainTextResponse(
        f"User-agent: *\nDisallow: /api/\nDisallow: /admin.html\n\nSitemap: {SITE_URL}/sitemap.xml\n"
    )


@router.get("/sitemap.xml")
def sitemap(catalog: Catalog = Depends(get_catalog)):
    paths = ["/", "/get-card", "/offers", "/compare", "/pay", "/cards", "/points", "/about", "/privacy"]
    paths += [card_path(card) for card in catalog.data["cards"]]
    rows = "\n".join(
        f"<url><loc>{SITE_URL}{address(path, lang)}</loc></url>"
        for path in paths for lang in LANGUAGES
    )
    return Response(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{rows}\n</urlset>\n',
        media_type="application/xml",
    )
