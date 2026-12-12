"""Currency detection. Most receipts in this project are Egyptian, so the
default is EGP when no currency mark is printed."""

from __future__ import annotations

import re
from collections import Counter
from typing import Sequence

from ..schemas import CurrencyField
from ..text_normalize import normalize_for_matching

# Patterns run on the *matching form* of the text (lowercase, alef unified).
# Arabic short forms like "جم" need explicit "not part of a longer Arabic word"
# guards, otherwise "جميل" (beautiful) would count as Egyptian pounds.
_AR = "\u0600-\u06ff"
CURRENCY_PATTERNS: dict[str, list[str]] = {
    "EGP": [
        r"(?<![a-z])egp(?![a-z])",
        r"ج\s?\.\s?م",
        rf"(?<![{_AR}])جم(?![{_AR}])",
        r"جنيه|جنية",
        r"(?<![a-z])l\.?e\.?(?![a-z])",
        r"e£",
        r"(?<!e)£",
    ],
    "USD": [r"\$", r"(?<![a-z])usd(?![a-z])", r"دولار"],
    "EUR": [r"€", r"(?<![a-z])eur(?![a-z])", r"يورو"],
    "SAR": [r"(?<![a-z])sar(?![a-z])", r"ر\s?\.\s?س", r"ريال"],
    "AED": [r"(?<![a-z])aed(?![a-z])", rf"د\s?\.\s?ا(?![{_AR}])", r"درهم"],
}
# A lone "$" or "€" is weak evidence: OCR sometimes reads "S", "5" or an
# Arabic letter as "$". A foreign currency seen ONLY through its symbol is
# kept but flagged for review (confidence below the 0.60 threshold).
SYMBOL_PATTERNS = {r"\$", r"€"}
SYMBOL_ONLY_CONFIDENCE = 0.55
_COMPILED = {code: [re.compile(p) for p in patterns] for code, patterns in CURRENCY_PATTERNS.items()}


def detect_currency(lines: Sequence[str], default_currency: str = "EGP") -> CurrencyField:
    """Count currency marks across all lines and return the most frequent one.

    Returns ``source="detected"`` with high confidence when exactly one
    currency appears, lower confidence when several compete, and the default
    (``source="default"``) when nothing is printed.
    """
    counts: Counter[str] = Counter()
    word_counts: Counter[str] = Counter()  # matches that are not a bare symbol
    for line in lines:
        text = normalize_for_matching(line)
        for code, patterns in _COMPILED.items():
            for pattern in patterns:
                found = len(pattern.findall(text))
                counts[code] += found
                if pattern.pattern not in SYMBOL_PATTERNS:
                    word_counts[code] += found
    counts = Counter({code: n for code, n in counts.items() if n > 0})
    if not counts:
        return CurrencyField(value=default_currency, confidence=0.5, source="default", needs_review=True)
    ranked = counts.most_common()
    best_code, best_count = ranked[0]
    if len(ranked) == 1:
        confidence = 0.95 if best_count >= 2 else 0.88
    else:
        share = best_count / float(sum(counts.values()))
        confidence = 0.5 + 0.4 * share
    if best_code != default_currency and word_counts[best_code] == 0:
        confidence = min(confidence, SYMBOL_ONLY_CONFIDENCE)
    return CurrencyField(value=best_code, confidence=confidence, source="detected", needs_review=False)
