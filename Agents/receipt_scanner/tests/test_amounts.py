import pytest

from receipt_pipeline.parsing.amounts import extract_amounts, find_money_tokens, parse_amount


@pytest.mark.parametrize(
    "text, expected",
    [
        ("الإجمالي ٢٥٠٫٥٠ ج.م", 250.50),
        ("TOTAL EGP 1,234.00", 1234.00),
        ("1234.5", 1234.5),
        ("1 234.50", 1234.50),
        ("250.00 ج.م", 250.00),
        ("EGP 250", 250.0),
        ("LE 250", 250.0),
        ("L.E 250", 250.0),
        ("E£250", 250.0),
        ("٢٥٠٫٠٠", 250.0),
        ("250 جنيه", 250.0),
    ],
)
def test_money_token_formats(text, expected):
    assert parse_amount(text) == pytest.approx(expected)


def test_phone_number_never_an_amount():
    assert find_money_tokens("Tel: 01012345678") == []
    result = extract_amounts(["Hotline 01012345678", "Bread 15.00"])
    assert result.total.value == 15.00


def test_dates_times_percent_and_tax_ids_ignored():
    assert find_money_tokens("14/03/2026 14:32") == []
    assert find_money_tokens("VAT 14%") == []
    assert find_money_tokens("Tax Reg No: 123-456-789") == []


def test_total_keyword_on_same_line():
    result = extract_amounts(["Milk 30.00", "Total 30.00"])
    assert result.total.value == 30.00
    assert result.total.source.startswith("keyword")


def test_total_amount_on_next_line():
    result = extract_amounts(["Bread 20.00", "الإجمالي", "20.00 ج.م"])
    assert result.total.value == 20.00
    assert "next_line" in result.total.source


def test_payment_and_change_lines_never_total():
    lines = ["Milk 2 x 15.00 30.00", "Subtotal 450.50", "TOTAL 450.50", "Cash 500.00", "الباقي 49.50"]
    result = extract_amounts(lines)
    assert result.total.value == 450.50


def test_payment_lines_excluded_from_fallback():
    result = extract_amounts(["Milk 30.00", "Cash 500.00", "Change 470.00"])
    assert result.total.value == 30.00
    assert result.total.source == "fallback:largest_amount"
    assert result.total.confidence < 0.5


def test_subtotal_vat_total_extraction_and_crosscheck():
    lines = ["Subtotal 250.00", "VAT 14% 35.00", "Total 285.00"]
    result = extract_amounts(lines)
    assert result.subtotal.value == 250.00
    assert result.tax.value == 35.00
    assert result.total.value == 285.00
    assert "crosscheck" in result.total.source
    assert result.total.confidence >= 0.95


def test_arabic_subtotal_beats_total_keyword():
    lines = ["الإجمالي قبل الضريبة 100.00", "ضريبة القيمة المضافة 14% 14.00", "الإجمالي بعد الضريبة 114.00"]
    result = extract_amounts(lines)
    assert result.subtotal.value == 100.00
    assert result.total.value == 114.00


def test_service_and_discount():
    lines = ["Subtotal 200.00", "Discount 20.00", "Service 12% 21.60", "VAT 14% 28.22", "Total 229.82"]
    result = extract_amounts(lines)
    assert result.discount.value == 20.00
    assert result.service.value == 21.60
    assert "crosscheck" in result.total.source


def test_misread_total_recovered_from_card_line():
    lines = ["المجموع 744.00", "ضريبة %14 104.16", "الإجمالي 6 ج.م", "فيزا ****1660 848.16"]
    result = extract_amounts(lines)
    assert result.total.value == 848.16
    assert result.total.confidence < 0.75  # recovered values are sent to review


def test_total_on_item_count_line_and_cash_change_check():
    # Real Egyptian receipt layout: "number of pieces 19   total 247.00"
    lines = ["بيبسي 2.43 لتر", "70.00 35.00 2 6223001366041", "عدد القطع 19 الإجمالي 247.00",
             "نقدي: 300.00", "الباقي: 53.00"]
    result = extract_amounts(lines)
    assert result.total.value == 247.00
    assert "crosscheck" in result.total.source  # 300 - 53 = 247


def test_item_count_line_alone_is_never_the_total():
    result = extract_amounts(["Total 25.00", "Total Items: 5"])
    assert result.total.value == 25.00
