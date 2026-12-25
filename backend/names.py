"""The short names on the pages, in Arabic and in English.

The database keeps the official names ("البنك الأهلي السعودي", "بقالة
وسوبرماركت"). Under a picture or next to a slider there is room only for the
name people use, so every page takes it from here.
"""

import re

# In the order the list of all cards shows them: roughly the biggest first, so
# that most people find theirs at once.
BANKS = {
    "RAJHI": ("الراجحي", "Al Rajhi Bank"),
    "SNB": ("الأهلي", "SNB"),
    "RIYAD": ("بنك الرياض", "Riyad Bank"),
    "SAB": ("البنك الأول", "SAB"),
    "ALINMA": ("الإنماء", "Alinma"),
    "BSF": ("البنك الفرنسي", "BSF"),
    "ANB": ("البنك العربي", "anb"),
    "ALBILAD": ("بنك البلاد", "Bank Albilad"),
    "ALJAZIRA": ("بنك الجزيرة", "Bank Aljazira"),
    "SAIB": ("بنك الاستثمار", "SAIB"),
    "GIB": ("ميم", "meem"),
    "STCBANK": ("STC Bank", "STC Bank"),
    "D360": ("D360", "D360"),
    "VISION": ("فيجن بنك", "Vision Bank"),
}

# What else people type when they look for a bank.
BANKS_ALSO = {
    "RAJHI": "مصرف الراجحي alrajhi",
    "SNB": "البنك الأهلي السعودي التجاري سامبا ncb samba",
    "RIYAD": "الرياض",
    "SAB": "ساب السعودي الأول البريطاني sabb",
    "ALINMA": "مصرف الإنماء",
    "BSF": "السعودي الفرنسي fransi",
    "ANB": "العربي الوطني arab national",
    "ALBILAD": "البلاد",
    "ALJAZIRA": "الجزيرة baj",
    "SAIB": "السعودي للاستثمار saudi investment sib",
    "GIB": "الخليج الدولي gib gulf",
    "STCBANK": "اس تي سي stc pay",
    "D360": "دي 360",
}

# Their logos, in frontend/img/banks (sources in docs/bank_logos.md).
BANK_LOGOS = {
    "ALBILAD": "albilad.png", "ALINMA": "alinma.svg", "ALJAZIRA": "aljazira.webp",
    "ANB": "anb.png", "BSF": "bsf.svg", "D360": "d360.png", "GIB": "gib.svg",
    "RAJHI": "rajhi.svg", "RIYAD": "riyad.svg", "SAB": "sab.svg", "SAIB": "saib.svg",
    "SNB": "snb.svg", "STCBANK": "stcbank.png", "VISION": "vision.svg",
}

# The kinds of spending, in the order the pages offer them. In Arabic with their
# "the", so that they fit both on a button and in a sentence: "على المطاعم".
KINDS = {
    "groceries": ("المقاضي", "Groceries"),
    "dining": ("المطاعم", "Dining"),
    "fuel": ("البنزين", "Fuel"),
    "online_shopping": ("الأونلاين", "Online"),
    "travel": ("السفر", "Travel"),
    "food_delivery": ("توصيل الطعام", "Food delivery"),
    "pharmacy": ("الصيدلية", "Pharmacy"),
    "fashion": ("الملابس", "Fashion"),
    "telecom": ("الجوال والإنترنت", "Phone and internet"),
    "education": ("التعليم", "Education"),
    "international": ("خارج السعودية", "Abroad"),
    "electronics": ("الإلكترونيات", "Electronics"),
    "ride_hailing": ("أوبر وكريم", "Ride apps"),
    "entertainment": ("الترفيه", "Going out"),
    "cars": ("السيارات والصيانة", "Car care"),
    "gaming": ("الألعاب", "Gaming"),
    "public_transport": ("النقل العام", "Transit"),
    "real_estate": ("الإيجار والعقار", "Rent and property"),
    "other": ("باقي المشتريات", "Everything else"),
}

# Shops that some cards pay more at. The card files write them in English.
SHOPS = {
    "almatar": ("المطار", "almatar"),
    "Almosafer": ("المسافر", "Almosafer"),
    "Emirates": ("طيران الإمارات", "Emirates"),
    "MUSE (Chalhoub Group)": ("متاجر ميوز (شلهوب)", "MUSE shops (Chalhoub)"),
    "Namshi": ("نمشي", "Namshi"),
    "Noon": ("نون", "noon"),
    "Qatar Airways": ("الخطوط القطرية", "Qatar Airways"),
}

CARD_TYPES = {
    "credit": ("بطاقة ائتمانية", "Credit card"),
    "prepaid": ("بطاقة مسبقة الدفع", "Prepaid card"),
    "mada": ("بطاقة مدى", "mada card"),
}

MONTHS = {
    "ar": ("يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس",
           "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"),
    "en": ("January", "February", "March", "April", "May", "June", "July", "August",
           "September", "October", "November", "December"),
}


def slug(name_en: str) -> str:
    """A name inside an address: "Costa Coffee" -> "costa-coffee". Also in
    frontend/js/words.js, which writes the same addresses."""
    return re.sub(r"[^a-z0-9]+", "-", name_en.lower()).strip("-")


def short_card_names(cards: list[tuple[str, str, str]]) -> list[list[str]]:
    """[(bank, Arabic, English)] -> [[Arabic, English]], without the words that
    every card has. Two cards of one bank that would end up with the same name
    ("Visa Platinum Credit Card" and "Visa Platinum Card") keep the full ones."""
    short = [[_short_ar(name_ar), _short_en(name_en)] for _, name_ar, name_en in cards]
    result = []
    for (bank, *full), names in zip(cards, short):
        twins = [
            other
            for (other_bank, *_), other in zip(cards, short)
            if other_bank == bank and (other[0] == names[0] or other[1] == names[1])
        ]
        result.append(names if len(twins) == 1 else full)
    return result


def _short_ar(name: str) -> str:
    name = re.sub(r"(للاسترداد|الاسترداد) النقدي", "كاش باك", name)
    name = re.sub(r" ?(الائتمانية|الإسلامية)", "", name)
    name = re.sub(" +", " ", name).strip()
    # "بطاقة فيزا سيجنتشر" -> "فيزا سيجنتشر", but "بطاقة لايت" stays: one word
    # alone does not read as the name of a card.
    return re.sub(r"^بطاقة (?=\S+ \S)", "", name)


def _short_en(name: str) -> str:
    name = re.sub(r"(?i) ?(Islamic )?(Credit )?Card$", "", name)
    name = re.sub(r"(?i) Credit Card", "", name)
    return re.sub(r"(?i)^(Albilad|Alinma|anb|SNB|SAB|meem|SIB) ", "", name).strip()
