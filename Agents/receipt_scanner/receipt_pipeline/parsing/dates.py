"""Date and time extraction, returning ISO 8601 (``YYYY-MM-DD``) dates.

Egypt writes dates day-first (14/03/2026), so ``DMY`` is the default order.
When both the first and second numbers are <= 12 (e.g. 03/04/2026) the date
is ambiguous: we follow the configured order but lower the confidence and
mark it ``ambiguous`` so the app asks the user to confirm it.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from typing import Optional, Sequence

from ..schemas import DateField
from ..text_normalize import normalize_for_matching
from .keywords import DATE_LABEL_KEYWORDS, find_keywords, month_lookup

MIN_YEAR = 2000

_MONTHS = month_lookup()
# Longest names first so "September" is tried before "Sep".
_MONTH_ALTERNATION = "|".join(sorted((re.escape(name) for name in _MONTHS), key=len, reverse=True))

# Numeric dates: 14/03/2026, 14-03-26, 2026.03.14. Separators may have spaces
# around them because OCR sometimes inserts one.
_NUMERIC_DATE_RE = re.compile(r"(?<![\d.])(\d{1,4})\s?([/\-.])\s?(\d{1,2})\s?\2\s?(\d{1,4})(?![\d])")
# 14 Mar 2026, 14-Mar-2026, 14 مارس 2026, 14th March 2026
_DAY_MONTH_YEAR_RE = re.compile(
    r"(?<!\d)(\d{1,2})(?:st|nd|rd|th)?[\s\-/.,]*(" + _MONTH_ALTERNATION + r")(?![a-z\u0600-\u06ff])[\s\-/.,]*(\d{4}|\d{2})(?!\d)"
)
# March 14, 2026 / Mar 14 2026
_MONTH_DAY_YEAR_RE = re.compile(
    r"(?<![a-z\u0600-\u06ff])(" + _MONTH_ALTERNATION + r")[\s\-/.]*(\d{1,2})(?:st|nd|rd|th)?,?[\s\-/.]*(\d{4})(?!\d)"
)
# 2026 مارس 14 (what OCR sometimes outputs for right-to-left Arabic dates)
_YEAR_MONTH_DAY_RE = re.compile(
    r"(?<!\d)(\d{4})[\s\-/.,]*(" + _MONTH_ALTERNATION + r")(?![a-z\u0600-\u06ff])[\s\-/.,]*(\d{1,2})(?!\d)"
)
# 14:32, 14:32:05, 2:05 pm, 2:05 م
_TIME_RE = re.compile(r"(?<!\d)([01]?\d|2[0-3]):([0-5]\d)(?::([0-5]\d))?(?!\d)\s*(am|pm|a\.m\.|p\.m\.|ص|م(?![\u0600-\u06ff]))?")


@dataclass
class DateCandidate:
    """One possible date found in the text."""

    date: dt.date
    line_index: int
    score: float
    ambiguous: bool
    pattern: str
    time: Optional[str] = None


@dataclass
class DateExtraction:
    """Result of ``extract_date`` with the reasoning behind it."""

    field: DateField
    candidates: list[DateCandidate] = field(default_factory=list)
    rejected: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _expand_year(year: int) -> int:
    """Two-digit years mean 20YY on modern receipts."""
    return 2000 + year if year < 100 else year


def _safe_date(year: int, month: int, day: int) -> Optional[dt.date]:
    try:
        return dt.date(year, month, day)
    except ValueError:
        return None


def parse_time(text: str) -> Optional[str]:
    """Return the first time in ``text`` as ``HH:MM`` (24-hour), or None."""
    match = _TIME_RE.search(normalize_for_matching(text))
    if not match:
        return None
    hour, minute = int(match.group(1)), int(match.group(2))
    suffix = (match.group(4) or "").replace(".", "")
    if suffix in ("pm", "م") and hour < 12:
        hour += 12
    if suffix in ("am", "ص") and hour == 12:
        hour = 0
    return f"{hour:02d}:{minute:02d}"


def _numeric_candidates(line: str, date_order: str) -> list[tuple[dt.date, bool, str]]:
    """Interpret dd/mm/yyyy-style dates. Returns ``(date, ambiguous, pattern)`` tuples."""
    found = []
    for match in _NUMERIC_DATE_RE.finditer(line):
        first, _, second, third = match.group(1), match.group(2), match.group(3), match.group(4)
        a, b, c = int(first), int(second), int(third)
        if len(first) == 4:
            # yyyy-mm-dd: ISO order is never ambiguous.
            date = _safe_date(a, b, c)
            if date:
                found.append((date, False, "numeric_ymd"))
            continue
        if len(third) not in (2, 4):
            continue
        year = _expand_year(c)
        if a > 12 and b <= 12:
            date = _safe_date(year, b, a)  # day first, unambiguous
            ambiguous = False
        elif b > 12 and a <= 12:
            date = _safe_date(year, a, b)  # month first, unambiguous
            ambiguous = False
        else:
            ambiguous = a != b
            if date_order.upper() == "MDY":
                date = _safe_date(year, a, b)
            else:
                date = _safe_date(year, b, a)
        if date:
            found.append((date, ambiguous, "numeric_dmy" if date_order.upper() != "MDY" else "numeric_mdy"))
    return found


def _text_month_candidates(line: str) -> list[tuple[dt.date, bool, str]]:
    """Interpret dates written with a month name (English or Arabic)."""
    found = []
    for match in _DAY_MONTH_YEAR_RE.finditer(line):
        date = _safe_date(_expand_year(int(match.group(3))), _MONTHS[match.group(2)], int(match.group(1)))
        if date:
            found.append((date, False, "text_dmy"))
    for match in _MONTH_DAY_YEAR_RE.finditer(line):
        date = _safe_date(int(match.group(3)), _MONTHS[match.group(1)], int(match.group(2)))
        if date:
            found.append((date, False, "text_mdy"))
    for match in _YEAR_MONTH_DAY_RE.finditer(line):
        date = _safe_date(int(match.group(1)), _MONTHS[match.group(2)], int(match.group(3)))
        if date:
            found.append((date, False, "text_ymd"))
    return found


def find_dates_in_line(text: str, date_order: str = "DMY") -> list[tuple[dt.date, bool, str]]:
    """All date interpretations in one line (no validity window applied)."""
    line = normalize_for_matching(text)
    return _numeric_candidates(line, date_order) + _text_month_candidates(line)


def line_has_date(text: str) -> bool:
    """True if the line contains something that parses as a date."""
    return bool(find_dates_in_line(text))


_NOT_PURCHASE_DATE_RE = re.compile(
    r"(?<![a-z])(?:exp|expiry|expires|expire|expired|valid|validity|until|till|due|warranty|member since|"
    r"points|redeem|return by|best before|use by)(?![a-z])"
    r"|صلاحي|انتهاء|ينتهي|صالح|حتى|الضمان|ضمان|استرجاع|استبدال"
)


def extract_date(
    lines: Sequence[str],
    line_confidences: Optional[Sequence[float]] = None,
    date_order: str = "DMY",
    today: Optional[dt.date] = None,
) -> DateExtraction:
    """Find the purchase date (and time) among receipt lines.

    Args:
        lines: OCR lines, top to bottom.
        line_confidences: OCR confidence per line (0-1), optional.
        date_order: ``"DMY"`` (Egypt, default) or ``"MDY"`` for ambiguous dates.
        today: Reference date for the "not in the future" check (injectable for tests).

    Returns:
        ``DateExtraction`` whose ``field`` is the ``DateField`` for the result JSON.
    """
    today = today or dt.date.today()
    latest_allowed = today + dt.timedelta(days=1)
    extraction = DateExtraction(field=DateField())
    normalized_lines = [normalize_for_matching(line) for line in lines]

    for index, line in enumerate(normalized_lines):
        interpretations = _numeric_candidates(line, date_order) + _text_month_candidates(line)
        if not interpretations:
            continue
        time_here = parse_time(line)
        has_label = bool(find_keywords(line, DATE_LABEL_KEYWORDS))
        # "Points expire 31/05/2018", "صالح حتى": a date, but not the purchase date.
        not_purchase = bool(_NOT_PURCHASE_DATE_RE.search(line))
        label_above = index > 0 and bool(find_keywords(normalized_lines[index - 1], DATE_LABEL_KEYWORDS)) and not any(
            ch.isdigit() for ch in normalized_lines[index - 1]
        )
        for date, ambiguous, pattern in interpretations:
            if date.year < MIN_YEAR:
                extraction.rejected.append(f"{date.isoformat()} (before {MIN_YEAR})")
                continue
            if date > latest_allowed:
                extraction.rejected.append(f"{date.isoformat()} (in the future)")
                continue
            score = 0.88
            if has_label or label_above:
                score += 0.06  # "Date:" / "التاريخ" right next to it
            if time_here:
                score += 0.03  # receipts print date and time together
            if pattern.startswith("text"):
                score += 0.02  # a month name is never ambiguous
            if ambiguous:
                score -= 0.15
            if not_purchase:
                score -= 0.4
            confidence_factor = 1.0
            if line_confidences and index < len(line_confidences):
                confidence_factor = 0.6 + 0.4 * max(0.0, min(1.0, float(line_confidences[index])))
            extraction.candidates.append(
                DateCandidate(date, index, score * confidence_factor, ambiguous, pattern, time_here)
            )

    if extraction.rejected:
        extraction.warnings.append("Ignored impossible dates: " + ", ".join(extraction.rejected))
    if not extraction.candidates:
        return extraction

    # Highest score wins; on a tie the earliest line wins (dates are usually at the top).
    best = max(extraction.candidates, key=lambda c: (round(c.score, 4), -c.line_index))
    time_value = best.time
    if time_value is None:
        # The time is often on the next line ("Time: 14:32").
        for neighbour in (best.line_index + 1, best.line_index - 1):
            if 0 <= neighbour < len(lines):
                time_value = parse_time(lines[neighbour])
                if time_value:
                    break
    extraction.field = DateField(
        value=best.date.isoformat(),
        time=time_value,
        confidence=min(best.score, 0.99),
        source=f"{best.pattern}{'_ambiguous' if best.ambiguous else ''}",
        needs_review=True,
        ambiguous=best.ambiguous,
        is_future=best.date > today,
        line_index=best.line_index,
    )
    return extraction
