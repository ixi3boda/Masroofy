import pytest

from receipt_pipeline.parsing.currency import detect_currency


@pytest.mark.parametrize(
    "line, code",
    [
        ("TOTAL 250.00 EGP", "EGP"),
        ("الإجمالي 250.00 ج.م", "EGP"),
        ("250 جنيه", "EGP"),
        ("Total LE 250", "EGP"),
        ("Total L.E 250", "EGP"),
        ("E£250", "EGP"),
        ("Total $25.00", "USD"),
        ("25 USD", "USD"),
        ("€ 20.00", "EUR"),
        ("Total 30 SAR", "SAR"),
        ("المجموع 30 ر.س", "SAR"),
        ("Total 40 AED", "AED"),
    ],
)
def test_currency_detection(line, code):
    result = detect_currency([line])
    assert result.value == code
    assert result.source == "detected"


def test_default_currency_when_nothing_printed():
    result = detect_currency(["Total 100.00"])
    assert result.value == "EGP"
    assert result.source == "default"


def test_arabic_word_containing_jm_is_not_currency():
    assert detect_currency(["منتج جميل 100.00"]).source == "default"
