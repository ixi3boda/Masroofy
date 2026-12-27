"""Line-item extraction: name, quantity, unit price and line total.

Receipts print items in many layouts, and OCR of mixed Arabic/English lines
can return the parts in either order. So instead of relying on column
positions, we collect the numbers on a line and decide their *roles* with
arithmetic:

* three numbers where ``a x b = c`` (within 2%) -> quantity, unit price, total
* two numbers -> (quantity, total) or (unit price, total), see ``_two_numbers``
* one number -> the line total, quantity 1

Receipts that print each name on its own line followed by a line with the
prices and a barcode are handled by ``_extract_barcode_layout``.

Only lines between the header and the first subtotal/total/tax line are
considered, and keyword, date, phone and number-only lines are skipped.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from itertools import permutations
from typing import Optional, Sequence

from ..schemas import Item
from ..text_normalize import letter_count, normalize_text
from .amounts import MoneyToken, find_money_tokens, prepare_line
from .dates import line_has_date
from .keywords import AMOUNT_KINDS, KIND_HEADER_NOISE, KIND_PAYMENT, classify_line, is_column_header

PRODUCT_TOLERANCE = 0.02  # qty x unit must equal total within 2%
MAX_QUANTITY = 100.0

# Separators and units that sit between numbers ("2 x 15.00", "1.250 kg @ 45").
_SEPARATOR_TOKENS = {
    "x", "×", "*", "@", "=", ":", "-", "kg", "كجم", "كج", "كيلو", "pcs", "pc", "قطعة", "ق",
    "l", "lt", "ltr", "لتر", "ل",
}
# A weight/volume unit means the "quantity" may be a decimal (1.250 kg, 25.00 L).
_UNIT_HINT_RE = re.compile(r"(?<![A-Za-z\u0600-\u06ff])(kg|كجم|كيلو|كج|l|lt|ltr|لتر)(?![A-Za-z\u0600-\u06ff])", re.IGNORECASE)
_LONG_CODE_RE = re.compile(r"\d{6,}")
_PHONE_RE = re.compile(r"(?<!\d)(?:\+?20\s?)?01[0125]\d{8}(?!\d)")
_LEADING_INDEX_RE = re.compile(r"^\s*\d{1,2}[.)-]\s+(?=\D)")  # "1) Milk" / "2. Bread" row numbers


@dataclass
class _Roles:
    quantity: float
    unit_price: float
    line_total: float
    used: list[MoneyToken]
    confidence: float


def _close(a: float, b: float, tolerance: float = PRODUCT_TOLERANCE) -> bool:
    """True if ``a`` and ``b`` differ by at most ``tolerance`` (relative), or 1 piastre."""
    return abs(a - b) <= max(0.011, tolerance * max(abs(a), abs(b)))


def _is_whole(value: float) -> bool:
    return abs(value - round(value)) < 1e-6


def _three_numbers(tokens: list[MoneyToken]) -> Optional[_Roles]:
    """Find quantity x unit = total among 3+ numbers, in any order."""
    best: Optional[_Roles] = None
    for qty_tok, unit_tok, total_tok in permutations(tokens, 3):
        qty, unit, total = qty_tok.value, unit_tok.value, total_tok.value
        # Note: total can be smaller than the unit price for weights under
        # 1 kg (0.493 kg x 174.25 = 85.91), so we do not require total >= unit.
        if qty > MAX_QUANTITY or not _close(qty * unit, total):
            continue
        # Prefer the most exact product first (0.991 x 150.25 = 148.90 beats
        # 0.991 x 148.90 ~ 150.25), then: total is the largest number and the
        # quantity is small / whole.
        relative_error = abs(qty * unit - total) / max(total, 0.01)
        score = -100.0 * relative_error
        score += 1.0 if total == max(t.value for t in tokens) else 0.0
        score += 0.5 if _is_whole(qty) or not qty_tok.has_decimals else 0.0
        score += 0.2 if qty <= unit else 0.0
        if best is None or score > best.confidence:
            best = _Roles(qty, unit, total, [qty_tok, unit_tok, total_tok], score)
    if best is not None:
        best.confidence = 0.92
    return best


def _two_numbers(tokens: list[MoneyToken], has_unit_hint: bool) -> _Roles:
    """Decide roles for two numbers.

    * equal numbers -> unit = total, qty 1 ("Bread 15.00 15.00")
    * a whole number without decimals (or a weight) next to a decimal price
      -> (quantity, line total): "Milk 2 65.00" or "2 Milk 65.00"
    * two decimal prices where the larger is a whole multiple of the smaller
      -> (unit price, line total) with qty = total / unit
    * otherwise the larger is the total, qty 1, lower confidence
    """
    a, b = tokens
    small, large = (a, b) if a.value <= b.value else (b, a)
    if _close(small.value, large.value, 0.001):
        return _Roles(1.0, large.value, large.value, [small, large], 0.75)
    if (not small.has_decimals or has_unit_hint) and small.value <= MAX_QUANTITY and large.has_decimals:
        quantity = small.value
        return _Roles(quantity, round(large.value / quantity, 2), large.value, [small, large], 0.72)
    ratio = large.value / small.value
    if small.has_decimals and _is_whole(round(ratio, 3)) and 2 <= round(ratio) <= MAX_QUANTITY:
        return _Roles(float(round(ratio)), small.value, large.value, [small, large], 0.7)
    return _Roles(1.0, large.value, large.value, [large], 0.5)


def _clean_name(line: str, used: list[MoneyToken]) -> str:
    """Remove the numbers that were used, separators and units, leaving the name."""
    chars = list(line)
    for token in used:
        for i in range(token.start, min(token.end, len(chars))):
            chars[i] = " "
    text = "".join(chars)
    text = re.sub(r"(?:E£|L\.E\.?|EGP|ج\s?\.\s?م|جنيه)", " ", text, flags=re.IGNORECASE)
    words = [word for word in text.split() if word.lower().strip(".,:") not in _SEPARATOR_TOKENS]
    name = " ".join(words)
    name = re.sub(r"^[\W_]+|[\W_]+$", "", name)  # leading/trailing punctuation
    return name.strip()


def _assign_roles(tokens: list[MoneyToken], has_unit_hint: bool) -> _Roles:
    """Decide which number is the quantity, the unit price and the line total."""
    if len(tokens) >= 3:
        roles = _three_numbers(tokens)
        if roles is not None:
            return roles
        # The arithmetic does not work (usually one digit was misread, e.g.
        # "28.06 50 8" for "28.00 3.50 8"). Trust the amount with decimals as
        # the line total and a small whole number as the quantity.
        decimals = [t for t in tokens if t.has_decimals]
        total = max(decimals or tokens, key=lambda t: t.value)
        whole = [t for t in tokens if t is not total and not t.has_decimals and 0 < t.value <= MAX_QUANTITY]
        if whole:
            quantity = min(whole, key=lambda t: t.value)
            return _Roles(quantity.value, round(total.value / quantity.value, 2), total.value, [quantity, total], 0.5)
        return _Roles(1.0, total.value, total.value, [total], 0.45)
    if len(tokens) == 2:
        return _two_numbers(tokens, has_unit_hint)
    only = tokens[0]
    return _Roles(1.0, only.value, only.value, [only], 0.62 if only.has_decimals else 0.45)


def parse_item_line(text: str) -> Optional[Item]:
    """Parse one line into an ``Item``, or None if it is not an item line."""
    line = prepare_line(text)
    line = _LEADING_INDEX_RE.sub(lambda m: " " * len(m.group(0)), line)
    if letter_count(line) < 2:
        return None
    # Remove long product codes / barcodes so they are not read as prices,
    # keeping positions intact.
    line = _LONG_CODE_RE.sub(lambda m: " " * len(m.group(0)), line)
    tokens = find_money_tokens(line)
    if not tokens:
        return None
    has_unit_hint = _UNIT_HINT_RE.search(line) is not None

    roles = _assign_roles(tokens, has_unit_hint)

    name = _clean_name(line, roles.used)
    if letter_count(name) < 2:
        return None
    return Item(
        name=name,
        quantity=round(roles.quantity, 3),
        unit_price=round(roles.unit_price, 2),
        line_total=round(roles.line_total, 2),
        confidence=roles.confidence,
        raw_line=normalize_text(text),
    )


def _item_region(lines: Sequence[str]) -> tuple[int, int]:
    """Return ``(start, end)`` line indexes where items can appear.

    ``end`` is the first subtotal/total/tax/service/discount/payment line.
    ``start`` is just after the last header-type line (column header, date,
    header-noise line) that comes before ``end``.
    """
    classes = [classify_line(line) for line in lines]
    end = len(lines)
    for index, line_class in enumerate(classes):
        if is_column_header(lines[index]):
            continue  # "Item Qty Price Total" contains "Total" but starts the items
        if line_class.kind in AMOUNT_KINDS or line_class.kind == KIND_PAYMENT:
            end = index
            break
    start = 0
    # Header lines can only come BEFORE the first priced line; a date or
    # "Store/POS" line printed at the bottom must not hide the items.
    first_price = next((i for i in range(end) if _has_price(lines[i]) or _is_barcode_price_line(lines[i])), end)
    for index in range(min(end, first_price)):
        if is_column_header(lines[index]):
            start = index + 1
            break  # the item table starts right after its column header
        # Header-noise lines (Tel, Tax Reg, Invoice ...) end the header, but a
        # line with a price is an item even if it contains a word like "Phone"
        # ("Phone Case 2 x 279.25 558.50").
        is_header = classes[index].kind == KIND_HEADER_NOISE and not _has_price(lines[index])
        if is_header or line_has_date(lines[index]):
            start = index + 1
    return start, end


def _has_price(text: str) -> bool:
    """True if the line contains a decimal money amount."""
    return any(token.has_decimals for token in find_money_tokens(text))


# A product barcode: EAN-13 / UPC-A (12-13 digits) or EAN-8, as its own token.
_BARCODE_RE = re.compile(r"(?<!\d)(\d{13}|\d{12}|\d{8})(?!\d)")


def _is_barcode_price_line(text: str) -> bool:
    """True for lines like ``70.00 35.00 2 6223001366041`` (prices next to a barcode)."""
    line = normalize_text(text)
    return _BARCODE_RE.search(line) is not None and _has_price(_BARCODE_RE.sub(" ", line))


def _barcode_item(price_line: str, name_line: Optional[str]) -> Optional[Item]:
    """Build an item from a barcode+prices line and the name printed above it."""
    line = prepare_line(price_line)
    line = _LONG_CODE_RE.sub(lambda m: " " * len(m.group(0)), line)
    tokens = find_money_tokens(line)
    if not tokens:
        return None
    roles = _assign_roles(tokens, _UNIT_HINT_RE.search(line) is not None)
    own_name = _clean_name(line, roles.used)
    if name_line is not None:
        name = re.sub(r"^[\W_]+|[\W_]+$", "", normalize_text(name_line)).strip()
        raw = f"{normalize_text(name_line)} | {normalize_text(price_line)}"
    else:
        name = own_name if letter_count(own_name) >= 2 else ""
        raw = normalize_text(price_line)
    return Item(
        name=name or "(unnamed item)",
        quantity=round(roles.quantity, 3),
        unit_price=round(roles.unit_price, 2),
        line_total=round(roles.line_total, 2),
        # The numbers are reliable; a missing name lowers confidence a little.
        confidence=roles.confidence * (1.0 if name else 0.85),
        raw_line=raw,
    )


def _is_name_candidate(text: str) -> bool:
    """Could this line be an item name printed above its barcode line?"""
    if letter_count(text) < 2 or _is_barcode_price_line(text):
        return False
    if classify_line(text).kind is not None or line_has_date(text) or is_column_header(text):
        return False
    return _PHONE_RE.search(normalize_text(text)) is None


def _extract_barcode_layout(
    lines: Sequence[str], start: int, end: int, line_confidences: Optional[Sequence[float]]
) -> list[Item]:
    """Items for receipts that print the name on one line and qty/price/total + barcode on the next.

    Example (Egyptian supermarket)::

        بيبسي 2.43 لتر
        70.00   35.00   2   6223001366041
    """
    items: list[Item] = []
    previous_barcode = start - 1
    for index in range(start, end):
        if not _is_barcode_price_line(lines[index]):
            continue
        # The name is the closest name-like line since the previous barcode line.
        name_index = None
        for candidate in range(index - 1, previous_barcode, -1):
            if _is_name_candidate(lines[candidate]):
                name_index = candidate
                break
        item = _barcode_item(lines[index], lines[name_index] if name_index is not None else None)
        previous_barcode = index
        if item is None:
            continue
        if line_confidences and index < len(line_confidences):
            item.confidence *= 0.6 + 0.4 * max(0.0, min(1.0, float(line_confidences[index])))
        item.line_index = index
        items.append(item)
    return items


def extract_items(lines: Sequence[str], line_confidences: Optional[Sequence[float]] = None) -> list[Item]:
    """Extract line items from OCR lines.

    Two layouts are supported:
    * one line per item: ``Milk  2 x 15.00  30.00``
    * barcode layout: the name on one line, then prices and a barcode on the
      next line (used when at least two barcode+price lines are found).

    Args:
        lines: OCR lines, top to bottom.
        line_confidences: OCR confidence per line (0-1), optional.
    """
    start, end = _item_region(lines)
    barcode_lines = sum(1 for index in range(start, end) if _is_barcode_price_line(lines[index]))
    if barcode_lines >= 2:
        return _extract_barcode_layout(lines, start, end, line_confidences)

    # If the receipt prints prices with decimals (almost all do), an "item"
    # without a decimal amount is probably a header line such as "WABOOR 2".
    require_decimals = any(_has_price(lines[index]) for index in range(start, end))
    items: list[Item] = []
    for index in range(start, end):
        text = lines[index]
        # Keyword lines (totals, payment, footer) are not items. Header-noise
        # words are allowed when the line has a price: "Phone Charger 1 x 552.00".
        kind = classify_line(text).kind
        if kind is not None and not (kind == KIND_HEADER_NOISE and _has_price(text)):
            continue
        if line_has_date(text) or _PHONE_RE.search(normalize_text(text)) or is_column_header(text):
            continue
        if require_decimals and not _has_price(text):
            continue
        item = parse_item_line(text)
        if item is None:
            continue
        if line_confidences and index < len(line_confidences):
            item.confidence *= 0.6 + 0.4 * max(0.0, min(1.0, float(line_confidences[index])))
        item.line_index = index
        items.append(item)
    return items
