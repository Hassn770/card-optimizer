"""The short names on the pages, in Arabic and in English.

The database keeps the official names ("البنك الأهلي السعودي", "بقالة
وسوبرماركت"). Under a picture or next to a slider there is room only for the
name people use, so every page takes it from here.
"""

import re

BANKS = {
    "ALBILAD": ("بنك البلاد", "Bank Albilad"),
    "ALINMA": ("الإنماء", "Alinma"),
    "ALJAZIRA": ("بنك الجزيرة", "Bank Aljazira"),
    "ANB": ("البنك العربي", "anb"),
    "BSF": ("البنك الفرنسي", "BSF"),
    "D360": ("D360", "D360"),
    "GIB": ("ميم", "meem"),
    "RAJHI": ("الراجحي", "Al Rajhi Bank"),
    "RIYAD": ("بنك الرياض", "Riyad Bank"),
    "SAB": ("البنك الأول", "SAB"),
    "SAIB": ("بنك الاستثمار", "SAIB"),
    "SNB": ("الأهلي", "SNB"),
    "STCBANK": ("STC Bank", "STC Bank"),
    "VISION": ("فيجن بنك", "Vision Bank"),
}

# Their logos, in frontend/img/banks (sources in docs/bank_logos.md).
BANK_LOGOS = {
    "ALBILAD": "albilad.png", "ALINMA": "alinma.svg", "ALJAZIRA": "aljazira.webp",
    "ANB": "anb.png", "BSF": "bsf.svg", "D360": "d360.png", "GIB": "gib.svg",
    "RAJHI": "rajhi.svg", "RIYAD": "riyad.svg", "SAB": "sab.svg", "SAIB": "saib.svg",
    "SNB": "snb.svg", "STCBANK": "stcbank.png", "VISION": "vision.svg",
}

# The kinds of spending, in the order the pages offer them.
KINDS = {
    "groceries": ("مقاضي", "Groceries"),
    "dining": ("مطاعم", "Dining"),
    "fuel": ("بنزين", "Fuel"),
    "online_shopping": ("أونلاين", "Online"),
    "travel": ("سفر", "Travel"),
    "food_delivery": ("توصيل أكل", "Food delivery"),
    "pharmacy": ("صيدلية", "Pharmacy"),
    "fashion": ("ملابس", "Fashion"),
    "telecom": ("جوال ونت", "Phone, internet"),
    "education": ("تعليم", "Education"),
    "international": ("برا السعودية", "Abroad"),
    "electronics": ("إلكترونيات", "Electronics"),
    "ride_hailing": ("أوبر وكريم", "Ride apps"),
    "entertainment": ("ترفيه", "Going out"),
    "cars": ("سيارات وصيانة", "Car care"),
    "gaming": ("ألعاب", "Gaming"),
    "public_transport": ("نقل عام", "Transit"),
    "real_estate": ("إيجار وعقار", "Rent, property"),
    "other": ("كل شي ثاني", "All the rest"),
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
