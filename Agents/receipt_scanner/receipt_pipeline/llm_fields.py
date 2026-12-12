"""Merge a second reading of the receipt with the first one.

The second reading is either Gemini's JSON answer or the fields parsed from a
second OCR engine (for example EasyOCR as a "second opinion" after
Tesseract). The rules are the same:

* **Both agree** -> keep the value, raise the confidence (no review needed).
* **Only one has a value** -> use it (0.85 confidence).
* **They disagree** -> a value verified by arithmetic (subtotal + tax =
  total) or by the merchant dictionary wins. Otherwise ``MergePolicy``
  decides which reading to keep, and the confidence drops below the review
  threshold so the app asks the user.

Everything the second reading returns is validated first (real dates,
positive numbers, known currencies), because a language model can return
well-formed JSON with wrong content.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass
from typing import Any, Optional

from .consistency import tolerance
from .parsing.merchant import match_known_merchant
from .schemas import AmountField, DateField, Item, MerchantField, ScanResult, TotalField
from .text_normalize import normalize_digits
from .metrics import text_similarity

AGREE_CONFIDENCE = 0.95
MODEL_ONLY_CONFIDENCE = 0.85
DISAGREE_CONFIDENCE = 0.65  # below every review threshold on purpose (merchant/date: 0.70, total: 0.75)
KNOWN_CURRENCIES = {"EGP", "USD", "EUR", "SAR", "AED", "GBP", "KWD", "QAR"}


def _as_number(value: Any) -> Optional[float]:
    """Accept 12.5, "12.50", "١٢٫٥٠", "1,234.00"; reject negatives and junk."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
    else:
        text = normalize_digits(str(value)).replace(",", "").strip()
        if text.startswith("-") or text.startswith("("):
            return None  # negative amounts are not valid totals or prices
        text = re.sub(r"[^\d.]", "", text)
        if not text or text.count(".") > 1:
            return None
        number = float(text)
    return round(number, 2) if 0 <= number < 1_000_000 else None


def _as_date(value: Any, today: dt.date) -> Optional[str]:
    if not value:
        return None
    try:
        date = dt.date.fromisoformat(normalize_digits(str(value)).strip()[:10])
    except ValueError:
        return None
    if date.year < 2000 or date > today + dt.timedelta(days=1):
        return None
    return date.isoformat()


def _as_time(value: Any) -> Optional[str]:
    match = re.match(r"^\s*([01]?\d|2[0-3]):([0-5]\d)", normalize_digits(str(value or "")))
    return f"{int(match.group(1)):02d}:{match.group(2)}" if match else None


def _as_items(value: Any, source: str) -> list[Item]:
    items: list[Item] = []
    if not isinstance(value, list):
        return items
    for entry in value:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name") or "").strip()
        line_total = _as_number(entry.get("line_total"))
        if not name or line_total is None:
            continue
        quantity = _as_number(entry.get("quantity")) or 1.0
        unit_price = _as_number(entry.get("unit_price"))
        if unit_price is None:
            unit_price = round(line_total / quantity, 2) if quantity else line_total
        raw = str(entry.get("raw_line") or f"[{source}] {name}")
        items.append(Item(name=name, quantity=quantity, unit_price=unit_price, line_total=line_total,
                          confidence=float(entry.get("confidence") or MODEL_ONLY_CONFIDENCE), raw_line=raw))
    return items


@dataclass
class MergePolicy:
    """How to combine a second reading with the first one.

    Attributes:
        source: Name used in ``source`` fields and warnings ("gemini", "easyocr").
        prefer_other: On an unverified disagreement, take the second reading
            (True) or keep the first one (False). Either way the field's
            confidence drops below the review threshold.
        other_total_verified: The second reading's total passed its own
            arithmetic check (subtotal + tax = total, or cash - change).
        recheck_arithmetic: Also redo that check here from the reading's
            subtotal/tax/total. True for Gemini (it sends no verdict); False
            for OCR engines, whose parser already checked it with more
            information (decimal digits, tax lines) and said no.
    """

    source: str = "gemini"
    prefer_other: bool = True
    other_total_verified: bool = False
    recheck_arithmetic: bool = True


def _merge_total(result: ScanResult, value: Optional[float], policy: MergePolicy) -> None:
    rule = result.fields.total
    name = policy.source
    if value is None:
        return
    if rule.value is None:
        # Only the second engine found a total. Without arithmetic behind it,
        # it is one engine's guess: show it, but ask the user to check it.
        confidence = 0.9 if policy.other_total_verified else DISAGREE_CONFIDENCE
        result.fields.total = TotalField(value=value, confidence=confidence,
                                         source=name + ("+crosscheck" if policy.other_total_verified else ""))
    elif abs(rule.value - value) <= 0.01:
        rule.confidence = max(rule.confidence, AGREE_CONFIDENCE)
        rule.source += f"+{name}_agrees"
    elif "crosscheck" in rule.source:
        result.warnings.append(f"{name} read the total as {value:.2f}; kept {rule.value:.2f} because the arithmetic confirms it.")
    elif policy.other_total_verified:
        result.warnings.append(f"Total changed from {rule.value:.2f} to {value:.2f}: {name}'s reading adds up, the first one did not.")
        result.fields.total = TotalField(value=value, confidence=0.9, source=f"{name}+crosscheck")
    elif policy.prefer_other:
        result.warnings.append(f"The first reading of the total was {rule.value:.2f} but {name} read {value:.2f}; using {name}'s value, please confirm.")
        result.fields.total = TotalField(value=value, confidence=DISAGREE_CONFIDENCE, source=f"{name}(readings_disagree)")
    else:
        result.warnings.append(f"{name} read the total as {value:.2f} instead of {rule.value:.2f}; please confirm.")
        rule.confidence = min(rule.confidence, DISAGREE_CONFIDENCE)


def _merge_merchant(result: ScanResult, name: Optional[str], policy: MergePolicy) -> None:
    if not name or not str(name).strip():
        return
    name = str(name).strip()
    known = match_known_merchant(name, threshold=0.85)
    value = known[0].name if known else name
    category = known[0].category if known else None
    rule = result.fields.merchant
    if rule.value is None:
        # Filled by the second engine alone: trust a dictionary match, but an
        # unknown name (possibly OCR noise from a logo) goes to review.
        result.fields.merchant = MerchantField(value=value, confidence=MODEL_ONLY_CONFIDENCE if known else DISAGREE_CONFIDENCE,
                                               source="dictionary" if known else "header_line", category_hint=category)
    elif text_similarity(rule.value, value) >= 0.8 or text_similarity(rule.value, name) >= 0.8:
        rule.confidence = max(rule.confidence, AGREE_CONFIDENCE)
        if known and rule.source != "dictionary":
            rule.value, rule.source, rule.category_hint = value, "dictionary", category
    elif rule.source == "dictionary" and rule.confidence >= 0.9:
        result.warnings.append(f"{policy.source} read the shop as '{name}'; kept the dictionary match '{rule.value}'.")
    elif known or policy.prefer_other:
        # A dictionary match on the second reading beats an unmatched first reading.
        result.warnings.append(f"The first reading of the shop was '{rule.value}' but {policy.source} read '{name}'; using '{value}'.")
        # The contract's merchant sources are dictionary | header_line | none.
        result.fields.merchant = MerchantField(value=value, confidence=MODEL_ONLY_CONFIDENCE if known else DISAGREE_CONFIDENCE,
                                               source="dictionary" if known else "header_line", category_hint=category)
    else:
        rule.confidence = min(rule.confidence, DISAGREE_CONFIDENCE)


def _merge_date(result: ScanResult, date: Optional[str], time_value: Optional[str], policy: MergePolicy) -> None:
    rule = result.fields.date
    if date is None:
        if rule.time is None and time_value:
            rule.time = time_value
        return
    if rule.value is None:
        result.fields.date = DateField(value=date, time=time_value, confidence=MODEL_ONLY_CONFIDENCE, source=policy.source)
    elif rule.value == date:
        if not rule.ambiguous:
            rule.confidence = max(rule.confidence, AGREE_CONFIDENCE)
        rule.source += f"+{policy.source}_agrees"
        rule.time = rule.time or time_value
    elif policy.prefer_other:
        result.warnings.append(f"The first reading of the date was {rule.value} but {policy.source} read {date}; using {policy.source}'s value, please confirm.")
        result.fields.date = DateField(value=date, time=time_value or rule.time, confidence=DISAGREE_CONFIDENCE,
                                       source=f"{policy.source}(readings_disagree)")
    else:
        result.warnings.append(f"{policy.source} read the date as {date} instead of {rule.value}; please confirm.")
        rule.confidence = min(rule.confidence, DISAGREE_CONFIDENCE)


def _target_items_sum(result: ScanResult) -> Optional[float]:
    fields = result.fields
    if fields.subtotal.value is not None:
        return fields.subtotal.value
    if fields.total.value is None:
        return None
    return fields.total.value - (fields.tax.value or 0) - (fields.service.value or 0) + (fields.discount.value or 0)


def apply_structured_fields(
    result: ScanResult,
    data: dict[str, Any],
    today: dt.date,
    policy: Optional[MergePolicy] = None,
) -> None:
    """Merge a second reading (Gemini JSON, or another OCR engine's parsed fields) into ``result``.

    ``data`` uses the keys merchant, date, time, currency, subtotal, tax,
    service, discount, total and items (each item: name, quantity,
    unit_price, line_total).
    """
    policy = policy or MergePolicy()
    fields = result.fields
    # Secondary amounts first, so the total and items can be checked against them.
    other_amounts = {name: _as_number(data.get(name)) for name in ("subtotal", "tax", "service", "discount")}
    other_total = _as_number(data.get("total"))
    other_arithmetic_ok = policy.other_total_verified or (
        policy.recheck_arithmetic
        and other_total is not None and other_amounts["subtotal"] is not None
        and abs(other_amounts["subtotal"] + (other_amounts["tax"] or 0) + (other_amounts["service"] or 0)
                - (other_amounts["discount"] or 0) - other_total) <= tolerance(other_total)
    )
    policy = MergePolicy(policy.source, policy.prefer_other, other_arithmetic_ok, policy.recheck_arithmetic)
    rule_verified = "crosscheck" in fields.total.source
    for name, value in other_amounts.items():
        current: AmountField = getattr(fields, name)
        if value is None:
            continue
        if current.value is None or (other_arithmetic_ok and not rule_verified and abs(current.value - value) > 0.01):
            setattr(fields, name, AmountField(value=value, confidence=MODEL_ONLY_CONFIDENCE))

    _merge_total(result, other_total, policy)
    _merge_merchant(result, data.get("merchant"), policy)
    _merge_date(result, _as_date(data.get("date"), today), _as_time(data.get("time")), policy)

    currency = str(data.get("currency") or "").strip().upper()
    if currency in KNOWN_CURRENCIES:
        if fields.currency.value == currency:
            fields.currency.source = "detected"
            fields.currency.confidence = max(fields.currency.confidence, 0.9)
        elif fields.currency.source == "default":
            # The second engine saw a currency the first did not. Keep that
            # engine's own confidence: a lone "$" stays below the review line.
            other_confidence = data.get("_currency_confidence")
            fields.currency.value = currency
            fields.currency.source = "detected"
            fields.currency.confidence = min(0.9, float(other_confidence)) if isinstance(other_confidence, (int, float)) else 0.9

    other_items = _as_items(data.get("items"), policy.source)
    if other_items:
        target = _target_items_sum(result)
        first_sum = sum(item.line_total or 0 for item in result.items)
        other_sum = sum(item.line_total or 0 for item in other_items)
        if not result.items:
            result.items = other_items
        elif target is not None:
            first_error, other_error = abs(first_sum - target), abs(other_sum - target)
            # Keep the list whose sum is closer to the subtotal; on a tie use the policy.
            if other_error < first_error - 0.01 or (abs(other_error - first_error) <= 0.01 and policy.prefer_other):
                result.items = other_items
