"""Detect whether receipt text is Arabic, English or mixed."""

from __future__ import annotations

from typing import Sequence

from ..text_normalize import count_scripts

ARABIC_RATIO = 0.80
LATIN_RATIO = 0.80


def detect_language(lines: Sequence[str]) -> str:
    """Return ``"ar"``, ``"en"``, ``"mixed"`` or ``"unknown"``.

    We count letters only (digits and punctuation are shared by both
    scripts). At least 80% Arabic letters means ``ar``, at least 80% Latin
    letters means ``en``, anything in between is ``mixed``.
    """
    arabic = 0
    latin = 0
    for line in lines:
        a, l = count_scripts(line)
        arabic += a
        latin += l
    total = arabic + latin
    if total < 3:
        return "unknown"
    if arabic / total >= ARABIC_RATIO:
        return "ar"
    if latin / total >= LATIN_RATIO:
        return "en"
    return "mixed"
