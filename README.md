# Card Optimizer (BestCard)

Which of the bank cards you already own should you use at this shop, and which one is worth having?

**Live:** <https://card-optimizer-han2.onrender.com> · **152 cards from 14 Saudi banks**, every rate
and fee linked to the bank's own page · Arabic and English, light and dark

| Page | What it answers |
| --- | --- |
| Home | Move your monthly spending, and the cards that pay most rise out of the wallet. Below it: the latest offers and common questions |
| Get a card | Three questions about how you spend, and the three credit cards that leave you the most, each with a link to apply at the bank |
| Offers | What is on offer today: on the cards themselves, and discounts at 100 shops, each with its terms, its last day and the bank's page |
| Compare | Your month as a receipt: all 152 cards ranked by what they leave you in a year, after fees |
| Pay | At this shop, for this amount: which of your cards, after limits, exclusions and foreign fees |
| My cards | Your own wallet: which card for what, which one costs more than it pays, which one to add, and your history |
| All cards, one card | Every rate, limit and fee with its source and the day it was checked |
| Points | What a point of each programme is worth in riyals, and who says so |

## The problem

Saudi bank cards give different cashback rates depending on the merchant category, each with its own
monthly cap, exclusions and time-limited offers. Most people own several cards and cannot remember
which one pays back the most at a given shop, so they leave money on the table on every purchase.

The app never asks for card numbers or any real banking data. You only choose card products from a
list. An account is optional.

## Architecture

```
browser                                        FastAPI (backend/main.py)
  pages from templates/ ------------------------- pages.py      one template, two languages
  js/engine.js  ranks 152 cards as a slider moves   catalog.py    all cards in one small file
  js/store.js   my cards, month and history ------- account_api.py, accounts.py (optional account)
  js/pay.js     one purchase ---------------------- recommend.py  the engine, Decimal money, offers
  admin.html    offers ---------------------------- offer_agent.py Claude reads a pasted offer
                                                  SQLAlchemy --> SQLite (local) / PostgreSQL (Neon, live)
data/cards/*.json --validate_cards.py--> load_cards.py (on every deploy, via seed.py)
data/point_programs.json --------------> points.py
data/offers.json ----------------------> offers.py (with the offers approved on the admin page)
data/tips.json ------------------------> tips.py (notes that a bank does not make clear)
```

## Key decisions

- **No invented numbers.** Every rate, cap and fee comes from the bank's page or terms PDF with
  `source_url` and `verified_at`. Bank research per bank is in [docs/research](docs/research/); where
  a bank contradicts itself, the card file says which value was stored
  ([docs/conflicts.md](docs/conflicts.md)). A fee the bank does not publish is shown as "not
  published", never as free, and such a card is never called the best.
- **What the terms take away is counted too.** Kinds of shops that earn less or nothing, spending
  above the credit limit where the bank says it earns nothing, the 15% VAT on a percentage fee, and
  a rate the bank has announced for a later day. The Pay page takes that rate over by itself on the
  day. The comparison works out the year ahead, so it counts the rate that holds for most of it.
- **Points are turned into riyals, in the open.** A card file states points per riyal; what a point
  is worth is stated once per programme in `data/point_programs.json`, with its source. Where the
  bank publishes no value, ours is marked as an estimate next to the number.
- **The comparison runs in the browser.** 152 cards have to be ranked again at every step of a
  slider. `js/engine.js` repeats the rules of `recommend.py`, and `tests/test_engine_parity.py` runs
  both on the real cards and fails if they differ by a halala.
- **An account is optional, and has no password.** A code goes to an email or a mobile number. The
  server keeps only hashes of codes and sessions. Without an account everything stays in the
  browser. Usage is counted as daily totals only: no IP, no cookie, no id.
- **Notes are kept apart from the numbers.** `data/tips.json` holds what card holders on X know and a
  bank does not make clear, in our words. The page shows the note alone, and a note that we could not
  confirm says so itself. The file keeps the post it came from, for the next check. No figure in the
  ranking comes from a post.
- **Offers are read by hand and leave by themselves.** Each one in `data/offers.json` holds the
  bank's page it was read on, the day of the reading and its last day. The site stops showing it the
  day after that. Where two pages of a bank disagree, the offer says so. New offers do not add
  themselves, so the file needs a new reading every month: 44 of the first 137 ended with
  December 2026.
- **A person approves every offer.** The agent only fills a form; an offer reaches users after it is
  submitted as `pending_review` and then approved. Offers in the file are approved by the pull
  request that adds them.
- **Plain words.** Every sentence is written twice, in simple Modern Standard Arabic and in plain
  English, side by side. One thing has one name on every page. A test
  (`test_the_site_speaks_plainly`) keeps dialect and long dashes out.
- **No other server sees a visitor.** Fonts, scripts and pictures all come from this site, and the
  Content-Security-Policy keeps it so.

## Limitations

- Merchant categories are estimates until confirmed; the bank decides the real category.
- Card data goes stale: anything older than 60 days shows a warning and is listed on the admin page.
- Some rewards are not counted: bonuses at partner shops, welcome gifts, airport lounges.
- 69 credit cards have terms that do not say whether spending above the credit limit earns. It is
  counted as earning, and the comparison says so under such a card.
- Who can get a card (salary, segment) is mostly not in the data, so the ranking can put first a
  card a person cannot have. "Get a card" leaves out four that a bank keeps for some of its
  customers, and one with a credit limit of one riyal.
- Two banks' shop offers are missing: BSF's page did not open, and anb publishes pictures without
  terms. The offers page says so and links to both.
- Agent accuracy has not been measured yet (Day 17 needs 10 hand-verified offers).

## Tech stack

Python, FastAPI, SQLAlchemy, Jinja2 templates, pytest. Plain HTML, CSS and JavaScript modules: no
framework and no build step. SQLite on your computer, PostgreSQL live.

## Project structure

| Folder       | What belongs there                                                       |
| ------------ | ------------------------------------------------------------------------ |
| `backend/`   | Python: the engine, the API, the pages, accounts, the loaders.            |
| `templates/` | The pages. Arabic and English stand side by side: `say("قارن", "Compare")`. |
| `frontend/`  | Scripts, styles, fonts and pictures, served as they are.                  |
| `data/`      | Card files, offers, notes, point programmes, MCC list, merchants, translations. |
| `tests/`     | pytest. Some run the site's scripts in Node, and are skipped without it.  |
| `docs/`      | Research per bank, how to add a card, deployment, picture sources.        |

## Run locally (Windows)

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m backend.seed
$env:PRINT_LOGIN_CODES = "1"     # sign-in codes appear in this window
uvicorn backend.main:app --reload
```

Then open <http://127.0.0.1:8000>. The API is at <http://127.0.0.1:8000/docs>. Run the tests with
`python -m pytest`.

All environment variables are in [.env.example](.env.example). None is needed locally. Live, only
`DATABASE_URL` is; the others each turn something on: signing in, the admin page, the offer agent.

## Data sources

- MCC list: [greggles/mcc-codes](https://github.com/greggles/mcc-codes), released under The Unlicense
  (public domain).
- Cards, points and offers: the banks' own pages, linked next to each figure.

## Disclaimer

Results are estimates. The bank's own terms and conditions are the final reference.
