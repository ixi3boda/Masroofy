"""Decide which fields the user must double-check, with bilingual reasons.

The proposal says the user corrects unclear fields before saving. This module
turns confidences and checks into simple ``needs_review`` flags plus short
English/Arabic sentences the mobile app can show next to each field.
"""

from __future__ import annotations

import datetime as dt
from typing import Optional

from .config import PipelineConfig
from .schemas import ReviewReason, ScanResult

MESSAGES: dict[str, tuple[str, str]] = {
    "merchant_missing": ("The store name could not be read; please enter it.",
                         "لم نتمكن من قراءة اسم المتجر، برجاء إدخاله."),
    "merchant_low": ("The store name may be wrong; please check it.",
                     "قد يكون اسم المتجر غير صحيح، برجاء التأكد منه."),
    "date_missing": ("The date could not be read; please enter it.",
                     "لم نتمكن من قراءة التاريخ، برجاء إدخاله."),
    "date_low": ("The date is unclear; please check it.",
                 "التاريخ غير واضح، برجاء التأكد منه."),
    "date_ambiguous": ("The date could be read as day/month or month/day; please confirm it.",
                       "التاريخ يحتمل أكثر من قراءة (يوم/شهر أو شهر/يوم)، برجاء التأكيد."),
    "date_future": ("The date is in the future; please check it.",
                    "التاريخ في المستقبل، برجاء التأكد منه."),
    "total_missing": ("The total amount could not be read; please enter it.",
                      "لم نتمكن من قراءة المبلغ الإجمالي، برجاء إدخاله."),
    "total_fallback": ("Total could not be matched to a 'Total' line; please confirm.",
                       "لم يتم العثور على سطر الإجمالي بوضوح، برجاء التأكد من المبلغ."),
    "total_low": ("The total amount is unclear; please check it.",
                  "المبلغ الإجمالي غير واضح، برجاء التأكد منه."),
    "total_mismatch": ("The total does not add up with the subtotal and tax; please check it.",
                       "الإجمالي لا يتطابق مع المجموع والضريبة، برجاء مراجعة المبلغ."),
    "items_mismatch": ("Some item lines may be missing or misread; the items do not add up.",
                       "قد تكون بعض الأصناف ناقصة أو غير مقروءة بشكل صحيح، مجموع الأصناف غير مطابق."),
    "currency_default": ("No currency was printed; assuming Egyptian pounds (EGP).",
                         "لم تظهر العملة على الفاتورة، تم افتراض الجنيه المصري."),
    "currency_low": ("The currency is unclear; please check it.",
                     "العملة غير واضحة، برجاء التأكد منها."),
    "category_low": ("Please choose the right category.",
                     "برجاء اختيار التصنيف المناسب."),
    "duplicate": ("This receipt looks like one you already saved. Save it again only if it is a new purchase.",
                  "هذه الفاتورة تشبه فاتورة محفوظة من قبل. احفظها فقط إذا كانت عملية شراء جديدة."),
    "ocr_low": ("The photo is hard to read; please check every field or retake the photo.",
                "الصورة غير واضحة، برجاء مراجعة جميع البيانات أو إعادة التصوير."),
    "failed": ("The receipt could not be read. Please retake the photo in good light, or enter the details by hand.",
               "تعذرت قراءة الفاتورة. برجاء إعادة التصوير في إضاءة جيدة أو إدخال البيانات يدوي\u064bا."),
}


def _reason(field: str, key: str) -> ReviewReason:
    en, ar = MESSAGES[key]
    return ReviewReason(field=field, en=en, ar=ar)


def apply_review(result: ScanResult, config: PipelineConfig, today: Optional[dt.date] = None) -> ScanResult:
    """Set ``needs_review`` on each field and fill ``review_reasons``.

    Rules (from the project spec):
      * confidence below the field threshold, or value missing -> review
      * date in the future or ambiguous -> review
      * total from the fallback, or a total-level consistency mismatch -> review
      * currency taken from the default -> review
    """
    fields = result.fields
    reasons: list[ReviewReason] = []

    if result.status == "failed":
        for flagged in (fields.merchant, fields.date, fields.total):
            flagged.needs_review = True
        fields.currency.needs_review = True
        fields.category.needs_review = True
        result.review_reasons = [_reason("receipt", "failed")]
        result.review_required = True
        return result

    # Merchant
    merchant = fields.merchant
    if not merchant.value:
        merchant.needs_review = True
        reasons.append(_reason("merchant", "merchant_missing"))
    elif merchant.confidence < config.merchant_review_threshold:
        merchant.needs_review = True
        reasons.append(_reason("merchant", "merchant_low"))
    else:
        merchant.needs_review = False

    # Date
    date = fields.date
    date.needs_review = False
    if not date.value:
        date.needs_review = True
        reasons.append(_reason("date", "date_missing"))
    else:
        today = today or dt.date.today()
        if date.is_future or dt.date.fromisoformat(date.value) > today:
            date.needs_review = True
            reasons.append(_reason("date", "date_future"))
        elif date.ambiguous:
            date.needs_review = True
            reasons.append(_reason("date", "date_ambiguous"))
        elif date.confidence < config.date_review_threshold:
            date.needs_review = True
            reasons.append(_reason("date", "date_low"))

    # Total
    total = fields.total
    total.needs_review = False
    if total.value is None:
        total.needs_review = True
        reasons.append(_reason("total", "total_missing"))
    elif total.source.startswith("fallback") or total.source.startswith("computed"):
        total.needs_review = True
        reasons.append(_reason("total", "total_fallback"))
    elif result.consistency.total_consistent is False:
        total.needs_review = True
        reasons.append(_reason("total", "total_mismatch"))
    elif total.confidence < config.total_review_threshold:
        total.needs_review = True
        reasons.append(_reason("total", "total_low"))

    # Items (not a header field, but useful for the user to know)
    if result.consistency.items_consistent is False or result.consistency.item_issues:
        reasons.append(_reason("items", "items_mismatch"))

    # Currency
    currency = fields.currency
    if currency.source == "default":
        currency.needs_review = True
        reasons.append(_reason("currency", "currency_default"))
    elif currency.confidence < config.currency_review_threshold:
        currency.needs_review = True
        reasons.append(_reason("currency", "currency_low"))
    else:
        currency.needs_review = False

    # Category
    category = fields.category
    if category.value == "Other" or category.confidence < config.category_review_threshold:
        category.needs_review = True
        reasons.append(_reason("category", "category_low"))
    else:
        category.needs_review = False

    # Duplicates and image quality
    if result.duplicate_check.is_possible_duplicate:
        reasons.append(_reason("duplicate", "duplicate"))
    if result.ocr.lines and result.ocr.mean_confidence < config.ocr_low_confidence_threshold:
        reasons.append(_reason("image", "ocr_low"))

    result.review_reasons = reasons
    # Currency/category defaults alone do not force a review screen: they are
    # pre-filled and easy to change. Everything else does.
    blocking = {"merchant", "date", "total", "items", "duplicate", "image"}
    result.review_required = any(reason.field in blocking for reason in reasons) or bool(result.errors)
    return result
