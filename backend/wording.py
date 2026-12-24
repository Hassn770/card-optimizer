"""Every sentence the engine shows to a person, in Arabic and in English.

The engine decides what is true and passes the numbers in; only the words live
here, so changing a sentence never touches a calculation. Each sentence is
written in both languages next to each other, so one cannot be forgotten.
"""

LANGUAGES = ("ar", "en")

_SENTENCES = {
    # --- what the card pays on this purchase ---
    "cashback_shop": ("كاش باك {rate}% على هذا المتجر", "{rate}% cashback at this shop"),
    "cashback_category": (
        "كاش باك {rate}% على هذه الفئة",
        "{rate}% cashback on this kind of purchase",
    ),
    "cashback_base": ("كاش باك {rate}% على كل المشتريات", "{rate}% cashback on everything"),
    "points": (
        "{points} نقطة، قيمتها حوالي {rate}% من المبلغ",
        "{points} points, worth about {rate}% of the amount",
    ),
    "miles": (
        "{points} ميل، قيمتها حوالي {rate}% من المبلغ",
        "{points} miles, worth about {rate}% of the amount",
    ),
    "wallet": (
        "{points} ريال رصيد عند {program}، يعني {rate}% من المبلغ",
        "{points} riyals of {program} credit, {rate}% of the amount",
    ),
    "our_estimate": (
        "{text} (قيمة النقطة تقديرنا، البنك ما ينشرها)",
        "{text} (our estimate, the bank does not publish the value)",
    ),
    # --- caps ---
    "per_purchase_cap": (
        "{text}، وأقصى شي للعملية {cap} ريال",
        "{text}, up to {cap} riyals a purchase",
    ),
    "cap_used_up": (
        "{text}، لكن السقف الشهري خلص",
        "{text}, but this month's cap is used up",
    ),
    "cap_left": (
        "{text}، لكن باقي من السقف الشهري {left} ريال فقط",
        "{text}, but only {left} riyals are left of this month's cap",
    ),
    # --- nothing earned ---
    "excluded": (
        "هذه العملية مستثناة من المكافآت في هذه البطاقة",
        "This card does not reward this kind of purchase",
    ),
    "no_rule": (
        "هذه البطاقة ما تعطي شي على هذه الفئة",
        "This card gives nothing on this kind of purchase",
    ),
    "below_first_tier": (
        "ما ترجّع شي بمستوى صرفك هذا الشهر",
        "Nothing yet at this month's level of spending",
    ),
    "no_rewards": (
        "هذه البطاقة لا تعطي كاش باك ولا نقاط",
        "This card gives neither cashback nor points",
    ),
    # --- offers ---
    "offer_instead": (
        "عرض خصم {rate}% ({discount} ريال) بدلاً من الكاش باك",
        "{rate}% off ({discount} riyals) in place of cashback",
    ),
    "offer_and_cashback": (
        "عرض خصم {rate}% ({discount} ريال) + كاش باك {cashback} ريال",
        "{rate}% off ({discount} riyals) plus {cashback} riyals back",
    ),
    "offer_only": (
        "عرض خصم {rate}% ({discount} ريال)، بدون كاش باك إضافي",
        "{rate}% off ({discount} riyals), with no cashback on top",
    ),
    # --- abroad ---
    "foreign_fee": (
        "{text}، ناقص رسوم العمليات الدولية {fee} ريال",
        "{text}, less the {fee} riyal foreign transaction fee",
    ),
    # --- conditions ---
    "tiers": (
        "النسبة تعتمد على مجموع صرفك الشهري على البطاقة: حسبناها على {total} ريال "
        "(المسجّل مع هذه العملية)، والبنك يحسبها على مجموع الشهر كاملاً",
        "The rate depends on your whole month on this card. We used {total} riyals "
        "(what you recorded, with this purchase); the bank uses the full month",
    ),
    "minimum_reached": (
        "الكاش باك مشروط بصرف {minimum} ريال على البطاقة خلال الشهر، "
        "وصرفك المسجّل مع هذه العملية يحقق الشرط",
        "Cashback needs {minimum} riyals on the card in the month, "
        "and what you recorded with this purchase reaches it",
    ),
    "minimum_left": (
        "الكاش باك مشروط بصرف {minimum} ريال على البطاقة خلال الشهر. "
        "باقي {left} ريال لتحقيق الشرط",
        "Cashback needs {minimum} riyals on the card in the month. "
        "{left} riyals to go",
    ),
}


def say(language: str, key: str, **values) -> str:
    """The sentence in one language, with its numbers filled in."""
    return _SENTENCES[key][LANGUAGES.index(language)].format(**values)
