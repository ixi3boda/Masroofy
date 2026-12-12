"""Money parsing: find amounts on receipt lines and pick the total.

The hard part of receipts is not reading numbers, it is knowing *which*
number is the total. Receipts also print the cash handed over ("Cash 500"),
the change ("الباقي 49.50"), phone numbers, tax IDs, dates and percentages.
This module removes the obvious non-money numbers first, then uses keywords
and arithmetic cross-checks to choose the total.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Optional, Sequence

from ..schemas import AmountField, TotalField
from ..text_normalize import fix_numeric_ocr_confusions, has_arabic, letter_count, normalize_for_matching, normalize_text, parse_number
from .keywords import (
    CARD_PAYMENT_KEYWORDS,
    KIND_DISCOUNT,
    KIND_FEE,
    KIND_FOOTER,
    KIND_ITEM_COUNT,
    KIND_HEADER_NOISE,
    KIND_PAYMENT,
    KIND_SERVICE,
    KIND_SUBTOTAL,
    KIND_TAX,
    KIND_TOTAL,
    classify_line,
    find_keywords,
)

MAX_PLAUSIBLE_AMOUNT = 1_000_000.0  # A single receipt above 1M EGP is almost surely a misread.

# --- Currency markers are removed before looking for numbers -----------------
# (Detection of WHICH currency is done in currency.py.)
_CURRENCY_MARKER_RE = re.compile(
    r"ج\s?\.\s?م\.?|جنيه(?:ا|ات)?|جنية|(?<![\u0600-\u06ff])جم(?![\u0600-\u06ff])|"
    r"(?<![A-Za-z])(?:EGP|L\.E\.?|LE|USD|EUR|SAR|AED)(?![A-Za-z])|E£|£|\$|€|ر\.س|د\.إ|ريال|دولار|يورو",
    re.IGNORECASE,
)

# --- Things that look like numbers but are not money --------------------------
_NOT_MONEY_PATTERNS = [
    # Dates: 14/03/2026, 2026-03-14, 14.03.26
    re.compile(r"(?<!\d)\d{1,4}[/\-.]\d{1,2}[/\-.]\d{1,4}(?!\d)"),
    # Times: 14:32 or 14:32:05
    re.compile(r"(?<!\d)\d{1,2}:\d{2}(?::\d{2})?(?!\d)"),
    # Percentages: 14%, 12 %, 14.5%, and "%14" (right-to-left OCR order)
    re.compile(r"(?<![\d.])\d+(?:[.,]\d+)?\s*%"),
    re.compile(r"%\s*\d+(?:[.,]\d+)?(?![\d])"),
    # Egyptian mobile numbers: 01X + 8 digits, optionally with +20 / 20
    re.compile(r"(?<!\d)(?:\+?20\s?)?01[0125][\s-]?\d{4}[\s-]?\d{4}(?!\d)"),
    # Landlines: 02-27351234, 03 4251234
    re.compile(r"(?<!\d)0\d{1,2}[\s-]\d{7,8}(?!\d)"),
    # Tax IDs written as 123-456-789
    re.compile(r"(?<!\d)\d{3}[\s-]\d{3}[\s-]\d{3}(?!\d)"),
    # Barcodes, card numbers, long references: 9+ digits in a row
    re.compile(r"\d{9,}"),
    # Masked card numbers: ****1234, xxxx 1234
    re.compile(r"[*xX]{3,}\s?\d{2,4}"),
]

# A number with digit-group commas, or a plain number with optional decimals.
_NUMBER_RE = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d{1,3})?|\d+(?:[.,]\d{1,3})?")
# Space-grouped thousands ("1 234.50"). Only used on keyword lines, because on
# item lines "2 300.00" means quantity 2 and price 300.00.
_SPACE_GROUPED_RE = re.compile(r"(?<![\d.,])\d{1,3}(?: \d{3})+[.,]\d{1,2}(?![\d])")
# A number glued to a letter ("1L", "500g", "Pepsi330") is part of a product
# name, not a price. "x" is allowed because "2x15.00" means 2 times 15.00.
_GLUED_LETTER_RE = re.compile(r"[A-Wa-wYZyz\u0621-\u064a]")


@dataclass
class MoneyToken:
    """One number found on a line."""

    value: float
    text: str
    start: int
    end: int
    has_decimals: bool


@dataclass
class AmountsResult:
    """Total plus the secondary amounts found on the receipt."""

    total: TotalField = field(default_factory=TotalField)
    subtotal: AmountField = field(default_factory=AmountField)
    tax: AmountField = field(default_factory=AmountField)
    service: AmountField = field(default_factory=AmountField)
    discount: AmountField = field(default_factory=AmountField)
    # Delivery / small-order / packaging fees, summed. Used in the arithmetic
    # checks (subtotal + fees = total on delivery receipts); not part of the
    # JSON contract, but kept on ``Fields.fees`` for the backend.
    fees: AmountField = field(default_factory=AmountField)
    warnings: list[str] = field(default_factory=list)


# Receipts are printed by machines: their arithmetic is exact to the piastre.
# A few piastres are allowed for tax rounding. (Version 1.0 allowed 1%, so a
# total that lost its decimals, 690.00 instead of 690.84, still "added up".)
AMOUNT_TOLERANCE = 0.10


def _has_decimal_amounts(lines: Sequence[str], classes: Sequence[Any], skip_index: int) -> bool:
    """True if any other line has an amount with non-zero piastres (e.g. 12.75)."""
    for index, line in enumerate(lines):
        if index == skip_index or classes[index].kind in (KIND_HEADER_NOISE, KIND_FOOTER, KIND_ITEM_COUNT):
            continue
        for token in find_money_tokens(line, allow_space_grouping=False):
            if token.has_decimals and abs(token.value - round(token.value)) > 0.001:
                return True
    return False


def amount_tolerance(reference: float) -> float:
    """Tolerance used for "these two amounts are equal" (in currency units)."""
    return AMOUNT_TOLERANCE


def mask_non_money(text: str) -> str:
    """Replace dates, times, percentages, phones, IDs and currency marks with spaces.

    Replacing with spaces (instead of deleting) keeps character positions,
    which ``items.py`` uses to rebuild the item name.
    """
    def _blank(match: re.Match[str]) -> str:
        return " " * len(match.group(0))

    for pattern in _NOT_MONEY_PATTERNS:
        text = pattern.sub(_blank, text)
    return _CURRENCY_MARKER_RE.sub(_blank, text)


# Tesseract sometimes splits a decimal number on right-to-left (Arabic) lines
# and swaps the parts: "2,846.00" comes out as "0. 2,846" and "1,341.50" as
# "50. 1,341". The trailing dot after the short part gives it away.
_RTL_SPLIT_DECIMAL_RE = re.compile(r"(?<![\d.,])(\d{1,2})\.\s+(\d{1,3}(?:,\d{3})+|\d{2,})(?![\d.,])")
# "1,341:50": a colon read instead of the decimal point after a thousands group.
_COLON_DECIMAL_RE = re.compile(r"(\d,\d{3}):(\d{2})(?!\d)")


def prepare_line(text: str) -> str:
    """Normalize digits/separators and repair common OCR damage to numbers."""
    line = fix_numeric_ocr_confusions(normalize_text(text))
    line = _COLON_DECIMAL_RE.sub(r"\1.\2", line)
    if has_arabic(line):
        line = _RTL_SPLIT_DECIMAL_RE.sub(lambda m: f"{m.group(2)}.{m.group(1).ljust(2, '0')}", line)
    return line


def find_money_tokens(text: str, allow_space_grouping: bool = False) -> list[MoneyToken]:
    """Find plausible money amounts in one line.

    Args:
        text: A single receipt line (any digits; it is normalized here).
        allow_space_grouping: Keyword-line mode. Also accept "1 234.50" style
            numbers and numbers glued to letters. On item lines both would
            cause mistakes ("2 300.00" is qty 2 and price 300; "1L" is a size).

    Returns:
        Tokens in left-to-right order of the line.
    """
    line = mask_non_money(prepare_line(text))
    tokens: list[MoneyToken] = []
    taken = [False] * len(line)
    if allow_space_grouping:
        for match in _SPACE_GROUPED_RE.finditer(line):
            # Only trust "1 234.50" when it is the ONLY number on the line;
            # otherwise "VAT 14 104.16" would become 14104.16.
            outside = line[:match.start()] + line[match.end():]
            if any(ch.isdigit() for ch in outside):
                continue
            value = parse_number(match.group(0))
            if value is not None and 0 < value < MAX_PLAUSIBLE_AMOUNT:
                tokens.append(MoneyToken(value, match.group(0), match.start(), match.end(), True))
                for i in range(match.start(), match.end()):
                    taken[i] = True
    for match in _NUMBER_RE.finditer(line):
        if any(taken[match.start():match.end()]):
            continue
        raw = match.group(0)
        before = line[match.start() - 1] if match.start() > 0 else " "
        after = line[match.end()] if match.end() < len(line) else " "
        # On keyword lines (allow_space_grouping=True) OCR sometimes glues the
        # label to the amount ("الإجمالي250.00"), so we accept glued numbers there.
        if not allow_space_grouping and (_GLUED_LETTER_RE.match(before) or _GLUED_LETTER_RE.match(after)):
            continue
        integer_part = re.split(r"[.,]\d{1,2}$", raw)[0].replace(",", "")
        if len(integer_part) > 7:
            continue  # Too many digits for a price: an ID or a misread.
        value = parse_number(raw)
        if value is None or value <= 0 or value >= MAX_PLAUSIBLE_AMOUNT:
            continue
        has_decimals = re.search(r"[.,]\d{1,2}$", raw) is not None
        tokens.append(MoneyToken(value, raw, match.start(), match.end(), has_decimals))
    tokens.sort(key=lambda token: token.start)
    return tokens


def parse_amount(text: str) -> Optional[float]:
    """Parse a single money string such as ``"250.00 ج.م"`` or ``"E£250"``.

    Returns the largest plausible amount in the string, or None.
    """
    tokens = find_money_tokens(text, allow_space_grouping=True)
    if not tokens:
        return None
    return max(tokens, key=lambda token: (token.has_decimals, token.value)).value


def is_amount_only_line(text: str) -> bool:
    """True if a line is basically just a number (plus maybe a currency mark).

    Used for layouts where the label ("الإجمالي") and the amount are printed
    on two lines.
    """
    if not find_money_tokens(text, allow_space_grouping=True):
        return False
    letters_left = letter_count(_CURRENCY_MARKER_RE.sub(" ", normalize_text(text)))
    return letters_left <= 2


def _confidence_factor(line_confidences: Optional[Sequence[float]], index: int) -> float:
    """Scale a rule confidence by how sure the OCR engine was about that line."""
    if not line_confidences or index >= len(line_confidences):
        return 1.0
    return 0.6 + 0.4 * max(0.0, min(1.0, float(line_confidences[index])))


def _pick_value(tokens: list[MoneyToken], prefer: str = "largest") -> MoneyToken:
    """Choose one token from a line: decimals first, then largest/smallest."""
    with_decimals = [token for token in tokens if token.has_decimals]
    pool = with_decimals or tokens
    if prefer == "smallest":
        return min(pool, key=lambda token: token.value)
    return max(pool, key=lambda token: token.value)


def _amount_for_line(
    lines: Sequence[str], index: int, prefer: str, allow_space_grouping: bool = True
) -> tuple[Optional[MoneyToken], int, bool]:
    """Amount on line ``index``, or on the next line if it is a bare number.

    ``allow_space_grouping`` is switched off for tax/service lines, where a
    bare "14" (VAT percent that lost its % sign) next to "104.16" must not
    be read as 14104.16.

    Returns ``(token, line_index_used, same_line)``.
    """
    tokens = find_money_tokens(lines[index], allow_space_grouping=allow_space_grouping)
    if tokens:
        return _pick_value(tokens, prefer), index, True
    if index + 1 < len(lines) and is_amount_only_line(lines[index + 1]):
        tokens = find_money_tokens(lines[index + 1], allow_space_grouping=allow_space_grouping)
        if tokens:  # can be empty: the next line was "0 05", a number only with space grouping
            return _pick_value(tokens, prefer), index + 1, False
    return None, index, True


def _card_payment_amount(lines: Sequence[str], classes: list) -> Optional[float]:
    """Amount on the last card-payment line (Visa/Card/فيزا/بطاقة ...), if any."""
    from ..text_normalize import normalize_for_matching

    for line, line_class in zip(reversed(lines), reversed(classes)):
        if line_class.kind != KIND_PAYMENT:
            continue
        if not find_keywords(normalize_for_matching(line), CARD_PAYMENT_KEYWORDS):
            continue
        tokens = [token for token in find_money_tokens(line, allow_space_grouping=True) if token.has_decimals]
        if tokens:
            return max(tokens, key=lambda token: token.value).value
    return None


def _cash_minus_change_matches(lines: Sequence[str], classes: list, total: float) -> bool:
    """True if two payment-line amounts differ by exactly ``total`` (cash 300 - change 53 = 247)."""
    values = [
        token.value
        for line, line_class in zip(lines, classes)
        if line_class.kind == KIND_PAYMENT
        for token in find_money_tokens(line, allow_space_grouping=True)
    ]
    return any(a > b and abs((a - b) - total) <= 0.01 for a in values for b in values)


def _expected_is_confirmed(lines: Sequence[str], classes: list, expected: float) -> bool:
    """Is ``expected`` (subtotal + tax + ...) backed up by another line?

    Two kinds of evidence count:
    * the same amount printed on another line (a card-payment line repeats
      the total), or
    * cash given minus change returned equals it ("Cash 400.00", "Change 17.53").
    """
    tolerance = max(0.01, abs(expected) * 0.0005)
    payment_values: list[float] = []
    for line, line_class in zip(lines, classes):
        if line_class.kind in (KIND_SUBTOTAL, KIND_TAX, KIND_SERVICE, KIND_DISCOUNT, KIND_FEE):
            continue
        for token in find_money_tokens(line, allow_space_grouping=True):
            if abs(token.value - expected) <= tolerance:
                return True
            if line_class.kind == KIND_PAYMENT:
                payment_values.append(token.value)
    for given in payment_values:
        for change in payment_values:
            if given > change and abs((given - change) - expected) <= tolerance:
                return True
    return False


def extract_amounts(lines: Sequence[str], line_confidences: Optional[Sequence[float]] = None) -> AmountsResult:
    """Extract total, subtotal, tax, service and discount from OCR lines.

    After the main search (``_extract_amounts_core``), two safety checks run
    on the chosen total: a VAT line the keywords missed, and a total printed
    with one decimal digit where the receipt uses two.
    """
    result = _extract_amounts_core(lines, line_confidences)
    if result.total.value is not None:
        _check_unrecognized_tax_line(lines, result)
        _check_short_decimals(lines, result)
    return result


# "14%", "14 %", "%14" (right-to-left printing)
_PERCENT_RE = re.compile(r"(?<![\d.,])(\d{1,2}(?:[.,]\d{1,2})?)\s*%|%\s*(\d{1,2}(?:[.,]\d{1,2})?)(?![\d.,])")


_TAX_SUMMARY_RE = re.compile(
    r"(?:gst|vat|tax|sst)\s*(?:summary|analysis|breakdown)|(?:summary|analysis)\s*(?:of\s*)?(?:gst|vat|tax)"
    r"|ملخص\s*(?:ال)?ضريب"
)


def _check_unrecognized_tax_line(lines: Sequence[str], result: "AmountsResult") -> None:
    """Catch a total that is really the amount BEFORE tax.

    When the OCR garbles the Arabic words of the VAT and total lines
    ("ضريبة القيمة المضافة 14% 114.87", "الإجمالي 935.37"), the subtotal
    "المجموع 820.50" can win as the total, and it even matches the items. A
    line with "14%" whose amount is exactly 14% of that "total" gives it away.
    If "total + tax" is printed somewhere, that is the real total; otherwise
    the total is sent to review.
    """
    if "crosscheck" in result.total.source or result.service.value:
        return
    total = result.total.value
    for index, line in enumerate(lines):
        for match in _PERCENT_RE.finditer(line):
            rate = float((match.group(1) or match.group(2)).replace(",", "."))
            if not 1 <= rate <= 30:
                continue
            expected_tax = round(total * rate / 100.0, 2)
            outside = line[: match.start()] + " " * (match.end() - match.start()) + line[match.end():]
            tokens = find_money_tokens(outside, allow_space_grouping=False)
            tax = next((t.value for t in tokens if t.has_decimals and abs(t.value - expected_tax) <= 0.02), None)
            if tax is None:
                continue
            if result.tax.value and abs(result.tax.value - tax) > 0.02:
                continue  # a different tax was already found and used
            target = round(total + tax, 2)
            for other_index, other_line in enumerate(lines):
                if other_index == index:
                    continue
                if any(abs(t.value - target) <= 0.01 for t in find_money_tokens(other_line, allow_space_grouping=True)):
                    if result.subtotal.value is None:
                        result.subtotal = AmountField(value=total, confidence=0.8, line_index=result.total.line_index)
                    result.tax = AmountField(value=tax, confidence=0.8, line_index=index)
                    result.total = TotalField(value=target, confidence=0.85, source="tax_line+crosscheck", line_index=other_index)
                    result.warnings.append(f"Added the {rate:g}% tax line ({tax:.2f}) that the OCR did not label: total {target:.2f}.")
                    return
            result.total.confidence = min(result.total.confidence, 0.6)
            result.warnings.append(f"A {rate:g}% tax line ({tax:.2f}) may not be included in the total {total:.2f}; please check it.")
            return


def _check_short_decimals(lines: Sequence[str], result: "AmountsResult") -> None:
    """Flag a total like "3244.4" (one decimal digit) when prices use two: a digit was probably lost."""
    index = result.total.line_index
    if index is None or not 0 <= index < len(lines):
        return
    tokens = find_money_tokens(lines[index], allow_space_grouping=True)
    total_token = next((t for t in tokens if abs(t.value - result.total.value) <= 0.001), None)
    if total_token is None or not re.search(r"[.,]\d$", total_token.text.strip()):
        return
    two_digit = sum(
        1 for i, line in enumerate(lines) if i != index
        for t in find_money_tokens(line, allow_space_grouping=False) if re.search(r"[.,]\d\d$", t.text.strip())
    )
    if two_digit >= 2:
        result.total.confidence = min(result.total.confidence, 0.6)
        result.warnings.append(f"The total {result.total.value:.2f} has only one decimal digit; a digit may be missing.")


def _extract_amounts_core(lines: Sequence[str], line_confidences: Optional[Sequence[float]] = None) -> AmountsResult:
    """Main search for total, subtotal, tax, service and discount.

    Total selection algorithm:
      1. Collect lines whose strongest keyword is a total keyword (and that
         are not payment lines). Take the amount on the same line, or on the
         next line when the label stands alone.
      2. Prefer the LAST such line (totals are printed after subtotals).
      3. Cross-check with subtotal + tax + service - discount. If the last
         candidate disagrees but an earlier one agrees, use the agreeing one.
      4. No total keyword: compute it from the subtotal if possible, else take
         the largest plausible amount that is not on a payment line, with
         low confidence.
    """
    result = AmountsResult()
    classes = [classify_line(line) for line in lines]

    # ---- Secondary amounts -------------------------------------------------
    secondary = {
        KIND_SUBTOTAL: ("subtotal", "largest"),
        KIND_TAX: ("tax", "smallest"),
        KIND_SERVICE: ("service", "smallest"),
        KIND_DISCOUNT: ("discount", "smallest"),
    }
    for kind, (attribute, prefer) in secondary.items():
        for index in range(len(lines) - 1, -1, -1):  # last occurrence wins
            line_class = classes[index]
            if line_class.kind != kind or KIND_PAYMENT in line_class.all_kinds:
                continue
            token, used_index, same_line = _amount_for_line(lines, index, prefer, kind == KIND_SUBTOTAL)
            if token is None:
                continue
            base = 0.85 if same_line else 0.78
            setattr(result, attribute, AmountField(
                value=round(token.value, 2),
                confidence=base * _confidence_factor(line_confidences, used_index),
                line_index=used_index,
            ))
            break

    # ---- Fees: every fee line counts (delivery + small order + packaging) ----
    # Only amounts with decimals: "خدمه التوصيل 16099" is a hotline number.
    fee_total, fee_lines, fee_confidence, last_fee_line = 0.0, 0, 1.0, -1
    for index, line_class in enumerate(classes):
        if line_class.kind != KIND_FEE or KIND_PAYMENT in line_class.all_kinds:
            continue
        tokens = [token for token in find_money_tokens(lines[index], allow_space_grouping=False) if token.has_decimals]
        if not tokens:
            continue
        fee_total += min(tokens, key=lambda token: token.value).value
        fee_lines += 1
        last_fee_line = index
        fee_confidence = min(fee_confidence, 0.85 * _confidence_factor(line_confidences, index))
    if fee_lines:
        result.fees = AmountField(value=round(fee_total, 2), confidence=fee_confidence, line_index=None)

    expected: Optional[float] = None
    if result.subtotal.value is not None:
        expected = (
            result.subtotal.value
            + (result.tax.value or 0.0)
            + (result.service.value or 0.0)
            + (result.fees.value or 0.0)
            - (result.discount.value or 0.0)
        )

    # ---- Total: keyword candidates ------------------------------------------
    candidates: list[tuple[float, int, bool, str, bool]] = []  # (value, line_index, same_line, keyword, has_decimals)
    # A "GST/VAT summary" table at the bottom has its own "TOTAL 20.28 1.22"
    # row (amount before tax, tax). It is not the amount paid.
    summary_start = next((i for i, line in enumerate(lines) if _TAX_SUMMARY_RE.search(normalize_for_matching(line))), None)
    for index, line_class in enumerate(classes):
        if line_class.kind != KIND_TOTAL or KIND_PAYMENT in line_class.all_kinds:
            continue
        if summary_start is not None and index > summary_start:
            continue
        token, used_index, same_line = _amount_for_line(lines, index, "largest")
        if token is not None:
            candidates.append((token.value, used_index, same_line, line_class.keyword or "total", token.has_decimals))

    if candidates:
        chosen = candidates[-1]
        agrees = expected is not None and abs(chosen[0] - expected) <= amount_tolerance(expected)
        if expected is not None and not agrees:
            for candidate in reversed(candidates[:-1]):
                if abs(candidate[0] - expected) <= amount_tolerance(expected):
                    chosen, agrees = candidate, True
                    break
        if not agrees and len(candidates) > 1:
            # No subtotal arithmetic to decide: the amount the customer paid
            # (cash - change, or the card amount) points at the right line.
            for candidate in reversed(candidates):
                if _cash_minus_change_matches(lines, classes, candidate[0]):
                    chosen = candidate
                    break
        value, line_index, same_line, keyword, total_has_decimals = chosen
        if not agrees and result.fees.value and line_index < last_fee_line:
            # Delivery receipts print the order total BEFORE the fees, then the
            # final amount ("الصافى 526.00") after them. If "total + fees" is
            # printed after the fee lines, that is the amount actually paid.
            target = round(value + result.fees.value, 2)
            for index in range(last_fee_line + 1, len(lines)):
                if any(abs(token.value - target) <= 0.01 for token in find_money_tokens(lines[index], allow_space_grouping=True)):
                    result.total = TotalField(
                        value=target,
                        confidence=0.85 * _confidence_factor(line_confidences, index),
                        source=f"keyword:{keyword}+fees+crosscheck",
                        line_index=index,
                    )
                    return result
        base_after_discount = (result.subtotal.value or 0.0) - (result.discount.value or 0.0)
        implausible = (
            expected is not None and not agrees
            and value < 0.98 * base_after_discount
            # Only trust the subtotal over the total when the total looks
            # broken (lost its decimals, e.g. "4") and the subtotal line was
            # read confidently; otherwise a misread subtotal would win.
            and not total_has_decimals
            and result.subtotal.confidence >= 0.7
        )
        if implausible:
            # A total smaller than the subtotal is impossible: the 'Total' line
            # was misread (common for big/bold totals). Use the arithmetic.
            result.total = TotalField(
                value=round(expected, 2),
                confidence=0.6,
                source="computed:subtotal+tax+service-discount(keyword_total_implausible)",
                line_index=line_index,
            )
            result.warnings.append(
                f"The 'Total' line reads {value:.2f}, less than the subtotal; using subtotal+tax+service-discount = {expected:.2f}."
            )
            return result
        if expected is not None and not agrees and _expected_is_confirmed(lines, classes, expected):
            # The 'Total' line was misread, but subtotal + tax + ... equals an
            # amount printed elsewhere (typically the card-payment line, which
            # repeats the total). Trust the arithmetic, but ask for review.
            result.total = TotalField(
                value=round(expected, 2),
                confidence=0.7,
                source="computed:subtotal+tax+service-discount(confirmed_by_other_line)",
                line_index=line_index,
            )
            result.warnings.append(
                f"The 'Total' line reads {value:.2f}, but subtotal+tax+service-discount = {expected:.2f}, "
                "which also appears elsewhere on the receipt; using it."
            )
            return result
        confidence = (0.92 if same_line else 0.85) * _confidence_factor(line_confidences, line_index)
        source = f"keyword:{keyword}" if same_line else f"keyword_next_line:{keyword}"
        if not agrees and expected is None and _cash_minus_change_matches(lines, classes, value):
            # No subtotal printed, but cash given - change returned = total.
            agrees = True
        if agrees:
            confidence = max(confidence, 0.95)
            source += "+crosscheck"
        elif expected is not None:
            confidence *= 0.75
            result.warnings.append(
                f"Total {value:.2f} does not equal subtotal+tax+service-discount ({expected:.2f})."
            )
        if not total_has_decimals and _has_decimal_amounts(lines, classes, line_index):
            # "Total 526" on a receipt whose other prices have piastres
            # (526.59): the decimals were probably lost by the OCR. Keep the
            # value but ask the user to check it.
            confidence = min(confidence, 0.7)
            result.warnings.append(f"The total {value:.2f} was read without decimals while other amounts have them; please check it.")
        result.total = TotalField(value=round(value, 2), confidence=min(confidence, 0.99), source=source, line_index=line_index)
        return result

    # ---- Total: card-payment line --------------------------------------------
    # A card payment line ("Visa ****1234 357.65") repeats the exact total.
    card_amount = _card_payment_amount(lines, classes)
    if card_amount is not None and (result.subtotal.value is None or card_amount >= 0.98 * result.subtotal.value - (result.discount.value or 0.0)):
        agrees = expected is not None and abs(card_amount - expected) <= amount_tolerance(expected)
        result.total = TotalField(
            value=round(card_amount, 2),
            confidence=0.8 if agrees else 0.6,
            source="payment:card_amount" + ("+crosscheck" if agrees else ""),
            line_index=None,
        )
        result.warnings.append("No readable 'Total' line; using the amount on the card-payment line.")
        return result

    # ---- Total: computed from subtotal ----------------------------------------
    if expected is not None and expected > 0:
        result.total = TotalField(
            value=round(expected, 2),
            confidence=0.55,
            source="computed:subtotal+tax+service-discount",
            line_index=result.subtotal.line_index,
        )
        result.warnings.append("No 'Total' line found; total computed from subtotal, tax, service and discount.")
        return result

    # ---- Total: largest plausible amount (last resort) -------------------------
    # Tax/service/discount lines hold smaller amounts and OCR garbage such as
    # "9614" (a misread "%14"), so they are excluded from the fallback too.
    excluded_kinds = {KIND_PAYMENT, KIND_HEADER_NOISE, KIND_FOOTER, KIND_TAX, KIND_SERVICE, KIND_DISCOUNT, KIND_FEE, KIND_ITEM_COUNT}
    best: Optional[tuple[MoneyToken, int]] = None
    for index, line in enumerate(lines):
        if classes[index].all_kinds & excluded_kinds:
            continue
        for token in find_money_tokens(line):
            if best is None or (token.has_decimals, token.value) > (best[0].has_decimals, best[0].value):
                best = (token, index)
    if best is not None:
        result.total = TotalField(
            value=round(best[0].value, 2),
            confidence=0.3,
            source="fallback:largest_amount",
            line_index=best[1],
        )
        result.warnings.append("No 'Total' keyword found; using the largest amount on the receipt.")
    return result


def total_from_items(
    lines: Sequence[str], items_sum: float, item_line_indexes: set[int]
) -> Optional[TotalField]:
    """Recover the total when no 'Total' line could be read.

    If the items add up to an amount that is printed on another line (the
    total line whose label OCR garbled, e.g. "247.00 ot ley) 19 abil!"), that
    amount is almost certainly the total.
    """
    if items_sum <= 0:
        return None
    classes = [classify_line(line) for line in lines]
    for index in range(len(lines) - 1, -1, -1):
        if index in item_line_indexes or classes[index].kind in (KIND_PAYMENT, KIND_TAX, KIND_SERVICE, KIND_DISCOUNT, KIND_FEE, KIND_ITEM_COUNT):
            continue
        for token in find_money_tokens(lines[index], allow_space_grouping=True):
            if token.has_decimals and abs(token.value - items_sum) <= amount_tolerance(items_sum):
                return TotalField(value=round(token.value, 2), confidence=0.75,
                                  source="items_sum_matches_line", line_index=index)
    return None
