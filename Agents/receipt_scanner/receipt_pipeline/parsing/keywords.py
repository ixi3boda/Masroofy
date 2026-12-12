"""Every Arabic/English keyword list used by the parsers, in ONE place.

To teach the pipeline a new word, add it to the right list below. You do not
need to add every spelling: all keywords are compared in "matching form"
(see ``text_normalize.normalize_for_matching``), so ``الإجمالي``, ``الاجمالي``
and ``الأجمالي`` all match the same keyword.

``classify_line()`` decides what kind of line a receipt line is (total,
subtotal, tax, payment, header noise ...). When several keywords match, the
LONGEST match wins. That is how ``Sub Total`` beats ``Total`` and
``الإجمالي قبل الضريبة`` (subtotal) beats ``الإجمالي`` (total).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Optional

from ..text_normalize import normalize_for_matching

# ---------------------------------------------------------------------------
# Amount-related keywords
# ---------------------------------------------------------------------------
TOTAL_KEYWORDS: list[str] = [
    "الإجمالي", "الاجمالي", "الاجمالى", "إجمالي", "اجمالي", "إجمالي الفاتورة", "اجمالي الفاتورة",
    "المجموع الكلي", "الصافي", "صافي", "صافى", "المطلوب", "المبلغ المستحق", "المستحق",
    # Frequent Tesseract misreads of "اجمالي" (ج read as ح)
    "احمالي", "الاحمالي",
    "الإجمالي بعد الضريبة", "الاجمالي بعد الضريبه", "الإجمالي النهائي",
    "Total", "Grand Total", "Net Total", "Total Due", "Amount Due", "Net", "TOTAL EGP",
    "Total Amount", "Net Amount", "Amount Payable", "Balance Due",
]

SUBTOTAL_KEYWORDS: list[str] = [
    "المجموع", "المجموع الفرعي", "الإجمالي قبل الضريبة", "الاجمالي قبل الضريبه", "إجمالي قبل الخصم", "احمالي قبل الخصم",
    "Subtotal", "Sub Total", "Sub-total", "Sub-Total",
]

TAX_KEYWORDS: list[str] = [
    "ضريبة", "ض.ق.م", "ض ق م", "ضريبة القيمة المضافة", "القيمة المضافة", "ق.م", "VAT", "Tax", "V.A.T", "Sales Tax",
    # OCR of right-to-left lines often outputs the percent sign first ("%14").
    "14%", "%14",
    "Total VAT", "Total Tax", "VAT Amount", "إجمالي الضريبة", "قيمة الضريبة",
    # GST/SST (Gulf, Malaysia...): "Total GST 1.22" is the tax, not the total.
    "GST", "SST", "Total GST", "Total SST", "GST Amount", "Tax Amount",
]

SERVICE_KEYWORDS: list[str] = [
    "خدمة", "رسوم الخدمة", "Service", "Service Charge", "Service Fee", "12%", "%12",
]

# Extra charges added on top of the subtotal (delivery apps, restaurants).
FEE_KEYWORDS: list[str] = [
    "Delivery fee", "Delivery Fees", "Delivery charge", "Delivery charges", "Small order fee", "Packaging fee",
    "Bag fee", "Basket fee", "Platform fee", "خدمة التوصيل", "رسوم التوصيل", "مصاريف التوصيل", "التوصيل",
    "رسوم الطلب", "رسوم التغليف", "خدمة النوصيل", "النوصيل",
]

DISCOUNT_KEYWORDS: list[str] = [
    "خصم", "الخصم", "تخفيض", "Discount", "Promo", "Promotion", "Offer Discount",
    "Total Discount", "إجمالي الخصم", "احمالي الخصم",
]

# Payment lines are NEVER the total, even though they contain big numbers.
PAYMENT_KEYWORDS: list[str] = [
    "نقدي", "نقدا", "كاش", "المدفوع", "مدفوع", "الباقي", "الباقى", "المتبقي", "فيزا", "بطاقة", "ماستر كارد",
    "Cash", "Paid", "Change", "Tendered", "Visa", "Card", "Balance", "Mastercard", "Credit Card", "Amount Paid",
    "Cash Received", "Meeza", "ميزة", "InstaPay", "Wallet", "محفظة",
]

# Payment lines that repeat the exact total (unlike cash, which needs change).
CARD_PAYMENT_KEYWORDS: list[str] = [
    "فيزا", "بطاقة", "ماستر كارد", "ميزة", "Visa", "Card", "Mastercard", "Credit Card", "Debit Card", "Meeza",
    "InstaPay", "Wallet", "محفظة",
]

# ---------------------------------------------------------------------------
# Header noise: lines that appear near the top but are NOT the merchant name
# ---------------------------------------------------------------------------
HEADER_NOISE_KEYWORDS: list[str] = [
    "رقم التسجيل الضريبي", "التسجيل الضريبي", "الرقم الضريبي", "س.ت", "سجل تجاري", "تليفون", "هاتف",
    "العنوان", "فاتورة", "فاتورة ضريبية", "فاتورة مبسطة", "رقم الفاتورة", "كاشير", "الكاشير", "فرع", "الفرع",
    "Tax ID", "Tax Reg", "Tax Reg No", "Tax Registration", "Reg No", "CR", "C.R", "Tel", "Phone", "Mobile:", "Mobile No",
    "Address", "Invoice", "Invoice No", "Receipt", "Receipt No", "Cashier", "Branch", "Order No", "Table",
    "Welcome", "اهلا", "أهلا", "مرحبا", "Terminal", "POS", "Bill No", "Check No", "طاولة", "رقم الطلب",
    # Delivery printouts and delivery-app screenshots
    "Order Details", "Order Summary", "Order ID", "Order Number", "Delivery Address", "Delivery time",
    "Payment method", "View receipt", "Get help", "Track order", "Reorder", "LTE", "VoLTE",
    "وقت الوصول", "دقيقة", "دقيقه", "ديلفري", "ديليفري", "دليفري", "العميل", "المنطقة", "رقم المنزل", "شارع",
    "الدور", "الشقة", "العنوان بالتفصيل", "علامة مميزة",
    "www", "Hotline", "الخط الساخن",
]

# "Number of items" phrases. They are removed before classifying a line, so
# "عدد القطع 19 الإجمالي 247.00" is still a total line, while a line that only
# says "Total Items: 5" is treated as header noise (never the total).
ITEM_COUNT_KEYWORDS: list[str] = [
    "Total Items", "Total Qty", "No. of Items", "Items Count", "Item Count",
    "عدد الأصناف", "عدد الاصناف", "عدد القطع", "عدد الوحدات",
]

# Footer lines: end of the item area and never items.
FOOTER_KEYWORDS: list[str] = [
    "شكرا", "شكرا\u064b", "شكرا لزيارتكم", "نتمنى", "Thank you", "Thanks", "Visit again", "See you",
    "البضاعة المباعة", "لا ترد", "No refund", "Exchange", "استبدال",
]

DATE_LABEL_KEYWORDS: list[str] = ["التاريخ", "تاريخ", "Date", "Dt", "Issued"]
TIME_LABEL_KEYWORDS: list[str] = ["الوقت", "الساعة", "Time"]

# Column header words of the item table ("Item  Qty  Price  Total").
COLUMN_HEADER_KEYWORDS: list[str] = [
    "الصنف", "الاصناف", "البيان", "الكمية", "كمية", "السعر", "سعر الوحدة", "القيمة", "الاجمالي",
    "Item", "Items", "Description", "Qty", "Quantity", "Price", "Unit Price", "Amount", "Total",
]

# ---------------------------------------------------------------------------
# Months
# ---------------------------------------------------------------------------
MONTHS: dict[int, list[str]] = {
    1: ["يناير", "January", "Jan"],
    2: ["فبراير", "February", "Feb"],
    3: ["مارس", "March", "Mar"],
    4: ["أبريل", "ابريل", "إبريل", "April", "Apr"],
    5: ["مايو", "May"],
    6: ["يونيو", "يونيه", "June", "Jun"],
    7: ["يوليو", "يوليه", "July", "Jul"],
    8: ["أغسطس", "اغسطس", "August", "Aug"],
    9: ["سبتمبر", "September", "Sep", "Sept"],
    10: ["أكتوبر", "اكتوبر", "October", "Oct"],
    11: ["نوفمبر", "November", "Nov"],
    12: ["ديسمبر", "December", "Dec"],
}

# Line kinds in priority order (used to break ties between equal-length matches).
KIND_TOTAL = "total"
KIND_SUBTOTAL = "subtotal"
KIND_TAX = "tax"
KIND_SERVICE = "service"
KIND_DISCOUNT = "discount"
KIND_PAYMENT = "payment"
KIND_HEADER_NOISE = "header_noise"
KIND_FOOTER = "footer"
KIND_FEE = "fee"
KIND_ITEM_COUNT = "item_count"

KEYWORD_GROUPS: dict[str, list[str]] = {
    KIND_PAYMENT: PAYMENT_KEYWORDS,
    KIND_SUBTOTAL: SUBTOTAL_KEYWORDS,
    KIND_TOTAL: TOTAL_KEYWORDS,
    KIND_TAX: TAX_KEYWORDS,
    KIND_SERVICE: SERVICE_KEYWORDS,
    KIND_DISCOUNT: DISCOUNT_KEYWORDS,
    KIND_FEE: FEE_KEYWORDS,
    KIND_HEADER_NOISE: HEADER_NOISE_KEYWORDS,
    KIND_FOOTER: FOOTER_KEYWORDS,
}
_KIND_PRIORITY = list(KEYWORD_GROUPS.keys())

AMOUNT_KINDS = {KIND_TOTAL, KIND_SUBTOTAL, KIND_TAX, KIND_SERVICE, KIND_DISCOUNT, KIND_FEE}

_TAX_WORD = r"(?:gst|vat|tax|sst|v\.a\.t|ضريبه|ضريبة|الضريبه|الضريبة|ض\.?ق\.?م)"
_EXCLUDING_TAX_RE = re.compile(
    r"(?<![a-z])(?:excl|excl\.|exclusive|excluding|exc|before|w/o|without|ex)(?![a-z])[^0-9]{0,12}" + _TAX_WORD
    + r"|قبل\s*" + _TAX_WORD + r"|بدون\s*" + _TAX_WORD
)
_INCLUDING_TAX_RE = re.compile(
    r"(?<![a-z])(?:incl|incl\.|inclusive|including|inc|with)(?![a-z])[^0-9]{0,12}" + _TAX_WORD
    + r"|(?:شامل|شاملة|بعد)\s*(?:ال)?" + _TAX_WORD
)

# "2 x konafa creamy Promotion 80.00": a line that starts with a quantity is
# an item line, even if it contains a word like "Promotion" or "Service".
_ITEM_LINE_START_RE = re.compile(r"^\s*\d+(?:[.,]\d+)?\s*[x×*]\s*[^\d\s]", re.IGNORECASE)


def _is_latin_keyword(keyword: str) -> bool:
    return any("a" <= ch <= "z" for ch in keyword)


@lru_cache(maxsize=4096)
def _keyword_pattern(normalized_keyword: str) -> re.Pattern[str]:
    """Regex that finds a keyword inside a normalized line.

    Latin keywords need word boundaries: otherwise "Net" would match inside
    "Internet" and "Cash" inside "Cashier". Arabic attaches prefixes like
    "و" (and) or "ال" (the) directly to words, so Arabic keywords allow those
    prefixes and a few suffixes but must still be a whole word.
    """
    escaped = re.escape(normalized_keyword)
    if _is_latin_keyword(normalized_keyword) or normalized_keyword[:1].isdigit():
        return re.compile(r"(?<![a-z0-9])" + escaped + r"(?![a-z0-9])")
    # Arabic: allow the attached prefixes (و ب ل ف ك, with or without ال) and
    # common suffixes (ه ات ي ا), but the keyword must not sit inside another
    # word. Without this, "ميزة" (Meeza card) matched inside "مميزة" (special).
    return re.compile(
        r"(?<![\u0621-\u064a])(?:وال|بال|فال|كال|لل|ال|و|ب|ل|ف|ك)?" + escaped + r"(?:ه|ات|ي|ا|ها|ك|كم)?(?![\u0621-\u064a])"
    )


@lru_cache(maxsize=64)
def _normalized_keywords(keywords: tuple[str, ...]) -> tuple[str, ...]:
    unique = []
    for keyword in keywords:
        norm = normalize_for_matching(keyword)
        if norm and norm not in unique:
            unique.append(norm)
    return tuple(unique)


def find_keywords(normalized_line: str, keywords: list[str]) -> list[str]:
    """Return every keyword (in normalized form) that appears in the line."""
    found = []
    for keyword in _normalized_keywords(tuple(keywords)):
        if _keyword_pattern(keyword).search(normalized_line):
            found.append(keyword)
    return found


def contains_keyword(text: str, keywords: list[str], already_normalized: bool = False) -> bool:
    """True if ``text`` contains any keyword from the list."""
    line = text if already_normalized else normalize_for_matching(text)
    return bool(find_keywords(line, keywords))


@dataclass
class LineClass:
    """What kind of line this is, and which keyword decided it."""

    kind: Optional[str]
    keyword: Optional[str]
    all_kinds: set[str]


def classify_line(text: str, already_normalized: bool = False) -> LineClass:
    """Classify a receipt line by its keywords (longest match wins).

    Examples:
        ``"Sub Total 120.00"`` -> subtotal (``sub total`` is longer than ``total``)
        ``"Cash 500.00"`` -> payment
        ``"Tax Reg No: 123-456-789"`` -> header_noise (``tax reg no`` beats ``tax``)
    """
    line = text if already_normalized else normalize_for_matching(text)
    if _ITEM_LINE_START_RE.match(line):
        return LineClass(kind=None, keyword=None, all_kinds=set())
    removed_count_phrase = False
    for keyword in find_keywords(line, ITEM_COUNT_KEYWORDS):
        line = _keyword_pattern(keyword).sub(" ", line)
        removed_count_phrase = True
    best_kind: Optional[str] = None
    best_keyword: Optional[str] = None
    best_length = 0
    all_kinds: set[str] = set()
    for kind in _KIND_PRIORITY:
        for keyword in find_keywords(line, KEYWORD_GROUPS[kind]):
            all_kinds.add(kind)
            if len(keyword) > best_length:
                best_kind, best_keyword, best_length = kind, keyword, len(keyword)
    # "Total ... (Excluding GST)" is the amount BEFORE tax; "Total ... Incl. VAT"
    # is the amount paid. These words decide, whatever keyword was longest.
    if all_kinds & {KIND_TOTAL, KIND_SUBTOTAL, KIND_TAX}:
        if _EXCLUDING_TAX_RE.search(line):
            return LineClass(kind=KIND_SUBTOTAL, keyword="excluding_tax", all_kinds=all_kinds | {KIND_SUBTOTAL})
        if _INCLUDING_TAX_RE.search(line) and KIND_TOTAL in all_kinds:
            return LineClass(kind=KIND_TOTAL, keyword="including_tax", all_kinds=all_kinds)
    if best_kind is None and removed_count_phrase:
        return LineClass(kind=KIND_ITEM_COUNT, keyword="item_count", all_kinds={KIND_ITEM_COUNT})
    return LineClass(kind=best_kind, keyword=best_keyword, all_kinds=all_kinds)


def is_column_header(text: str) -> bool:
    """True for item-table header lines such as ``Item  Qty  Price  Total``.

    We require at least two different column words and no digits, so a real
    total line like ``Total 250.00`` is never mistaken for a header.
    """
    line = normalize_for_matching(text)
    if any(ch.isdigit() for ch in line):
        return False
    return len(find_keywords(line, COLUMN_HEADER_KEYWORDS)) >= 2


def month_lookup() -> dict[str, int]:
    """Map every normalized month name to its number (1-12)."""
    lookup: dict[str, int] = {}
    for number, names in MONTHS.items():
        for name in names:
            lookup[normalize_for_matching(name)] = number
    return lookup
