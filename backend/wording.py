"""The sentences the engine shows to a person, in Arabic and in English.

The engine decides what is true and passes the numbers in; only the words live
here, so changing a sentence never touches a calculation. Each sentence is
written in both languages next to each other, so one cannot be forgotten.

How numbers and counted things are written is here too, for the pages as well.
"""

from decimal import Decimal
from typing import Any

LANGUAGES = ("ar", "en")

_SENTENCES = {
    # --- what the card pays on this purchase ---
    "cashback_shop": ("كاش باك {rate}% في هذا المتجر", "{rate}% cashback at this shop"),
    "cashback_category": (
        "كاش باك {rate}% على هذا النوع من المشتريات",
        "{rate}% cashback on this kind of spending",
    ),
    "cashback_base": ("كاش باك {rate}% على كل المشتريات", "{rate}% cashback on everything"),
    "points": (
        "تكسب {points}، وقيمتها حوالي {rate}% من المبلغ",
        "You earn {points}, worth about {rate}% of the amount",
    ),
    "wallet": (
        "يرجع لك {points} ريال في {program}، أي {rate}% من المبلغ",
        "{points} riyals of {program} credit, {rate}% of the amount",
    ),
    "our_estimate": (
        "{text} (هذا تقديرنا، لأن البنك لا ينشر القيمة)",
        "{text} (our estimate, because the bank does not publish the value)",
    ),
    # --- caps ---
    "per_purchase_cap": (
        "{text}، بحد أقصى {cap} ريال للعملية",
        "{text}, up to {cap} riyals a purchase",
    ),
    "cap_used_up": (
        "{text}، لكنك وصلت إلى الحد الأقصى لهذا الشهر",
        "{text}, but you have reached this month's limit",
    ),
    "cap_left": (
        "{text}، لكن بقي {left} ريال فقط من الحد الأقصى لهذا الشهر",
        "{text}, but only {left} riyals are left of this month's limit",
    ),
    # --- the credit limit ---
    "limit_reached": (
        "{text}، لكنك وصلت إلى حدك الائتماني هذا الشهر، ولا ترجع لك شيئاً على ما فوقه",
        "{text}, but you have reached your credit limit this month, and it pays nothing above that",
    ),
    "limit_left": (
        "{text}، لكن على أول {left} ريال فقط، لأن الباقي فوق حدك الائتماني",
        "{text}, but only on the first {left} riyals, because the rest is above your credit limit",
    ),
    # --- nothing earned ---
    "excluded": (
        "البنك يستثني هذا النوع من المشتريات، فلا يرجع لك شيء",
        "The bank leaves this kind of spending out, so it pays nothing",
    ),
    "no_rule": (
        "هذه البطاقة لا ترجع لك شيئاً على هذا النوع من المشتريات",
        "This card pays nothing on this kind of spending",
    ),
    "below_first_tier": (
        "لا ترجع لك شيئاً إلا إذا زاد صرفك بها في الشهر",
        "It pays nothing until you spend more on it in the month",
    ),
    "no_rewards": (
        "ليس في هذه البطاقة كاش باك ولا نقاط",
        "This card has no cashback and no points",
    ),
    # --- offers ---
    "offer_instead": (
        "خصم {rate}% ({discount} ريال) بدلاً من الكاش باك",
        "{rate}% off ({discount} riyals) in place of cashback",
    ),
    "offer_and_cashback": (
        "خصم {rate}% ({discount} ريال) مع كاش باك {cashback} ريال",
        "{rate}% off ({discount} riyals) plus {cashback} riyals back",
    ),
    "offer_only": (
        "خصم {rate}% ({discount} ريال) بدون كاش باك",
        "{rate}% off ({discount} riyals), with no cashback on top",
    ),
    # --- abroad ---
    "foreign_fee": (
        "{text}، تُخصم منه رسوم العمليات الدولية {fee} ريال",
        "{text}, less the {fee} riyal foreign purchase fee",
    ),
    "foreign_fee_only": (
        "{text}، وتدفع رسوم العمليات الدولية {fee} ريال",
        "{text}, and it charges a {fee} riyal foreign purchase fee",
    ),
    # --- conditions ---
    "choice": (
        "النسبة حسب ترتيبك لفئات البطاقة. حسبنا هذه الفئة على {rate}%",
        "The rate depends on the order you set for the card's kinds. "
        "We counted this kind at {rate}%",
    ),
    "tiers": (
        "تعتمد النسبة على مجموع صرفك بالبطاقة في الشهر. حسبناها على {total} ريال "
        "(ما سجّلته مع هذه العملية)، والبنك يحسبها على الشهر كاملاً",
        "The rate depends on your whole month on this card. We used {total} riyals "
        "(what you recorded, with this purchase). The bank uses the full month",
    ),
    "minimum_reached": (
        "لا ترجع لك شيئاً إلا إذا صرفت بها {minimum} ريال في الشهر، "
        "وما سجّلته مع هذه العملية يكفي",
        "It pays only if you spend {minimum} riyals on it in the month, "
        "and what you recorded with this purchase is enough",
    ),
    "minimum_left": (
        "لا ترجع لك شيئاً إلا إذا صرفت بها {minimum} ريال في الشهر. بقي لك {left} ريال",
        "It pays only if you spend {minimum} riyals on it in the month. {left} riyals to go",
    ),
}


def say(language: str, key: str, **values) -> str:
    """The sentence in one language, with its numbers filled in."""
    return _SENTENCES[key][LANGUAGES.index(language)].format(**values)


def number(value: Any, digits: int = 2) -> str:
    """1725.50 -> "1,725.5" """
    text = f"{abs(Decimal(str(value))):,.{digits}f}"
    text = text.rstrip("0").rstrip(".") if "." in text else text
    return ("\u2212" if value < 0 else "") + text


POINTS = (("نقطة", "نقطتين", "نقاط", "نقطة"), ("point", "points"))
MILES = (("ميل", "ميلين", "أميال", "ميل"), ("mile", "miles"))


def count(language: str, n: Any, words: tuple) -> str:
    """A number with the thing counted. Arabic counts one, two, 3 to 10 and
    above each in its own way. Also in frontend/js/words.js."""
    (one, two, few, many), (single, plural) = words
    if language == "en":
        return f"{number(n, 4)} {single if n == 1 else plural}"
    if n in (1, 2):
        return one if n == 1 else two
    return f"{number(n, 4)} {few if n == int(n) and 3 <= n % 100 <= 10 else many}"
