from receipt_pipeline.text_normalize import (
    fix_numeric_ocr_confusions,
    normalize_digits,
    normalize_for_matching,
    normalize_text,
    parse_number,
)


def test_arabic_indic_digits_to_ascii():
    assert normalize_digits("٠١٢٣٤٥٦٧٨٩") == "0123456789"


def test_persian_digits_to_ascii():
    assert normalize_digits("۰۱۲۳۴۵۶۷۸۹") == "0123456789"


def test_arabic_decimal_and_thousands_separators():
    assert normalize_digits("١٬٢٣٤٫٥٠") == "1234.50"
    assert normalize_digits("أ،ب") == "أ,ب"


def test_tatweel_and_diacritics_removed_for_matching():
    assert normalize_for_matching("الإجمالـــي") == "الاجمالي"
    assert normalize_for_matching("ال\u0652م\u064eج\u0652م\u064fوع\u064f") == "المجموع"


def test_hamza_and_letter_variants_unified():
    assert normalize_for_matching("أإآٱ") == "اااا"
    assert normalize_for_matching("مستشفى") == "مستشفي"
    assert normalize_for_matching("فاتورة") == "فاتوره"
    assert normalize_for_matching("مؤمن") == "مومن"
    assert normalize_for_matching("بيئة") == "بييه"


def test_latin_lowercased_and_spaces_collapsed():
    assert normalize_for_matching("  GRAND   Total ") == "grand total"


def test_display_form_keeps_letters():
    assert normalize_text("الإجمالي  ٢٥٠") == "الإجمالي 250"


def test_numeric_confusions_fixed_only_inside_numbers():
    assert fix_numeric_ocr_confusions("Total 1O.5O") == "Total 10.50"
    assert fix_numeric_ocr_confusions("1S0.00") == "150.00"
    assert fix_numeric_ocr_confusions("Oil SOLO 2B") == "Oil SOLO 2B"


def test_parse_number_handles_comma_dot_ambiguity():
    assert parse_number("1,234.50") == 1234.50
    assert parse_number("1.234,50") == 1234.50
    assert parse_number("250,50") == 250.50
    assert parse_number("1,250") == 1250.0
    assert parse_number("abc") is None
