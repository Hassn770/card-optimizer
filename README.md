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

## Work in progress

This project is being built in 21 daily steps.

- [x] Day 1: repository and structure
- [x] Day 2: database design
- [x] Day 3: MCC codes and categories
- [x] Day 4: card data: 27 cards read from the banks' pages and T&C PDFs on 2026-11-29. 9 cashback cards (Al Rajhi 4, SNB 3, SAB 2) and 18 points cards (Alinma 6, SAB 5, SNB 7 including 3 prepaid) whose rates are the points' published cash value. Al Rajhi Mokafaa and Bank Aljazira Ajwaa points are left out: neither bank publishes what a point is worth in riyals
- [x] Day 5: merchants and search
- [x] Day 6: recommendation engine
- [x] Day 7: tests
- [x] Day 8: API
- [x] Day 9: user corrections and savings calculator
- [x] Day 10: "My cards" page
- [x] Day 11: recommendation page (merchant search, ranked cards, offers, category correction)
- [x] Day 12: savings page, card details with a source and date on every fact, About page
- [x] Day 13: deployed on Render (free plan) with a Neon PostgreSQL database:
      <https://card-optimizer-han2.onrender.com> (the first visit after 15 idle minutes
      takes about a minute to wake up). See [docs/deployment.md](docs/deployment.md)
- [ ] Day 14: usability test. The guide is ready ([docs/usability_test.md](docs/usability_test.md));
      the five sessions are pending, and they need real cards on the site first
- [x] Redesign: a home page with every card in a scrollable row (fee and best
      rate on each tile), a "best card for your needs" grid, and a new compare
      page (`/compare.html`) that ranks all cards for one category by yearly
      net after the annual fee. The recommendation tool moved to `/recommend.html`
- [x] Redesign, second pass: the winning card's own picture leads the home page, compare
      shows ten cards at a time with filters, My Wallet is grouped by card, and the fonts
      are served by the site itself (`frontend/fonts/`)
- [x] Redesign, third pass: one light theme (ice blue to cream, navy, gold coins). On the
      home page the three best cards stand on stacks of coins that grow with the amount,
      and "is the card worth its fee?" shows what the fee takes out of the return
- [x] Data: 152 cards from 14 banks, researched bank by bank from official sources
- [x] Banks "mall", My Wallet, offers for my cards, offers admin
- [x] Days 15-16: offer agent ([docs/offer_agent.md](docs/offer_agent.md)) and admin page
- [ ] Day 17: agent accuracy (needs 10 offers verified by hand)
- [x] Day 18: data freshness (expired offers hidden, 60-day warnings, admin list)
- [x] Day 19: privacy-friendly usage counters and launch posts ([docs/launch.md](docs/launch.md))
- [x] Day 20: README
- [ ] Day 21: CV and interview prep

## Data sources

- MCC list: [greggles/mcc-codes](https://github.com/greggles/mcc-codes), released under The Unlicense (public domain).

Environment variables (all optional locally): `DATABASE_URL`, `ADMIN_PASSWORD` (turns on
`/admin.html`), `ANTHROPIC_API_KEY` (turns on the offer agent), `OFFER_AGENT_MODEL`.

## Disclaimer

Results are estimates. The bank's own terms and conditions are the final
reference.
