"""Patterns found by running 200 real public receipts (SROIE, Malaysia) through the pipeline.

The same layouts exist on Egyptian receipts ("الإجمالي قبل الضريبة",
"Total incl. VAT", an address under the logo), so each case is tested in a
generic way. Lines are typed from the common SROIE layouts.
"""

from __future__ import annotations

import datetime as dt

import pytest

from receipt_pipeline.metrics import merchant_correct
from receipt_pipeline.parsing import extract_amounts, extract_date, extract_merchant
from receipt_pipeline.parsing.keywords import KIND_SUBTOTAL, KIND_TAX, KIND_TOTAL, classify_line
from receipt_pipeline.parsing.merchant import match_known_merchant


@pytest.mark.parametrize("line, kind", [
    ("Total Sales (Excluding GST) : 20.28", KIND_SUBTOTAL),
    ("TOTAL AMOUNT EXCL GST 68.00", KIND_SUBTOTAL),
    ("الإجمالي قبل الضريبة 100.00", KIND_SUBTOTAL),
    ("Total Sales (Inclusive of GST) : 21.50", KIND_TOTAL),
    ("Net Total (incl. VAT) 50.00", KIND_TOTAL),
    ("الإجمالي شامل الضريبة 114.00", KIND_TOTAL),
    ("Total GST : 1.22", KIND_TAX),
    ("GST @6% 4.08", KIND_TAX),
    ("Total 114.00", KIND_TOTAL),
])
def test_tax_words_decide_before_or_after_tax(line, kind):
    assert classify_line(line).kind == kind


def test_total_before_tax_is_not_the_total():
    # 35 of 200 SROIE totals were the amount before 6% GST (68.00 instead of 72.08).
    amounts = extract_amounts(["ITEM 68.00", "Total Amount Excl GST 68.00", "GST @6% 4.08", "Total Amount Incl GST 72.08"])
    assert amounts.total.value == 72.08 and "crosscheck" in amounts.total.source
    assert amounts.subtotal.value == 68.00 and amounts.tax.value == 4.08


def test_tax_amount_is_not_the_total():
    # 13 of 200 SROIE totals were the GST amount ("Total GST 1.22").
    lines = ["Total Sales (Excluding GST) : 20.28", "Total GST : 1.22", "Rounding : 0.00",
             "Total Sales (Inclusive of GST) : 21.50", "CASH : 50.00", "CHANGE : 28.50"]
    assert extract_amounts(lines).total.value == 21.50


def test_tax_summary_table_at_the_bottom_is_ignored():
    lines = ["ITEM 21.50", "TOTAL 21.50", "CASH 50.00", "CHANGE 28.50",
             "GST SUMMARY", "CODE AMOUNT GST", "SR 20.28 1.22", "TOTAL 20.28 1.22"]
    assert extract_amounts(lines).total.value == 21.50


@pytest.mark.parametrize("line", [
    "PANA JAYA ENTERPRISE",                   # ~ "Panda"
    "JALAN PANDAN 3/6A, TAMAN PANDAN JAYA",   # ~ "Panda"
    "BIRU PETROLEUM",                         # ~ "Misr Petroleum"
    "BUY SELL TRADE SDN. BHD.",               # ~ "Shell"
    "BENS INDEPENDENT GROCER SDN. BHD",       # ~ "Beano's"
    "Tel: 019011 2233",                       # ~ "19011 Pharmacies"
])
def test_known_shop_names_are_not_matched_by_accident(line):
    assert match_known_merchant(line) is None


@pytest.mark.parametrize("line, name", [
    ("CARREF0UR", "Carrefour"), ("KAZY0N", "Kazyon"), ("SHE11", "Shell"), ("كازيون", "Kazyon"),
    ("صيدليات 19011", "19011 Pharmacies"), ("فصر للبترول", "Misr Petroleum"), ("Panda Hypermarket", "Panda"),
])
def test_real_shop_names_still_match(line, name):
    match = match_known_merchant(line)
    assert match is not None and match[0].name == name


def test_address_line_is_not_the_shop_name():
    lines = ["LOT P.T. 2811, JALAN ANGSA", "99 SPEED MART S/B (519537-X)", "Milk 1L 5.35"]
    assert extract_merchant(lines).value == "99 SPEED MART S/B"
    assert extract_merchant(["15 شارع التحرير، الدقي", "مطعم الشبراوي", "فول 15.00"]).value == "مطعم الشبراوي"


def test_registration_number_is_removed_from_the_name():
    assert extract_merchant(["VIVOPAC MARKETING SDN BHD (1070687-M)", "Item 1.00"]).value == "VIVOPAC MARKETING SDN BHD"


def test_expiry_date_is_not_the_purchase_date():
    lines = ["Date: 05/03/2018 14:20", "Member points expire 31/05/2018"]
    assert extract_date(lines, None, "DMY", dt.date(2026, 12, 12)).field.value == "2018-03-05"
    lines = ["التاريخ 10/11/2026", "صالح حتى 31/12/2026"]
    assert extract_date(lines, None, "DMY", dt.date(2026, 12, 12)).field.value == "2026-11-10"


def test_merchant_metric_ignores_legal_forms():
    assert merchant_correct("POPULAR BOOK", ["POPULAR BOOK CO. (M) SDN BHD"])
    assert merchant_correct("99 SPEED MART", ["99 SPEED MART S/B"])
    assert not merchant_correct("POPULAR BOOK", ["MR. D.I.Y. (M) SDN BHD"])


def test_tax_label_with_space_split_amount_below_does_not_crash():
    # SROIE X51005447842: "GST" alone, then "0 05" on the next line.
    amounts = extract_amounts(["ITEM 0.90", "TOTAL 0.90", "GST", "0 05", "CASH 1.00", "CHANGE 0.10"])
    assert amounts.total.value == 0.90
