"""Merchant (shop name) detection.

Strategy:
1. **Dictionary**: fuzzy-match the header lines against known Egyptian
   merchants (Arabic and English aliases). A match also tells us the category.
2. **Header heuristic**: otherwise, take the first header line that looks
   like a name (enough letters, not a phone/tax-ID/date/address/amount line).

To add a merchant, append a ``KnownMerchant`` to ``KNOWN_MERCHANTS`` with its
spellings. Matching is done on normalized text, so you do not need to list
hamza or taa-marbuta variants.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import lru_cache
from typing import Optional, Sequence

from ..schemas import MerchantField
from ..text_normalize import letter_count, normalize_for_matching, normalize_text
from .amounts import find_money_tokens
from .dates import line_has_date
from .keywords import (
    AMOUNT_KINDS,
    KIND_FOOTER,
    KIND_HEADER_NOISE,
    KIND_ITEM_COUNT,
    KIND_PAYMENT,
    classify_line,
    is_column_header,
)

try:  # rapidfuzz is ~10x faster, but optional.
    from rapidfuzz import fuzz as _rapidfuzz  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover - depends on the environment
    _rapidfuzz = None

HEADER_SEARCH_LINES = 8
MIN_NAME_LINE_CONFIDENCE = 0.45
SHORT_ALIAS_LENGTH = 3  # aliases this short must match a whole token exactly

# Lines made only of a food description ("دجاج البروست", "Broasted Chicken")
# are a slogan under/over the logo, not the shop's name: the name line next
# to them wins ("البركة"). Used only when another name-like line exists.
DESCRIPTOR_WORDS = (
    "دجاج", "الدجاج", "فراخ", "الفراخ", "بروست", "البروست", "بروستد", "مشويات", "مأكولات", "ماكولات", "بحرية",
    "broasted", "chicken", "fried", "grill", "grills", "seafood", "food", "foods", "and", "w",
)
_DESCRIPTOR_NORMALIZED = None

_PHONE_RE = re.compile(r"(?<!\d)(?:\+?20\s?)?0\d{1,2}[\s-]?\d{7,8}(?!\d)|(?<!\d)1\d{4}(?!\d)")


@dataclass(frozen=True)
class KnownMerchant:
    """A merchant we can recognize by name."""

    name: str
    aliases: tuple[str, ...]
    category: str


KNOWN_MERCHANTS: list[KnownMerchant] = [
    # --- Supermarkets & groceries ---
    KnownMerchant("Carrefour", ("Carrefour", "Carrefour Egypt", "كارفور", "كارفور مصر"), "Groceries"),
    KnownMerchant("Seoudi", ("Seoudi", "Seoudi Market", "سعودي ماركت", "أسواق سعودي"), "Groceries"),
    KnownMerchant("Spinneys", ("Spinneys", "سبينيس", "سبينس"), "Groceries"),
    KnownMerchant("Metro Market", ("Metro Market", "Metro Markets", "مترو ماركت"), "Groceries"),
    KnownMerchant("Hyper One", ("Hyper One", "HyperOne", "هايبر وان"), "Groceries"),
    KnownMerchant("Gourmet Egypt", ("Gourmet Egypt", "Gourmet", "جورميه"), "Groceries"),
    KnownMerchant("Kazyon", ("Kazyon", "كازيون"), "Groceries"),
    KnownMerchant("Kheir Zaman", ("Kheir Zaman", "خير زمان"), "Groceries"),
    KnownMerchant("Oscar Grand Stores", ("Oscar Grand Stores", "Oscar Stores", "أوسكار جراند ستورز"), "Groceries"),
    KnownMerchant("Fathalla", ("Fathalla", "Fathalla Market", "فتح الله", "فتح الله ماركت"), "Groceries"),
    KnownMerchant("Ragab Sons", ("Ragab Sons", "Awlad Ragab", "أولاد رجب"), "Groceries"),
    KnownMerchant("Panda", ("Panda", "Panda Hypermarket", "باندا"), "Groceries"),
    KnownMerchant("Lulu Hypermarket", ("Lulu Hypermarket", "Lulu", "لولو", "لولو هايبر ماركت"), "Groceries"),
    KnownMerchant("Zahran Market", ("Zahran Market", "Zahran", "زهران ماركت"), "Groceries"),
    KnownMerchant("Alfa Market", ("Alfa Market", "ألفا ماركت"), "Groceries"),
    KnownMerchant("Breadfast", ("Breadfast", "بريدفاست"), "Groceries"),
    # --- Pharmacies ---
    KnownMerchant("El Ezaby Pharmacy", ("El Ezaby", "Ezaby", "El Ezaby Pharmacy", "صيدليات العزبي", "العزبي"), "Health & Pharmacy"),
    KnownMerchant("Seif Pharmacies", ("Seif Pharmacies", "Seif Pharmacy", "صيدليات سيف"), "Health & Pharmacy"),
    KnownMerchant("19011 Pharmacies", ("19011", "Pharmacy 19011", "صيدليات 19011"), "Health & Pharmacy"),
    KnownMerchant("Misr Pharmacies", ("Misr Pharmacies", "صيدليات مصر"), "Health & Pharmacy"),
    KnownMerchant("Roshdy Pharmacies", ("Roshdy Pharmacies", "Roshdy", "صيدليات رشدي"), "Health & Pharmacy"),
    # --- Telecom ---
    KnownMerchant("Vodafone", ("Vodafone", "Vodafone Egypt", "فودافون", "فودافون مصر"), "Utilities & Telecom"),
    KnownMerchant("Orange", ("Orange", "Orange Egypt", "أورنج", "اورانج مصر"), "Utilities & Telecom"),
    KnownMerchant("Etisalat", ("Etisalat", "e&", "e& Egypt", "اتصالات", "اتصالات مصر"), "Utilities & Telecom"),
    KnownMerchant("WE", ("WE", "Telecom Egypt", "وي", "المصرية للاتصالات"), "Utilities & Telecom"),
    # --- Transport, delivery & fuel ---
    KnownMerchant("Uber", ("Uber", "أوبر"), "Transport & Fuel"),
    KnownMerchant("Careem", ("Careem",), "Transport & Fuel"),
    KnownMerchant("Talabat", ("Talabat", "طلبات"), "Dining & Cafes"),
    KnownMerchant("Shell", ("Shell", "Shell Egypt", "شل", "شل مصر"), "Transport & Fuel"),
    KnownMerchant("TotalEnergies", ("TotalEnergies", "Total Energies", "توتال", "توتال إنرجيز"), "Transport & Fuel"),
    KnownMerchant("Wataniya", ("Wataniya", "Wataniya Petroleum", "وطنية", "الوطنية للبترول"), "Transport & Fuel"),
    KnownMerchant("Misr Petroleum", ("Misr Petroleum", "مصر للبترول"), "Transport & Fuel"),
    KnownMerchant("Chillout", ("Chillout", "Chill Out", "تشيل أوت"), "Transport & Fuel"),
    KnownMerchant("Emarat Misr", ("Emarat Misr", "إمارات مصر"), "Transport & Fuel"),
    # --- Restaurants & cafes ---
    KnownMerchant("Mo'men", ("Mo'men", "Momen", "مؤمن"), "Dining & Cafes"),
    KnownMerchant("Cook Door", ("Cook Door", "Cookdoor", "كوك دور"), "Dining & Cafes"),
    KnownMerchant("KFC", ("KFC", "كنتاكي"), "Dining & Cafes"),
    KnownMerchant("McDonald's", ("McDonald's", "McDonalds", "ماكدونالدز"), "Dining & Cafes"),
    KnownMerchant("Hardee's", ("Hardee's", "Hardees", "هارديز"), "Dining & Cafes"),
    KnownMerchant("Pizza Hut", ("Pizza Hut", "بيتزا هت"), "Dining & Cafes"),
    KnownMerchant("Starbucks", ("Starbucks", "ستاربكس"), "Dining & Cafes"),
    KnownMerchant("Costa Coffee", ("Costa Coffee", "Costa", "كوستا"), "Dining & Cafes"),
    KnownMerchant("Cilantro", ("Cilantro", "سيلانترو"), "Dining & Cafes"),
    KnownMerchant("Beano's", ("Beano's", "Beanos", "بينوز"), "Dining & Cafes"),
    KnownMerchant("Buffalo Burger", ("Buffalo Burger", "بافلو برجر"), "Dining & Cafes"),
    KnownMerchant("Koshary Abou Tarek", ("Koshary Abou Tarek", "Abou Tarek", "كشري أبو طارق"), "Dining & Cafes"),
    KnownMerchant("Domino's Pizza", ("Domino's", "Dominos", "Domino's Pizza", "دومينوز"), "Dining & Cafes"),
    # --- Electronics ---
    KnownMerchant("B.TECH", ("B.TECH", "BTECH", "B Tech", "بي تك"), "Shopping & Electronics"),
    KnownMerchant("Raya", ("Raya", "Raya Shop", "راية", "راية شوب"), "Shopping & Electronics"),
    KnownMerchant("2B", ("2B", "2B Egypt", "تو بي"), "Shopping & Electronics"),
    KnownMerchant("Tradeline", ("Tradeline", "تريدلاين"), "Shopping & Electronics"),
    # --- Clothing ---
    KnownMerchant("LC Waikiki", ("LC Waikiki", "LCW", "ال سي وايكيكي"), "Clothing"),
    KnownMerchant("Town Team", ("Town Team", "تاون تيم"), "Clothing"),
    KnownMerchant("Defacto", ("Defacto", "DeFacto", "ديفاكتو"), "Clothing"),
    # --- Entertainment & education ---
    KnownMerchant("VOX Cinemas", ("VOX Cinemas", "VOX", "فوكس سينما"), "Entertainment"),
    KnownMerchant("Diwan Bookstore", ("Diwan Bookstore", "Diwan", "مكتبة ديوان"), "Education"),
    KnownMerchant("Samir & Aly", ("Samir & Aly", "Samir and Aly", "سمير وعلي"), "Education"),
]


def similarity(a: str, b: str) -> float:
    """Similarity between two strings in [0, 1] (rapidfuzz if installed, else difflib)."""
    if not a or not b:
        return 0.0
    if _rapidfuzz is not None:
        return float(_rapidfuzz.ratio(a, b)) / 100.0
    return SequenceMatcher(None, a, b).ratio()


def _letterize(text: str) -> str:
    """Undo common OCR digit-for-letter swaps inside Latin words (CARREF0UR -> carrefour)."""
    def _fix(match: re.Match[str]) -> str:
        word = match.group(0)
        if not re.search(r"[a-z]", word):
            return word  # pure numbers like "19011" stay as they are
        return word.replace("0", "o").replace("1", "l").replace("5", "s")

    return re.sub(r"[a-z0-9]+", _fix, text)


@lru_cache(maxsize=1)
def _alias_index() -> tuple[tuple[str, KnownMerchant], ...]:
    """All (normalized alias, merchant) pairs, computed once."""
    pairs = []
    for merchant in KNOWN_MERCHANTS:
        for alias in merchant.aliases:
            pairs.append((normalize_for_matching(alias), merchant))
    return tuple(pairs)


# Generic words shared by many shop names. They are ignored in FUZZY matching,
# otherwise "Dr. Hany Pharmacy" would look 80% similar to "Seif Pharmacy".
GENERIC_NAME_WORDS = {
    normalize_for_matching(word) for word in (
        "pharmacy", "pharmacies", "market", "markets", "supermarket", "hypermarket", "egypt", "shop", "store",
        "stores", "cafe", "coffee", "restaurant", "grill", "center", "centre", "mobile", "el", "al", "the",
        "petroleum", "petrol", "oil", "gas", "station", "trade", "trading", "enterprise", "company", "co",
        "group", "international", "sdn", "bhd", "llc", "ltd", "inc", "شركة",
        # (Arabic "للبترول" stays distinctive: OCR often damages "مصر" -> "فصر", and
        # the full Arabic name is what still identifies Misr Petroleum.)
        "صيدلية", "صيدليات", "ماركت", "سوبر", "هايبر", "مصر", "شوب", "كافيه", "مطعم", "مشويات", "سنتر", "أسواق",
    )
}


def _distinctive(text: str) -> str:
    """Drop generic words; keep the text unchanged if nothing would remain."""
    words = [word for word in text.split() if word.strip(".") not in GENERIC_NAME_WORDS]
    return " ".join(words) if words else text


def _alias_score(line: str, alias: str) -> float:
    """How well a normalized line matches one normalized alias (0-1)."""
    tokens = line.split()
    if len(alias) <= SHORT_ALIAS_LENGTH:
        # Very short names ("WE", "2B", "KFC") would fuzzy-match almost
        # anything, so they must appear as a whole token on a short line.
        return 1.0 if alias in tokens and len(tokens) <= 3 else 0.0
    boundary = r"(?<![a-z0-9\u0600-\u06ff])" + re.escape(alias) + r"(?![a-z0-9\u0600-\u06ff])"
    if re.search(boundary, line):
        return 1.0
    core_alias = _distinctive(alias)
    if len(core_alias.replace(" ", "")) <= SHORT_ALIAS_LENGTH:
        return 0.0  # only a tiny distinctive part left: too risky to fuzzy-match
    if any(ch.isdigit() for ch in core_alias):
        return 0.0  # numbers ("19011") only count as an exact match: "019011" is a phone number
    core_score = _best_window_similarity(_distinctive(line).split(), core_alias)
    if len(core_alias.replace(" ", "")) <= 4 and core_score < 0.9:
        return 0.0  # short names ("اوبر") need a near-exact match: "اكتوبر" is 80% similar
    if len(core_alias.replace(" ", "")) <= 6 and core_score < 0.95:
        # 5-6 letter names are too easy to hit by accident: "Panda" ~ "Pandan"
        # (a street), "Shell" ~ "Sell", "Beano's" ~ "Bens". OCR digit swaps
        # (SHE11) are already undone before this point.
        return 0.0
    if core_alias == alias:
        return core_score
    # The alias has generic words ("Misr Pharmacies"): blend the distinctive
    # part with the full name, so "Misr Petroleum" does not count as a
    # perfect match for "Misr Pharmacies".
    full_score = _best_window_similarity(tokens, alias)
    return 0.6 * core_score + 0.4 * full_score


def _best_window_similarity(tokens: list[str], target: str) -> float:
    """Best similarity between ``target`` and any run of nearby tokens."""
    best = 0.0
    count = len(target.split())
    for window in {max(1, count - 1), count, count + 1}:
        for start in range(0, max(1, len(tokens) - window + 1)):
            chunk = " ".join(tokens[start:start + window])
            if not chunk:
                continue
            best = max(best, similarity(chunk, target), similarity(chunk.replace(" ", ""), target.replace(" ", "")))
    return best


def match_known_merchant(text: str, threshold: float = 0.80) -> Optional[tuple[KnownMerchant, float]]:
    """Return ``(merchant, score)`` for the best dictionary match of one line, or None."""
    line = normalize_for_matching(text)
    variants = {line, _letterize(line)}
    best: Optional[tuple[KnownMerchant, float]] = None
    for alias, merchant in _alias_index():
        score = max(_alias_score(variant, alias) for variant in variants)
        if score >= threshold and (best is None or score > best[1]):
            best = (merchant, score)
    return best


def get_merchant_category(name: Optional[str]) -> Optional[str]:
    """Category of a known merchant by its canonical name or alias."""
    if not name:
        return None
    match = match_known_merchant(name, threshold=0.9)
    return match[0].category if match else None


def _header_region(lines: Sequence[str]) -> int:
    """Number of top lines to search: stop at the first priced item or total line."""
    limit = min(HEADER_SEARCH_LINES, len(lines))
    for index in range(limit):
        line_class = classify_line(lines[index])
        if line_class.kind in AMOUNT_KINDS or line_class.kind == KIND_PAYMENT:
            return max(1, index)
        tokens = find_money_tokens(lines[index])
        if any(token.has_decimals for token in tokens) and letter_count(lines[index]) >= 2:
            return max(1, index)  # first item line: the header is above it
    return limit


_REGISTRATION_RE = re.compile(r"\(?\b\d{3,}[- ]?[a-z]\b\)?|\(\s*co\.?\s*(?:no|reg)[^)]*\)?", re.IGNORECASE)


def _clean_name(text: str) -> str:
    """Trim decoration ('*** Name ***') and company registration numbers ('(1070687-M')."""
    cleaned = normalize_text(text)
    cleaned = _REGISTRATION_RE.sub(" ", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    cleaned = re.sub(r"^[\W_]+|[\W_(]+$", "", cleaned)
    return cleaned.strip()


# Words that make a header line an address, not the shop name.
ADDRESS_WORDS = (
    "jalan", "jln", "lot", "taman", "lorong", "persiaran", "kawasan", "bandar", "street", "st", "road", "rd",
    "avenue", "ave", "floor", "flr", "level", "lvl", "building", "bldg", "block", "blk", "tower", "suite",
    "unit", "plaza", "mall", "district", "postcode", "p.o. box",
    "شارع", "ش", "طريق", "ميدان", "عمارة", "عماره", "برج", "الدور", "محافظة", "محافظه", "مول", "حي", "مدينة",
)
_ADDRESS_RE = None


def _is_address_line(text: str) -> bool:
    """'LOT P.T. 2811, JALAN ANGSA', '3RD FLR, AEON...', '15 شارع التحرير'."""
    global _ADDRESS_RE
    if _ADDRESS_RE is None:
        words = "|".join(re.escape(normalize_for_matching(word)) for word in ADDRESS_WORDS)
        _ADDRESS_RE = re.compile(r"(?<![a-z\u0621-\u064a])(?:" + words + r")(?![a-z\u0621-\u064a])")
    normalized = normalize_for_matching(text)
    if not _ADDRESS_RE.search(normalized):
        return False
    # An address word plus a number or a comma ("No. 18 & 19, Taman City").
    return bool(re.search(r"\d", normalized) or "," in text or "،" in text)


def _looks_like_name(text: str) -> bool:
    """Header-heuristic test: is this line plausibly a shop name?"""
    letters = letter_count(text)
    if letters < 3:
        return False
    # OCR garbage from a logo ("oO جم") is made of 1-2 letter fragments; a
    # real name has at least one word of three letters or more.
    if not any(letter_count(word) >= 3 for word in normalize_text(text).split()):
        return False
    symbols = sum(1 for ch in normalize_text(text) if not ch.isalnum() and not ch.isspace() and ch not in "&'.-")
    if symbols >= letters:
        return False
    # Registration numbers ("(519537-X)") are not part of the name: do not
    # let their digits make "99 SPEED MART S/B (519537-X)" look like a number line.
    digits = sum(ch.isdigit() for ch in _clean_name(text))
    if digits / float(letters + digits) >= 0.3:
        return False
    line_class = classify_line(text)
    if line_class.all_kinds & ({KIND_HEADER_NOISE, KIND_PAYMENT, KIND_FOOTER, KIND_ITEM_COUNT} | AMOUNT_KINDS):
        return False
    if is_column_header(text) or line_has_date(text) or _PHONE_RE.search(normalize_text(text)):
        return False
    if _is_address_line(text):
        return False
    if any(token.has_decimals for token in find_money_tokens(text)):
        return False
    return True


def _is_descriptor_line(text: str) -> bool:
    """True if every word of the line is a generic food description."""
    global _DESCRIPTOR_NORMALIZED
    if _DESCRIPTOR_NORMALIZED is None:
        _DESCRIPTOR_NORMALIZED = {normalize_for_matching(word) for word in DESCRIPTOR_WORDS}
    words = [word for word in re.split(r"[^\w]+", normalize_for_matching(text)) if word]
    return bool(words) and all(word in _DESCRIPTOR_NORMALIZED for word in words)


def extract_merchant(
    lines: Sequence[str],
    line_confidences: Optional[Sequence[float]] = None,
    fuzzy_threshold: float = 0.80,
) -> MerchantField:
    """Detect the merchant from the top of the receipt.

    Returns a ``MerchantField`` with ``source`` = ``dictionary``,
    ``header_line`` or ``none``. ``category_hint`` is set for dictionary hits.
    """
    if not lines:
        return MerchantField(source="none", needs_review=True)
    region = _header_region(lines)

    def factor(index: int) -> float:
        if not line_confidences or index >= len(line_confidences):
            return 1.0
        return 0.6 + 0.4 * max(0.0, min(1.0, float(line_confidences[index])))

    best: Optional[tuple[KnownMerchant, float, int]] = None
    for index in range(region):
        text = lines[index]
        # Date and phone lines are never the shop name (and month names can
        # look like merchants: "أكتوبر" vs "أوبر").
        if line_has_date(text) or _PHONE_RE.search(normalize_text(text)) or _is_address_line(text):
            continue
        match = match_known_merchant(text, fuzzy_threshold)
        if match is None:
            continue
        # Slight preference for higher lines: the name is normally first.
        adjusted = match[1] - 0.01 * index
        if best is None or adjusted > best[1]:
            best = (match[0], adjusted, index)
    if best is not None:
        merchant, score, index = best
        confidence = (0.55 + 0.42 * min(1.0, score + 0.01 * index)) * factor(index)
        return MerchantField(
            value=merchant.name,
            confidence=min(confidence, 0.99),
            source="dictionary",
            needs_review=True,
            line_index=index,
            category_hint=merchant.category,
        )

    def readable(index: int) -> bool:
        # A header line the OCR engine itself was unsure about (< 0.45) is
        # usually noise from a logo or a fold; better no name than a wrong one.
        return not line_confidences or index >= len(line_confidences) or float(line_confidences[index]) >= MIN_NAME_LINE_CONFIDENCE

    name_like = [index for index in range(region) if readable(index) and _looks_like_name(lines[index])]
    proper = [index for index in name_like if not _is_descriptor_line(lines[index])]
    if name_like:
        index = (proper or name_like)[0]
        base = 0.75 if index <= 2 else 0.6  # names are near the very top
        return MerchantField(
            value=_clean_name(lines[index]),
            confidence=base * factor(index),
            source="header_line",
            needs_review=True,
            line_index=index,
        )
    return MerchantField(value=None, confidence=0.0, source="none", needs_review=True)
