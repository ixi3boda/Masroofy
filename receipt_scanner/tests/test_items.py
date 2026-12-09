import pytest

from receipt_pipeline.parsing.items import extract_items, parse_item_line


def test_qty_x_unit_total():
    item = parse_item_line("Milk 2 x 15.00 30.00")
    assert (item.name, item.quantity, item.unit_price, item.line_total) == ("Milk", 2.0, 15.0, 30.0)
    assert item.confidence >= 0.9


def test_arabic_name_with_numbers_on_left():
    item = parse_item_line("30.00 15.00 x 2 لبن")
    assert item.name == "لبن"
    assert item.quantity == 2.0
    assert item.line_total == 30.0


def test_weighted_item():
    item = parse_item_line("Tomatoes 1.250 kg x 45.00 = 56.25")
    assert item.name == "Tomatoes"
    assert item.quantity == pytest.approx(1.25)
    assert item.unit_price == 45.00
    assert item.line_total == 56.25


def test_weight_under_one_kilo():
    item = parse_item_line("جبنة بيضاء 0.991 كجم x 150.25 148.90")
    assert item.quantity == pytest.approx(0.991)
    assert item.unit_price == 150.25


def test_single_number_is_line_total():
    item = parse_item_line("Bread 15.00")
    assert item.quantity == 1.0
    assert item.line_total == 15.0


def test_quantity_and_total_layout():
    item = parse_item_line("2 Pepsi 30.00")
    assert item.quantity == 2.0
    assert item.unit_price == 15.0


def test_keyword_header_and_date_lines_excluded():
    lines = [
        "Al Nour Market",
        "Tel: 01012345678",
        "Date: 14/03/2026",
        "Item Qty Price Total",
        "Milk 2 x 15.00 30.00",
        "Phone Case 1 x 120.00 120.00",
        "Subtotal 150.00",
        "VAT 14% 21.00",
        "Total 171.00",
        "Cash 200.00",
    ]
    items = extract_items(lines)
    assert [item.name for item in items] == ["Milk", "Phone Case"]


def test_number_only_lines_are_not_items():
    assert parse_item_line("30.00 15.00") is None


def test_barcode_layout_name_line_then_price_line():
    # Real Egyptian supermarket layout: name, then "total unit qty barcode".
    lines = [
        "KH GOMLA MARKET",
        "الصنف الكمية السعر القيمة",
        "بيبسي 2.43 لتر",
        "70.00 35.00 2 6223001366041",
        "سبرايت 2.45 لتر",
        "39.50 39.50 1 5449000298201",
        "اكواب بلاستيك شفاف 10 ق",
        "28.06 50 8 2089010000017",  # OCR misread 3.50 as 50
        "عدد القطع 19 الإجمالي 137.50",
    ]
    items = extract_items(lines)
    assert [item.name for item in items] == ["بيبسي 2.43 لتر", "سبرايت 2.45 لتر", "اكواب بلاستيك شفاف 10 ق"]
    assert [item.line_total for item in items] == [70.00, 39.50, 28.06]
    assert items[0].quantity == 2.0 and items[0].unit_price == 35.0
    assert items[2].quantity == 8.0  # decimal amount kept as total when arithmetic fails


def test_line_without_decimal_price_is_not_an_item():
    items = extract_items(["Al Nour Market", "WABOOR 2", "Milk 2 x 15.00 30.00", "Total 30.00"])
    assert [item.name for item in items] == ["Milk"]
