# Card Optimizer (BestCard)

Which of the bank cards you already own should you use at this merchant?

**Live:** <https://card-optimizer-han2.onrender.com> · **152 cards from 14 Saudi banks**,
every rate and fee linked to the bank's own page · 148 tests

| What | How |
| --- | --- |
| Which card to pay with | Ranks *your* cards by riyals returned on one purchase, after caps, tiers, exclusions and foreign fees |
| The banks "mall" | A storefront per bank with all its credit, prepaid and debit cards |
| My Wallet | Best card per spending category, plus this month's tips: spend left before cashback starts, next tier, caps reached, whether to use the card abroad |
| Offers | Only offers a person approved, shown for the cards you own |
| Offer agent | Claude reads a pasted offer and fills the admin form; never guesses, never saves on its own |

## The problem

Saudi bank cards give different cashback rates depending on the merchant
category, each with its own monthly cap, exclusions and time-limited offers.
Most people own several cards and cannot remember which one pays back the most
at a given shop, so they leave money on the table on every purchase.

## What the app does

A mobile-first, Arabic (RTL) web app. You pick the card products you own, type
a merchant and an amount, and the app ranks your cards by the actual amount in
SAR each one returns on that purchase, with the reason for each result.

The app never asks for card numbers or any real banking data. You only choose
card products from a list.

## v1 scope

1. **Card database** for 5 banks (SNB, Al Rajhi, SAB, Alinma, Banque Saudi
   Fransi): cashback rate per category, monthly cap, fees, spending limits,
   pros and cons, excluded transaction types. Every fact carries a source URL
   and a "last verified" date.
2. **Merchant classification by MCC** in three layers: the official MCC list,
   an AI estimate (flagged as "estimated"), and user corrections that promote a
   merchant to "confirmed".
3. **Time-limited bank offers**: eligible cards, discount rate, maximum
   discount, minimum spend, start and end dates, promo code, and whether the
   offer stacks with regular cashback.
4. **Recommendation engine** that ranks the user's cards by the amount returned
   on a given purchase.
5. **Savings calculator.**
6. **AI agent** that reads bank offer pages and extracts offers as JSON. Nothing
   is saved until a human reviews and approves it.

## Architecture

```
browser (HTML/CSS/JS, RTL)  --fetch-->  FastAPI (backend/main.py)
   localStorage: my cards,                 |-- recommend.py   pure ranking engine, Decimal money
   this month's spend                      |-- offer_agent.py Claude structured output -> admin form
                                           |-- SQLAlchemy --> SQLite (local) / PostgreSQL (Neon, live)
data/cards/*.json --validate_cards.py--> load_cards.py (on every deploy, via seed.py)
```

## Key decisions

- **No invented numbers.** Every rate, cap and fee comes from the bank's page or terms
  PDF with `source_url` and `verified_at`. Bank research per bank is in
  [docs/research](docs/research/); where a bank contradicts itself, the card file says
  which value was stored ([docs/conflicts.md](docs/conflicts.md)).
- **Points with no published value are not converted.** Most Saudi points and miles
  programmes publish no riyal value per point; those cards store points per riyal and the
  app reports points, ranked after cards that pay riyals.
- **No accounts, no card numbers.** The user's cards and spending stay in the browser.
  Usage is counted as daily totals only: no IP, no cookie, no id.
- **A person approves every offer.** The agent only fills a form; an offer reaches users
  after it is submitted as `pending_review` and then approved.

## Limitations

- Merchant categories are estimates until confirmed; the bank decides the real category.
- Card data goes stale: anything older than 60 days shows a warning and is listed on the
  admin page.
- Some cards cannot be represented exactly (choose-your-category cards, partner bonuses).
- Agent accuracy has not been measured yet (Day 17 needs 10 hand-verified offers).

## Tech stack

- Python, FastAPI, SQLAlchemy
- SQLite first, PostgreSQL later
- pytest
- Plain HTML, CSS and JavaScript frontend (Arabic, RTL, mobile-first)

## Project structure

| Folder      | What belongs there                                                  |
| ----------- | ------------------------------------------------------------------- |
| `backend/`  | Python code: database models, recommendation engine, later the API. |
| `data/`     | Input data files: MCC list, card JSON files, merchants CSV, config. |
| `tests/`    | pytest tests, kept apart from the code they test.                   |
| `docs/`     | Design notes, such as the database schema and decisions.            |
| `frontend/` | HTML, CSS and JavaScript pages served to the browser.               |

## Run locally (Windows)

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m backend.seed
uvicorn backend.main:app --reload
```

Then open http://127.0.0.1:8000/docs to try the API, and run the tests with
`python -m pytest`.

## Data sources

- MCC list: [greggles/mcc-codes](https://github.com/greggles/mcc-codes), released under The Unlicense (public domain).

Environment variables (all optional locally): `DATABASE_URL`, `ADMIN_PASSWORD` (turns on
`/admin.html`), `ANTHROPIC_API_KEY` (turns on the offer agent), `OFFER_AGENT_MODEL`.

## Disclaimer

Results are estimates. The bank's own terms and conditions are the final
reference.
