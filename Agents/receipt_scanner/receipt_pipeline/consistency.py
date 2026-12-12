"""Arithmetic consistency checks.

Receipts are self-checking: items add up to the subtotal, and subtotal +
tax + service - discount equals the total. When OCR misreads a digit one of
these equations breaks, which is a strong signal that the user should look.
A mismatch only adds a review reason; it never changes the total.
"""

from __future__ import annotations

from typing import Optional, Sequence

from .schemas import AmountField, Consistency, Item, TotalField


def tolerance(reference: float) -> float:
    """Allowed difference: 0.10 (tax rounding). Printed receipts add up exactly;
    a 1% tolerance let totals that lost their decimals (690.00 vs 690.84) pass."""
    return 0.10


def check_consistency(
    items: Sequence[Item],
    total: TotalField,
    subtotal: AmountField,
    tax: AmountField,
    service: AmountField,
    discount: AmountField,
    fees: Optional[AmountField] = None,
) -> Consistency:
    """Compare items, subtotal, tax/service/discount and total.

    Status values:
        ``match``: every available equation holds.
        ``mismatch``: at least one equation fails (see ``explanation``).
        ``no_items``: no items were read, and nothing else contradicts.
        ``insufficient_data``: items exist but there is no subtotal/total to compare.
    """
    result = Consistency()
    fee_value = fees.value if fees is not None and fees.value else 0.0
    extras = (tax.value or 0.0) + (service.value or 0.0) + fee_value - (discount.value or 0.0)
    extras_label = "tax + service" + (" + fees" if fee_value else "") + " - discount"
    messages: list[str] = []

    # Per-item check: quantity x unit price = line total.
    for item in items:
        if item.unit_price is None or item.line_total is None:
            continue
        expected_line = item.quantity * item.unit_price
        if abs(expected_line - item.line_total) > max(0.05, 0.02 * item.line_total):
            result.item_issues.append(
                f"'{item.name}': {item.quantity:g} x {item.unit_price:.2f} = {expected_line:.2f}, "
                f"but the line says {item.line_total:.2f}."
            )

    items_sum: Optional[float] = None
    if items:
        items_sum = round(sum(item.line_total or 0.0 for item in items), 2)
        result.items_sum = items_sum

    # Level 1: items vs subtotal.
    if items_sum is not None and subtotal.value is not None:
        ok = abs(items_sum - subtotal.value) <= tolerance(subtotal.value)
        result.items_consistent = ok
        messages.append(
            f"Items add up to {items_sum:.2f}, subtotal is {subtotal.value:.2f}" + (" (OK)." if ok else " (DIFFERENT).")
        )

    # Level 2: subtotal (or items) + extras vs total.
    base_for_total: Optional[float] = subtotal.value if subtotal.value is not None else items_sum
    if base_for_total is not None:
        result.expected_total = round(base_for_total + extras, 2)
    if total.value is not None and result.expected_total is not None:
        result.difference = round(total.value - result.expected_total, 2)
        ok = abs(result.difference) <= tolerance(total.value)
        label = "subtotal" if subtotal.value is not None else "items"
        if subtotal.value is None:
            result.items_consistent = ok
        result.total_consistent = ok if subtotal.value is not None else None
        messages.append(
            f"{label} + {extras_label} = {result.expected_total:.2f}, total is {total.value:.2f}"
            + (" (OK)." if ok else f" (off by {result.difference:+.2f}).")
        )

    if result.item_issues:
        messages.append("Item arithmetic problems: " + " ".join(result.item_issues))

    failed = result.items_consistent is False or result.total_consistent is False or bool(result.item_issues)
    if failed:
        result.status = "mismatch"
    elif not items:
        result.status = "no_items"
        messages.insert(0, "No item lines were read.")
    elif result.items_consistent is None and result.total_consistent is None:
        result.status = "insufficient_data"
        messages.append("No subtotal or total to compare the items with.")
    else:
        result.status = "match"
    result.explanation = " ".join(messages) if messages else "Nothing to compare."
    return result
