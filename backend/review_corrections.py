"""Review user corrections of merchant categories. Only a human confirms.

Run from the project root:
    python -m backend.review_corrections                 list merchants with votes
    python -m backend.review_corrections --approve 13 dining
                                                         set merchant 13 to dining
                                                         and mark it confirmed

The list shows every merchant that has votes, its current category, the votes
per category, and whether the votes agree strongly enough to be worth a look
(3 or more devices and two thirds of the votes). Check the merchant's real MCC
on a bank statement or an acquirer's receipt before approving.
"""

import argparse
import sys

from sqlalchemy import select

from backend.corrections import approve_category, confirmed_category, vote_counts
from backend.database import SessionLocal
from backend.models import Category, Merchant, MerchantCorrection


def list_votes() -> int:
    with SessionLocal() as session:
        names = {c.id: c.code for c in session.scalars(select(Category))}
        merchant_ids = sorted(
            set(session.scalars(select(MerchantCorrection.merchant_id)))
        )
        if not merchant_ids:
            print("No corrections yet.")
            return 0
        for merchant_id in merchant_ids:
            merchant = session.get(Merchant, merchant_id)
            votes = vote_counts(session, merchant_id)
            winner = confirmed_category(votes)
            tally = ", ".join(f"{names[c]}: {n}" for c, n in votes.most_common())
            flag = f"  <- votes agree on {names[winner]}" if winner is not None else ""
            print(
                f"[{merchant.id}] {merchant.name_en} | now {merchant.category.code} "
                f"({merchant.classification_source}) | {tally}{flag}"
            )
    return 0


def approve(merchant_id: int, category_code: str) -> int:
    with SessionLocal() as session:
        merchant = session.get(Merchant, merchant_id)
        if merchant is None:
            print(f"No merchant with id {merchant_id}")
            return 1
        category = session.scalar(select(Category).where(Category.code == category_code))
        if category is None:
            print(f"Unknown category: {category_code}")
            return 1
        approve_category(session, merchant, category.id)
        print(f"{merchant.name_en} is now {category_code} (confirmed)")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--approve", nargs=2, metavar=("MERCHANT_ID", "CATEGORY"))
    args = parser.parse_args(argv)
    if args.approve:
        return approve(int(args.approve[0]), args.approve[1])
    return list_votes()


if __name__ == "__main__":
    sys.exit(main())
