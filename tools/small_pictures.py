"""Make the small copy of every card picture that does not have one yet.

Lists show a card about 100 pixels wide, so they load these instead of the full
pictures: 0.6 MB for all the cards instead of 3 MB. Run it after adding a card
picture (Pillow is needed only here, so it is not in requirements.txt):

    pip install pillow
    python tools/small_pictures.py
"""

from pathlib import Path

from PIL import Image

CARDS = Path(__file__).resolve().parent.parent / "frontend" / "img" / "cards"
LONG_SIDE = 260  # twice the size on the page, for sharp phone screens


def main() -> None:
    (CARDS / "small").mkdir(exist_ok=True)
    for picture in sorted(CARDS.glob("*.webp")):
        small = CARDS / "small" / picture.name
        if small.exists() and small.stat().st_mtime >= picture.stat().st_mtime:
            continue
        with Image.open(picture) as image:
            image.thumbnail((LONG_SIDE, LONG_SIDE))
            image.save(small, "WEBP", quality=80, method=6)
        print("made", small.name)


if __name__ == "__main__":
    main()
