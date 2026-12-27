"""Parsing tests on hand-typed transcriptions of the real receipts in samples/real.

The text files in tests/fixtures are what a perfect OCR engine would read.
They test the parser alone (no OCR, no images), so they run anywhere.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest

from receipt_pipeline.categorizer import categorize
from receipt_pipeline.consistency import check_consistency
from receipt_pipeline.parsing import extract_amounts, extract_date, extract_items, extract_merchant
from receipt_pipeline.parsing.keywords import KIND_FEE, KIND_ITEM_COUNT, KIND_PAYMENT, classify_line

FIXTURES = Path(__file__).parent / "fixtures"
TODAY = dt.date(2026, 12, 9)

CASES = {
    # fixture: (merchant, date, time, total, item count, items sum, fees, category)
    "kh_gomla_market_b": ("KH GOMLA MARKET", "2026-03-19", "21:54", 485.50, 8, 485.50, None, "Groceries"),
    "al_baraka_delivery": ("البركة", "2026-10-31", "19:39", 526.00, 3, 495.00, 31.00, "Dining & Cafes"),
    "konafa_app": ("Konafa w basbosa", "2026-11-22", "02:07", 119.99, 1, 80.00, 31.99, "Dining & Cafes"),
}


def _lines(name: str) -> list[str]:
    return (FIXTURES / f"{name}.txt").read_text(encoding="utf-8").splitlines()


@pytest.mark.parametrize("name", sorted(CASES))
def test_real_receipt_fields(name: str) -> None:
    merchant, date, time, total, item_count, items_sum, fees, category = CASES[name]
    lines = _lines(name)
    amounts = extract_amounts(lines)
    found_merchant = extract_merchant(lines)
    date_field = extract_date(lines, None, "DMY", TODAY).field
    items = extract_items(lines)

    assert found_merchant.value == merchant
    assert date_field.value == date
    assert date_field.time == time
    assert amounts.total.value == pytest.approx(total)
    assert "crosscheck" in amounts.total.source
    assert len(items) == item_count
    assert sum(item.line_total or 0 for item in items) == pytest.approx(items_sum)
    if fees is None:
        assert amounts.fees.value is None
    else:
        assert amounts.fees.value == pytest.approx(fees)
    assert categorize(found_merchant.value, found_merchant.category_hint, [i.name for i in items], "\n".join(lines)).value == category

    consistency = check_consistency(
        items, amounts.total, amounts.subtotal, amounts.tax, amounts.service, amounts.discount, fees=amounts.fees
    )
    assert consistency.status == "match", consistency.explanation


def test_arabic_keyword_must_be_a_whole_word() -> None:
    # "مميزة" (special) contains "ميزة" (the Meeza card) but is not a payment line.
    assert classify_line("ليبتون شاى 50 فتلة توليفة مميزة").kind is None
    assert classify_line("دفع بميزة 100.00").kind == KIND_PAYMENT
    assert classify_line("والإجمالي 25.00").kind == "total"


def test_fee_and_item_count_lines() -> None:
    assert classify_line("Delivery fee EGP 26.99").kind == KIND_FEE
    assert classify_line("خدمة التوصيل: 31.00").kind == KIND_FEE
    assert classify_line("عدد الاصناف : 3.00").kind == KIND_ITEM_COUNT
    # A quantity-led line is an item even with "Promotion" in it.
    assert classify_line("2 x konafa creamy Promotion EGP 80.00").kind is None


def test_hotline_after_delivery_word_is_not_a_fee() -> None:
    amounts = extract_amounts(["Subtotal 100.00", "Total 100.00", "خدمه التوصيل 16099"])
    assert amounts.fees.value is None
    assert amounts.total.value == 100.00
