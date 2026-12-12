from receipt_pipeline.categorizer import CATEGORIES, categorize


def test_merchant_based_category():
    result = categorize("Carrefour", "Groceries", ["anything"], "")
    assert result.value == "Groceries"
    assert result.value_ar == CATEGORIES["Groceries"]
    assert result.confidence >= 0.85


def test_merchant_category_from_name_only():
    assert categorize("Shell", None, [], "").value == "Transport & Fuel"


def test_keyword_based_category_arabic_and_english():
    result = categorize("Unknown Shop", None, ["لبن كامل الدسم", "Bread", "أرز"], "")
    assert result.value == "Groceries"
    assert result.matched_keywords


def test_pharmacy_keywords():
    assert categorize(None, None, ["Panadol Extra", "Cough Syrup"], "").value == "Health & Pharmacy"


def test_other_fallback_with_low_confidence():
    result = categorize(None, None, ["Widget"], "nothing useful")
    assert result.value == "Other"
    assert result.confidence < 0.5


def test_optional_model_hook_used_when_rules_unsure():
    class FakeModel:
        def predict(self, text, items):
            return "Education", 0.8

    assert categorize(None, None, ["Widget"], "", model=FakeModel()).value == "Education"


def test_store_type_word_in_unknown_merchant_name():
    # A supermarket that sells Pepsi is still Groceries.
    result = categorize("KH GOMLA MARKET", None, ["بيبسي 2.43 لتر", "اكواب ورقيه"], "")
    assert result.value == "Groceries"
    assert categorize("صيدلية د. هاني", None, [], "").value == "Health & Pharmacy"
    assert categorize("Layali Cafe", None, [], "").value == "Dining & Cafes"
