"""The card loader removes cards whose file was deleted."""

from datetime import date

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.load_cards import remove_cards_without_files
from backend.models import Bank, Base, Card, CardNote

SOURCE = dict(source_url="https://example.com", verified_at=date(2026, 12, 15))


def test_card_without_a_file_is_removed_with_its_notes():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        bank = Bank(code="X", name_ar="س", name_en="X", website_url="https://x.sa")
        kept = Card(bank=bank, name_ar="أ", name_en="Kept", card_type="credit", **SOURCE)
        gone = Card(bank=bank, name_ar="ب", name_en="Gone", card_type="credit", **SOURCE)
        gone.notes = [CardNote(kind="con", text_ar="ملاحظة", sort_order=0)]
        session.add_all([kept, gone])
        session.commit()

        files = [{"bank": {"code": "X"}, "card": {"name_en": "Kept"}}]
        assert remove_cards_without_files(session, files) == ["X: Gone"]
        session.commit()

        assert [c.name_en for c in session.scalars(select(Card))] == ["Kept"]
        assert session.scalars(select(CardNote)).all() == []
