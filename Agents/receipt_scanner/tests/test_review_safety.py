"""A wrong value must never be shown as "no need to check".

Each test reproduces a case from a real benchmark run (PaddleOCR + Tesseract
on Windows, results.csv) where a field was wrong but not flagged for review.
"""

from __future__ import annotations

import datetime as dt

from receipt_pipeline.consistency import check_consistency
from receipt_pipeline.llm_fields import MergePolicy, apply_structured_fields
from receipt_pipeline.parsing import extract_amounts, extract_items
from receipt_pipeline.parsing.currency import detect_currency
from receipt_pipeline.schemas import ScanResult, TotalField

TODAY = dt.date(2026, 12, 9)


def test_total_that_lost_its_decimals_does_not_add_up():
    # 011_mixed_clean: items add up to 690.84, the total line was read as 690.00.
    lines = ["Latte 2 x 85.42 170.84", "Cheesecake 520.00", "Subtotal 690.84", "Total 690.00"]
    amounts = extract_amounts(lines)
    assert "crosscheck" not in amounts.total.source
    assert amounts.total.confidence < 0.75
    consistency = check_consistency(
        extract_items(lines), amounts.total, amounts.subtotal, amounts.tax, amounts.service, amounts.discount
    )
    assert consistency.total_consistent is False


def test_total_without_decimals_on_a_receipt_with_piastres_is_flagged():
    # 006_en_heavy: "526.59" was read as "526", nothing else to compare with.
    amounts = extract_amounts(["Kazyon", "Milk 1L 45.75", "Rice 5kg 480.84", "TOTAL 526"])
    assert amounts.total.value == 526.0
    assert amounts.total.confidence < 0.75


def test_round_totals_are_fine_when_the_receipt_has_no_piastres():
    amounts = extract_amounts(["Koshary 40.00", "Pepsi 20.00", "Subtotal 60.00", "Total 60.00"])
    assert amounts.total.value == 60.0 and amounts.total.confidence >= 0.95


def test_second_engine_cannot_verify_a_total_with_loose_arithmetic():
    # 013_ar_medium: PaddleOCR had no total; Tesseract read 425 (truth 208.21)
    # with a subtotal 1% away, which used to count as "verified".
    result = ScanResult(receipt_id="t")
    apply_structured_fields(
        result, {"total": 425.0, "subtotal": 421.5}, TODAY, MergePolicy(source="tesseract", other_total_verified=False)
    )
    assert result.fields.total.value == 425.0
    assert result.fields.total.confidence < 0.75  # shown, but must be checked


def test_unknown_merchant_from_second_engine_goes_to_review():
    # 007_ar_heavy: Tesseract's logo noise "3 1 ء 03 ا م Beane" filled an empty merchant.
    result = ScanResult(receipt_id="m")
    apply_structured_fields(result, {"merchant": "3 1 ء 03 ا م Beane ع مشاه"}, TODAY, MergePolicy(source="tesseract"))
    assert result.fields.merchant.confidence < 0.70
    known = ScanResult(receipt_id="k")
    apply_structured_fields(known, {"merchant": "Carrefour"}, TODAY, MergePolicy(source="tesseract"))
    assert known.fields.merchant.confidence >= 0.70  # a dictionary match is still trusted


def test_dollar_sign_alone_is_not_enough_for_usd():
    # 004_ar_medium / 017_mixed_heavy: an OCR "$" turned an Egyptian receipt into USD.
    weak = detect_currency(["مصر للبترول", "بنزين 92 $ 3244.44"])
    assert weak.value == "USD" and weak.confidence < 0.60
    strong = detect_currency(["Total USD 25.00", "Paid $ 25.00"])
    assert strong.value == "USD" and strong.confidence >= 0.60
    assert detect_currency(["Total 25.00 EGP"]).confidence >= 0.60


def test_verified_total_still_wins_over_a_disagreeing_second_engine():
    result = ScanResult(receipt_id="v")
    result.fields.total = TotalField(value=285.0, confidence=0.95, source="keyword:total+crosscheck")
    apply_structured_fields(result, {"total": 258.0}, TODAY, MergePolicy(source="tesseract"))
    assert result.fields.total.value == 285.0 and result.fields.total.confidence >= 0.95


# ---- Second benchmark run (after the first fixes): 6 silent errors left ----


def test_subtotal_is_not_taken_as_the_total_when_a_vat_line_was_missed():
    # 011_mixed_clean (PaddleOCR): the Arabic words of the VAT and total lines
    # were garbled, so "606.00" (before tax) won and even matched the items.
    lines = [
        "Fresh Orange Juice 2 x 75.25 150.50", "Croissant 2 x 68.25 136.50", "Espresso 1 x 318.00 318.00",
        "Total 606.00", "ﺔﻓﺎﻀﻤﻟا 14% 84.84", "ﻲﻟﺎﻤﺟﻹا 690.84", "فيزا ****1168 690.84",
    ]
    amounts = extract_amounts(lines)
    assert amounts.total.value == 690.84
    assert amounts.tax.value == 84.84


def test_total_without_its_vat_is_flagged_when_the_real_total_was_not_read():
    lines = ["Benzine 92 23.00 L x 18.50 425.50", "Benzine 95 20.00 L x 19.75 395.00", "Total 820.50", "ﺔﺒﻳﺮﺿ 14% 114.87"]
    amounts = extract_amounts(lines)
    assert amounts.total.value == 820.50 and amounts.total.confidence < 0.75


def test_vat_already_inside_the_total_is_left_alone():
    amounts = extract_amounts(["Item 100.00", "VAT 14% 14.00", "Total 114.00"])
    assert amounts.total.value == 114.00 and amounts.total.confidence >= 0.75


def test_total_with_one_decimal_digit_is_flagged():
    # 004_ar_medium: "3,244.44" read as "3,244.4".
    lines = ["زيت موتور 2 x 843.25 1,686.50", "بنزين 92 552.00", "بنزين 95 607.50", "الإجمالي 3,244.4 ج.م", "نقدي 3,250.00"]
    amounts = extract_amounts(lines)
    assert amounts.total.value == 3244.4 and amounts.total.confidence < 0.75


def test_ocr_second_opinion_is_not_reverified_with_its_own_rounded_numbers():
    # 004_ar_medium: Tesseract's parser did NOT verify 3244.40, but 2846 + 398.44
    # is within 0.10 of it, which used to make the merge call it verified.
    result = ScanResult(receipt_id="o")
    result.fields.total = TotalField(value=3250.0, confidence=0.6, source="keyword:total")
    reading = {"total": 3244.4, "subtotal": 2846.0, "tax": 398.44}
    apply_structured_fields(result, reading, TODAY, MergePolicy(source="tesseract", prefer_other=False, recheck_arithmetic=False))
    assert result.fields.total.confidence < 0.75


def test_foreign_currency_from_second_engine_keeps_its_low_confidence():
    # 017_mixed_heavy: Tesseract's lone "$" (confidence 0.55) became USD at 0.9.
    result = ScanResult(receipt_id="c")
    apply_structured_fields(result, {"currency": "USD", "_currency_confidence": 0.55}, TODAY, MergePolicy(source="tesseract"))
    assert result.fields.currency.value == "USD" and result.fields.currency.confidence < 0.60
