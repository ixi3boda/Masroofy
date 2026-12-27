"""Consonant skeletons that let an Arabic-script word match a Latin brand name.

WHY: Whisper often writes an English brand in Arabic letters, and not always the spelling in our
alias list: "Cilantro" -> "سلوانترا", "Starbucks" -> "استرقس", "Talabat" -> "تلبات". Character
similarity between scripts is meaningless, but the CONSONANTS survive transliteration well. Both
sides are reduced to a skeleton of consonant classes (vowels, و/ي/ا, ه/ح/ع dropped; sounds that
Arabic writes with one letter merged: p=b, v=f, g=j=k=q, z=s), then compared.

Examples: "سلوانترا" -> SLNTR == "cilantro" -> SLNTR;  "استرقس" -> STRKS vs "starbucks" -> STRBKS
(one edit apart).
"""
from __future__ import annotations

import re

_LATIN_DIGRAPHS = (("ph", "f"), ("sh", "s"), ("ch", "s"), ("th", "t"), ("ck", "k"), ("qu", "k"), ("gh", "k"),
                   ("x", "ks"))
_LATIN_CLASS = {
    "b": "B", "p": "B", "t": "T", "d": "D", "s": "S", "z": "S", "c": "K", "k": "K", "q": "K", "g": "K", "j": "K",
    "f": "F", "v": "F", "l": "L", "m": "M", "n": "N", "r": "R",
}
_ARABIC_CLASS = {
    "ب": "B", "پ": "B", "ت": "T", "ط": "T", "ث": "S", "ج": "K", "چ": "K", "خ": "K", "د": "D", "ض": "D",
    "ذ": "S", "ر": "R", "ز": "S", "س": "S", "ش": "S", "ص": "S", "ظ": "S", "غ": "K", "ف": "F", "ڤ": "F",
    "ق": "K", "ك": "K", "گ": "K", "ل": "L", "م": "M", "ن": "N",
}


def _collapse(classes: list[str]) -> str:
    out: list[str] = []
    for c in classes:
        if not out or out[-1] != c:
            out.append(c)
    return "".join(out)


def latin_skeleton(word: str) -> str:
    w = re.sub(r"[^a-z]", "", word.lower())
    for a, b in _LATIN_DIGRAPHS:
        w = w.replace(a, b)
    w = re.sub(r"c(?=[eiy])", "s", w)  # soft c: "cilantro", "cinnabon"
    return _collapse([_LATIN_CLASS[ch] for ch in w if ch in _LATIN_CLASS])


def arabic_skeleton(word: str) -> str:
    return _collapse([_ARABIC_CLASS[ch] for ch in word if ch in _ARABIC_CLASS])


def skeleton(word: str) -> str:
    """Skeleton of a word in either script (mixed words keep both parts)."""
    return _collapse(list(arabic_skeleton(word) + latin_skeleton(word)))


def edit_distance(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


# Short skeletons match far too many unrelated words ("زوري" ZR would be "Zara", but also "Zero"...).
MIN_EXACT_LEN = 4
MIN_FUZZY_LEN = 5


def skeleton_match(a: str, b: str) -> bool:
    """True when two skeletons are the same, or one edit apart when both are long."""
    if not a or not b:
        return False
    if a == b:
        return len(a) >= MIN_EXACT_LEN
    if min(len(a), len(b)) < MIN_FUZZY_LEN or abs(len(a) - len(b)) > 1:
        return False
    return edit_distance(a, b) <= 1
