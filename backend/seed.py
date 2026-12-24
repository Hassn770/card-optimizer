"""Fill the database from the files in data/. Run once on every deployment.

Run from the project root:
    python -m backend.seed

It creates the tables if they are missing, then loads the MCC codes, the
merchants and the cards. Every loader is an "upsert", so running this twice
changes nothing, and it never deletes user corrections.

The database it fills is the one DATABASE_URL points at (see database.py).
"""

import sys
from datetime import date

from backend import load_cards, load_mcc, load_merchants, migrate, points
from backend.validate_cards import expiry_warnings, find_card_files


def main() -> int:
    # Categories, MCC codes and merchants are required: without them the app
    # cannot answer anything, so a failure here must stop the deployment.
    print("--- Updating the database schema ---")
    migrate.main()

    for name, loader in (("MCC codes", load_mcc), ("merchants", load_merchants)):
        print(f"--- Loading {name} ---")
        if loader.main() != 0:
            print(f"Seeding stopped: loading {name} failed.")
            return 1

    # Cards are different. A card file is rejected when its "verified_at" date
    # is too old, and that must not take the whole site down: the cards
    # already in the database stay, and the message below says what to fix.
    # The same goes for the value of the points: the last good values stay.
    print("--- Loading point programmes ---")
    if points.main() != 0:
        print("WARNING: point programmes were NOT loaded. Fix the errors above.")

    print("--- Loading cards ---")
    for message in expiry_warnings(find_card_files([]), date.today()):
        print(f"WARNING: re-check this card on the bank's site: {message}")
    if not find_card_files([]):
        print("No card files in data/cards yet. The site will show no cards.")
    elif load_cards.main() != 0:
        print("WARNING: card files were NOT loaded. Fix the errors above.")
    return 0


if __name__ == "__main__":
    sys.argv = sys.argv[:1]  # the loaders read file names from the command line
    sys.exit(main())
