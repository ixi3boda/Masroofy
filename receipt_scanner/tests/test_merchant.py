from receipt_pipeline.parsing.merchant import KNOWN_MERCHANTS, extract_merchant


def test_dictionary_has_at_least_40_merchants_with_both_scripts():
    assert len(KNOWN_MERCHANTS) >= 40
    with_arabic = [m for m in KNOWN_MERCHANTS if any("\u0600" <= ch <= "ۿ" for a in m.aliases for ch in a)]
    assert len(with_arabic) >= 35


def test_arabic_alias_matches():
    result = extract_merchant(["كارفور مصر", "فرع سموحة"])
    assert result.value == "Carrefour"
    assert result.source == "dictionary"
    assert result.category_hint == "Groceries"


def test_noisy_ocr_fuzzy_match():
    result = extract_merchant(["CARREF0UR", "Branch: Smouha"])
    assert result.value == "Carrefour"


def test_header_fallback_skips_phone_and_tax_lines():
    lines = ["Tel: 01012345678", "Tax Reg No: 123-456-789", "Al Nour Market", "Date 12/03/2026"]
    result = extract_merchant(lines)
    assert result.value == "Al Nour Market"
    assert result.source == "header_line"


def test_generic_words_do_not_cause_false_match():
    assert extract_merchant(["Dr. Hany Pharmacy"]).source == "header_line"


def test_month_name_is_not_a_merchant():
    lines = ["سمارت موبايل سنتر", "التاريخ: ١٤ أكتوبر ٢٠٢٥"]
    assert extract_merchant(lines).value == "سمارت موبايل سنتر"


def test_no_merchant_when_no_text():
    assert extract_merchant([]).source == "none"
