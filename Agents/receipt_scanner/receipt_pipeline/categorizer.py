"""Category suggestion (rule-based and explainable).

1. If the merchant was found in the known-merchant dictionary, use that
   merchant's category (high confidence).
1b. If an unknown merchant's name contains a shop-type word ("Market",
   "Pharmacy", "مطعم" ...), use that category.
2. Otherwise score every category by bilingual keyword hits in the item names
   (weight 2) and the full text (weight 1).
3. No hits, or a tie between the top two -> ``Other`` with low confidence.

A trained classifier can be plugged in later through the ``CategoryModel``
protocol (see the bottom of this file). Nothing here needs a model file.
"""

from __future__ import annotations

import re
from typing import Optional, Protocol, Sequence

from .parsing.merchant import get_merchant_category
from .schemas import CategoryField, Item
from .text_normalize import normalize_for_matching

# English key -> Arabic label shown in the app.
CATEGORIES: dict[str, str] = {
    "Groceries": "بقالة وسوبر ماركت",
    "Dining & Cafes": "مطاعم وكافيهات",
    "Transport & Fuel": "مواصلات ووقود",
    "Health & Pharmacy": "صحة وصيدلية",
    "Utilities & Telecom": "فواتير واتصالات",
    "Shopping & Electronics": "تسوق وإلكترونيات",
    "Clothing": "ملابس",
    "Entertainment": "ترفيه",
    "Education": "تعليم",
    "Other": "أخرى",
}

CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "Groceries": [
        "لبن", "حليب", "خبز", "عيش", "أرز", "رز", "سكر", "زيت", "جبنة", "جبن", "بيض", "مكرونة", "شاي", "عدس", "فول",
        "طماطم", "بطاطس", "خضار", "فاكهة", "دقيق", "سمنة", "زبادي", "مياه", "تونة", "منظف", "صابون",
        "milk", "bread", "rice", "sugar", "oil", "cheese", "eggs", "pasta", "tea", "lentils", "beans", "tomatoes",
        "potatoes", "vegetables", "fruit", "flour", "yogurt", "water", "tuna", "detergent", "soap", "butter",
        "supermarket", "market", "hypermarket", "سوبر ماركت", "ماركت",
    ],
    "Dining & Cafes": [
        "قهوة", "لاتيه", "كابتشينو", "اسبريسو", "شاي بالنعناع", "بيتزا", "برجر", "شاورما", "كشري", "فلافل", "طعمية",
        "ساندوتش", "عصير", "وجبة", "كيك", "مطعم", "كافيه", "حلويات", "دجاج مقلي",
        "سلطة", "بيبسي", "كانز", "مشويات", "كفتة", "كباب", "بطاطس محمرة", "كرواسون", "مارجريتا", "ستيك",
        "coffee", "latte", "cappuccino", "espresso", "mocha", "pizza", "burger", "shawarma", "sandwich", "juice",
        "meal", "combo", "fries", "cake", "restaurant", "cafe", "dessert", "chicken", "pasta alfredo",
        "salad", "pepsi", "cola", "koshary", "grill", "kofta", "kebab", "croissant", "margherita", "steak", "soda",
        "sauce", "cheddar", "nuggets", "broasted", "konafa", "kunafa", "basbosa",
        "فرخة", "نصف فرخة", "بروستد", "صوص", "كنافة", "بسبوسة",
    ],
    "Transport & Fuel": [
        "بنزين", "سولار", "وقود", "غاز", "لتر بنزين", "92", "95", "80", "رحلة", "أجرة", "غسيل سيارة",
        "fuel", "petrol", "gasoline", "diesel", "benzine", "trip", "ride", "fare", "car wash", "oil change",
    ],
    "Health & Pharmacy": [
        "دواء", "بنادول", "اقراص", "أقراص", "شراب", "مرهم", "فيتامين", "كمامة", "صيدلية", "روشتة", "حقن", "مضاد حيوي",
        "panadol", "tablet", "tablets", "syrup", "capsules", "ointment", "vitamin", "mask", "pharmacy", "antibiotic",
        "cream", "drops", "bandage", "brufen", "augmentin", "cataflam",
    ],
    "Utilities & Telecom": [
        "كارت شحن", "شحن رصيد", "باقة", "انترنت", "فاتورة كهرباء", "فاتورة مياه", "غاز طبيعي", "خط",
        "recharge", "top up", "bundle", "internet", "data", "electricity", "sim", "mobile line", "adsl",
    ],
    "Shopping & Electronics": [
        "شاحن", "سماعة", "موبايل", "لابتوب", "كابل", "تلفزيون", "ثلاجة", "غسالة", "بطارية", "جراب",
        "charger", "headphones", "earbuds", "mobile", "laptop", "cable", "tv", "fridge", "washing machine",
        "battery", "phone case", "power bank", "mouse", "keyboard",
    ],
    "Clothing": [
        "قميص", "بنطلون", "تيشيرت", "فستان", "جاكيت", "حذاء", "جزمة", "شراب قطن", "ملابس",
        "shirt", "t-shirt", "jeans", "trousers", "dress", "jacket", "shoes", "sneakers", "socks", "hoodie",
    ],
    "Entertainment": [
        "تذكرة", "سينما", "فيلم", "حفلة", "ملاهي", "بولينج", "اشتراك",
        "ticket", "cinema", "movie", "concert", "bowling", "popcorn", "subscription", "game",
    ],
    "Education": [
        "كتاب", "كشكول", "قلم", "أدوات مدرسية", "مصاريف دراسية", "كورس", "مكتبة",
        "book", "notebook", "pen", "pencil", "stationery", "tuition", "course", "school", "textbook",
    ],
}


# Shop-type words in an unknown merchant's name ("KH GOMLA MARKET",
# "Dr. Hany Pharmacy", "كافيه ليالي"). They describe the whole shop, so they
# are stronger evidence than individual items (a supermarket also sells Pepsi).
STORE_TYPE_WORDS: dict[str, list[str]] = {
    "Groceries": ["market", "supermarket", "hypermarket", "grocery", "gomla", "ماركت", "سوبر ماركت", "بقالة", "هايبر", "جملة", "تموين"],
    "Health & Pharmacy": ["pharmacy", "pharmacies", "صيدلية", "صيدليات"],
    "Dining & Cafes": [
        "restaurant", "cafe", "coffee", "grill", "kitchen", "broasted", "chicken", "pizza", "burger", "koshary",
        "konafa", "kunafa", "basbosa", "sweets", "bakery", "patisserie",
        "مطعم", "مطاعم", "كافيه", "مشويات", "كافتيريا", "بروست", "البروست", "دجاج", "فراخ", "بيتزا", "برجر", "كشري",
        "كنافة", "بسبوسة", "حلويات", "حلواني", "مخبز",
    ],
    "Transport & Fuel": ["petrol", "fuel", "gas station", "بنزينة", "محطة وقود"],
    "Shopping & Electronics": ["electronics", "mobile", "موبايل", "الكترونيات"],
    "Clothing": ["fashion", "clothing", "ملابس", "أزياء"],
    "Education": ["bookstore", "library", "stationery", "مكتبة"],
}


def category_from_store_type(merchant_name: Optional[str]) -> Optional[tuple[str, str]]:
    """``(category, word)`` if the merchant name contains a shop-type word."""
    if not merchant_name:
        return None
    name = normalize_for_matching(merchant_name)
    for category, words in STORE_TYPE_WORDS.items():
        for word in words:
            if _keyword_hits(name, normalize_for_matching(word)):
                return category, word
    return None


class CategoryModel(Protocol):
    """Optional hook for a trained classifier.

    Implement ``predict`` and pass the object to ``categorize(..., model=...)``.
    The model is only consulted when the rules are unsure (``Other`` or low
    confidence), so the explainable rules stay in charge.
    """

    def predict(self, text: str, items: Sequence[str]) -> tuple[str, float]:
        """Return ``(category_key, confidence)``."""


def _keyword_hits(text: str, keyword: str) -> int:
    """Count keyword occurrences; Latin words and numbers need word boundaries."""
    if re.search(r"[a-z0-9]", keyword):
        return len(re.findall(r"(?<![a-z0-9])" + re.escape(keyword) + r"(?![a-z0-9])", text))
    return text.count(keyword)


def categorize(
    merchant_name: Optional[str],
    merchant_category_hint: Optional[str],
    item_names: Sequence[str],
    full_text: str,
    model: Optional[CategoryModel] = None,
) -> CategoryField:
    """Suggest a spending category.

    Args:
        merchant_name: Detected merchant (may be None).
        merchant_category_hint: Category from the merchant dictionary, if matched.
        item_names: Names of the extracted items.
        full_text: All OCR text joined with newlines.
        model: Optional trained classifier (see ``CategoryModel``).
    """
    hint = merchant_category_hint or get_merchant_category(merchant_name)
    if hint in CATEGORIES:
        return CategoryField(
            value=hint,
            value_ar=CATEGORIES[hint],
            confidence=0.9,
            matched_keywords=[f"merchant:{merchant_name}"] if merchant_name else [],
            needs_review=False,
        )

    store_type = category_from_store_type(merchant_name)
    if store_type is not None:
        category, word = store_type
        return CategoryField(value=category, value_ar=CATEGORIES[category], confidence=0.75,
                             matched_keywords=[f"merchant_type:{word}"], needs_review=False)

    items_text = normalize_for_matching(" \n ".join(item_names))
    all_text = normalize_for_matching(full_text)
    scores: dict[str, float] = {}
    matched: dict[str, list[str]] = {}
    for category, keywords in CATEGORY_KEYWORDS.items():
        score = 0.0
        for keyword in keywords:
            norm = normalize_for_matching(keyword)
            in_items = _keyword_hits(items_text, norm)
            in_text = _keyword_hits(all_text, norm)
            if in_items or in_text:
                score += 2.0 * in_items + 1.0 * max(0, in_text - in_items)
                matched.setdefault(category, []).append(keyword)
        if score > 0:
            scores[category] = score

    ranked = sorted(scores.items(), key=lambda pair: pair[1], reverse=True)
    rule_result: CategoryField
    if not ranked or (len(ranked) > 1 and ranked[0][1] == ranked[1][1]):
        rule_result = CategoryField(value="Other", value_ar=CATEGORIES["Other"], confidence=0.2,
                                    matched_keywords=[], needs_review=True)
    else:
        best, best_score = ranked[0]
        runner_up = ranked[1][1] if len(ranked) > 1 else 0.0
        # Confidence grows with the number of hits and the lead over the runner-up.
        margin = (best_score - runner_up) / best_score
        confidence = min(0.85, 0.35 + 0.08 * best_score) * (0.6 + 0.4 * margin)
        rule_result = CategoryField(value=best, value_ar=CATEGORIES[best], confidence=round(confidence, 3),
                                    matched_keywords=matched.get(best, [])[:10], needs_review=False)

    if model is not None and (rule_result.value == "Other" or rule_result.confidence < 0.5):
        try:
            predicted, model_confidence = model.predict(full_text, list(item_names))
            if predicted in CATEGORIES and model_confidence > rule_result.confidence:
                return CategoryField(value=predicted, value_ar=CATEGORIES[predicted], confidence=float(model_confidence),
                                     matched_keywords=["model"], needs_review=False)
        except Exception:
            pass  # A broken model must never break scanning; keep the rule result.
    return rule_result
