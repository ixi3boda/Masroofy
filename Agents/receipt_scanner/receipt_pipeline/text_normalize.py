"""Text normalization for Arabic and English receipt text.

There are two forms of every line:

* **display form** (``normalize_text``): digits converted to ASCII and spacing
  cleaned, but letters untouched. This is what we show the user.
* **matching form** (``normalize_for_matching``): additionally removes Arabic
  diacritics, unifies letter variants (أ/إ/آ -> ا, ة -> ه ...) and lowercases
  Latin. This is only used to *compare* text with keywords and merchants.
"""

from __future__ import annotations

import re
from typing import Optional

# Arabic-Indic digits ٠-٩ (U+0660-U+0669) and Eastern Arabic / Persian digits
# ۰-۹ (U+06F0-U+06F9) both map to 0-9.
_DIGIT_TABLE = {ord(ch): str(i) for i, ch in enumerate("٠١٢٣٤٥٦٧٨٩")}
_DIGIT_TABLE.update({ord(ch): str(i) for i, ch in enumerate("۰۱۲۳۴۵۶۷۸۹")})
_DIGIT_TABLE[ord("٫")] = "."   # Arabic decimal separator
_DIGIT_TABLE[ord("٬")] = None  # Arabic thousands separator: drop it
_DIGIT_TABLE[ord("،")] = ","   # Arabic comma
_DIGIT_TABLE[ord("٪")] = "%"  # Arabic percent sign ٪

# Tashkeel (short vowel marks), Quranic marks and superscript alef. They carry
# no meaning for matching and OCR outputs them inconsistently.
_DIACRITICS_RE = re.compile("[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed]")
_TATWEEL = "ـ"  # ـ  (decorative stretching)

_LETTER_MAP = str.maketrans({
    "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا",
    "ى": "ي",
    "ة": "ه",
    "ؤ": "و",
    "ئ": "ي",
})

# Invisible direction marks that some OCR engines and copy/paste insert.
_BIDI_MARKS_RE = re.compile("[\u200e\u200f\u202a-\u202e\u2066-\u2069\ufeff]")
_SPACES_RE = re.compile(r"\s+")

ARABIC_LETTER_RE = re.compile("[ء-غف-يٱ-ۓۺ-\u06ff]")
LATIN_LETTER_RE = re.compile("[A-Za-z]")


def normalize_digits(text: str) -> str:
    """Convert Arabic-Indic/Persian digits and Arabic separators to ASCII.

    >>> normalize_digits("٢٥٠٫٥٠")
    '250.50'
    """
    return text.translate(_DIGIT_TABLE)


def normalize_text(text: str) -> str:
    """Display-safe cleanup: ASCII digits, no direction marks, single spaces."""
    if not text:
        return ""
    text = normalize_digits(text)
    text = _BIDI_MARKS_RE.sub("", text)
    text = text.replace(_TATWEEL, "")
    return _SPACES_RE.sub(" ", text).strip()


def clean_ocr_text(text: str) -> str:
    """Remove invisible direction marks OCR engines add, and collapse spaces.

    Unlike ``normalize_text`` this keeps the digits exactly as recognized, so
    the user sees what was printed.
    """
    if not text:
        return ""
    return _SPACES_RE.sub(" ", _BIDI_MARKS_RE.sub("", text)).strip()


def strip_diacritics(text: str) -> str:
    """Remove Arabic tashkeel and tatweel."""
    return _DIACRITICS_RE.sub("", text).replace(_TATWEEL, "")


def normalize_for_matching(text: str) -> str:
    """Aggressive normalization used ONLY for comparing text.

    Steps: ASCII digits, remove diacritics/tatweel, unify alef/yaa/taa
    marbuta/hamza forms, lowercase Latin, collapse whitespace.

    >>> normalize_for_matching("الإجمالـــي")
    'الاجمالي'
    """
    if not text:
        return ""
    text = normalize_text(text)
    text = strip_diacritics(text)
    text = text.translate(_LETTER_MAP)
    text = text.lower()
    return _SPACES_RE.sub(" ", text).strip()


# Characters OCR commonly confuses with digits. They are fixed ONLY inside
# tokens that are otherwise numeric, so words like "Oil" or "Sale" are safe.
_CONFUSABLE_TO_DIGIT = {"O": "0", "o": "0", "l": "1", "I": "1", "|": "1", "S": "5"}
# A token made only of digits, confusable letters and separators.
_NUMERIC_LIKE_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9])[0-9OolIS|][0-9OolIS|.,]*(?![A-Za-z0-9])")


def fix_numeric_ocr_confusions(text: str) -> str:
    """Fix letter/digit mix-ups such as ``1O.5O`` -> ``10.50`` inside numeric tokens.

    A token is changed only if it already contains at least one real digit and
    real digits outnumber the confusable letters, so "SO" or "Oil" are left
    alone. Each confusable letter must also touch a digit or separator.
    """

    def _fix(match: re.Match[str]) -> str:
        token = match.group(0)
        digits = sum(ch.isdigit() for ch in token)
        letters = sum(ch in _CONFUSABLE_TO_DIGIT for ch in token)
        if digits == 0 or letters == 0:
            return token  # Nothing to fix, or no evidence this is a number.
        if letters > digits:
            return token  # Mostly letters: more likely a word than a number.
        chars = list(token)
        for i, ch in enumerate(chars):
            if ch in _CONFUSABLE_TO_DIGIT:
                left = chars[i - 1] if i > 0 else ""
                right = chars[i + 1] if i + 1 < len(chars) else ""
                # Only replace when a neighbour is a digit or a decimal separator.
                if left[:1].isdigit() or right[:1].isdigit() or left in ".," or right in ".,":
                    chars[i] = _CONFUSABLE_TO_DIGIT[ch]
        return "".join(chars)

    return _NUMERIC_LIKE_TOKEN_RE.sub(_fix, text)


def parse_number(token: str) -> Optional[float]:
    """Turn a numeric string into a float, resolving ``,`` vs ``.`` ambiguity.

    Rules (in order):
    * ``1,234.50`` / ``1.234,50``: the LAST separator is the decimal point.
    * ``1234,50``: a single comma followed by exactly 1-2 digits is a decimal
      comma (common when OCR misreads ``.`` as ``,``).
    * ``1,234``: a comma followed by exactly 3 digits is a thousands separator.
    * ``1 234.50``: spaces between digit groups are removed.

    Returns None if the token has no digits.
    """
    if token is None:
        return None
    token = normalize_digits(token).strip().replace(" ", "").replace(" ", "")
    token = token.strip(".,")
    if not token or not any(ch.isdigit() for ch in token):
        return None
    has_dot = "." in token
    has_comma = "," in token
    try:
        if has_dot and has_comma:
            if token.rfind(".") > token.rfind(","):
                return float(token.replace(",", ""))
            return float(token.replace(".", "").replace(",", "."))
        if has_comma:
            parts = token.split(",")
            if len(parts) == 2 and 1 <= len(parts[1]) <= 2:
                return float(parts[0] + "." + parts[1])
            if all(len(p) == 3 for p in parts[1:]):
                return float("".join(parts))
            return float(token.replace(",", "."))
        if has_dot:
            parts = token.split(".")
            if len(parts) > 2:
                # "1.234.567" thousands dots, or "1.234.50" -> last one is decimal.
                if len(parts[-1]) == 3:
                    return float("".join(parts))
                return float("".join(parts[:-1]) + "." + parts[-1])
            return float(token)
        return float(token)
    except ValueError:
        return None


def count_scripts(text: str) -> tuple[int, int]:
    """Return ``(arabic_letter_count, latin_letter_count)`` for ``text``."""
    return len(ARABIC_LETTER_RE.findall(text)), len(LATIN_LETTER_RE.findall(text))


def has_arabic(text: str) -> bool:
    """True if the text contains at least one Arabic letter."""
    return ARABIC_LETTER_RE.search(text) is not None


def letter_count(text: str) -> int:
    """Number of Arabic or Latin letters in ``text``."""
    arabic, latin = count_scripts(text)
    return arabic + latin
