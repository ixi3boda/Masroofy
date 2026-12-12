"""Evaluation metrics (used by ``evaluate.py``; kept here so they can be tested).

A *record* is one scanned receipt compared with its ground truth. It is a
plain dict built by ``make_record``; ``summarize`` turns a list of records
into accuracy, correction-rate, review-flag, item and timing statistics.
"""

from __future__ import annotations

import re

import statistics
from collections import Counter
from difflib import SequenceMatcher
from typing import Any, Iterable, Optional, Sequence

from .schemas import TIMING_STAGES, ScanResult
from .text_normalize import normalize_for_matching

MERCHANT_SIMILARITY = 0.80
ITEM_NAME_SIMILARITY = 0.75
AMOUNT_TOLERANCE = 0.01
REVIEW_FIELDS = ("merchant", "date", "total", "currency", "category")


def text_similarity(a: Optional[str], b: Optional[str]) -> float:
    """Normalized similarity in [0, 1] (0 if either is empty)."""
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, normalize_for_matching(a), normalize_for_matching(b)).ratio()


# Legal forms and registration numbers are not part of the name a user sees:
# "POPULAR BOOK" is the right answer for "POPULAR BOOK CO. (M) SDN BHD".
_LEGAL_SUFFIX_RE = re.compile(
    r"\b(?:sdn\.?\s*bhd|s/b|bhd|co\.?|company|corporation|corp|ltd|llc|inc|plc|gmbh|\(m\)|"
    r"ش\.?\s*م\.?\s*م|شركة)\.?|\(?\b\d{3,}[- ]?[a-z]\b\)?",
    re.IGNORECASE,
)


def _without_legal_suffix(name: str) -> str:
    stripped = _LEGAL_SUFFIX_RE.sub(" ", name or "")
    stripped = re.sub(r"[^\w&']+", " ", stripped).strip()
    return stripped or (name or "")


def merchant_correct(predicted: Optional[str], truth_names: Sequence[str]) -> bool:
    """Correct if similar (>= 0.80) to the true merchant or any of its printed names.

    Both are compared with and without legal forms ("SDN BHD", "Co.", "ش.م.م").
    """
    if not predicted:
        return False
    for name in truth_names:
        if not name:
            continue
        if text_similarity(predicted, name) >= MERCHANT_SIMILARITY:
            return True
        if text_similarity(_without_legal_suffix(predicted), _without_legal_suffix(name)) >= MERCHANT_SIMILARITY:
            return True
    return False


def amount_correct(predicted: Optional[float], truth: Optional[float]) -> bool:
    if predicted is None or truth is None:
        return False
    return abs(float(predicted) - float(truth)) <= AMOUNT_TOLERANCE + 1e-9


def match_items(predicted: Sequence[dict[str, Any]], truth: Sequence[dict[str, Any]], check_names: bool = True) -> int:
    """Count predicted items that match a true item (name similarity >= 0.75 AND line total ±0.01).

    With ``check_names=False`` only the line totals must match: this shows
    whether the prices were read right even when OCR garbled the names.
    Each true item can be matched once (greedy, best similarity first).
    """
    pairs = []
    for i, pred in enumerate(predicted):
        for j, true in enumerate(truth):
            if not amount_correct(pred.get("line_total"), true.get("line_total")):
                continue
            score = text_similarity(pred.get("name"), true.get("name"))
            if score >= ITEM_NAME_SIMILARITY or not check_names:
                pairs.append((score, i, j))
    used_pred, used_true, matches = set(), set(), 0
    for score, i, j in sorted(pairs, reverse=True):
        if i in used_pred or j in used_true:
            continue
        used_pred.add(i)
        used_true.add(j)
        matches += 1
    return matches


def make_record(result: ScanResult, truth: dict[str, Any], source: str = "synthetic") -> dict[str, Any]:
    """Compare one result with its ground truth and return a flat record."""
    fields = result.fields
    truth_names = list(truth.get("merchant_aliases") or []) + [truth.get("merchant") or ""]
    predicted_items = [item.to_dict() for item in result.items]
    truth_items = truth.get("items")
    record: dict[str, Any] = {
        "id": truth.get("id") or result.receipt_id,
        "source": source,
        "language": truth.get("language") or "unknown",
        "noise": truth.get("noise") or "real",
        "engine": result.ocr.engine,
        "variant": result.ocr.variant,
        "status": result.status,
        "detected_language": result.language,
        "pred_merchant": fields.merchant.value, "true_merchant": truth.get("merchant"),
        "pred_date": fields.date.value, "true_date": truth.get("date"),
        "pred_total": fields.total.value, "true_total": truth.get("total"),
        "pred_currency": fields.currency.value, "true_currency": truth.get("currency") or "EGP",
        "pred_category": fields.category.value, "true_category": truth.get("category"),
        "merchant_ok": merchant_correct(fields.merchant.value, truth_names),
        "date_ok": fields.date.value is not None and fields.date.value == truth.get("date"),
        "total_ok": amount_correct(fields.total.value, truth.get("total")),
        "currency_ok": fields.currency.value == (truth.get("currency") or "EGP"),
        "category_ok": bool(truth.get("category")) and fields.category.value == truth.get("category"),
        "merchant_review": fields.merchant.needs_review,
        "date_review": fields.date.needs_review,
        "total_review": fields.total.needs_review,
        "currency_review": fields.currency.needs_review,
        "category_review": fields.category.needs_review,
        "review_required": result.review_required,
        "consistency": result.consistency.status,
        "items_predicted": len(predicted_items),
        "items_true": len(truth_items) if truth_items is not None else None,
        "items_matched": match_items(predicted_items, truth_items) if truth_items is not None else None,
        "items_amount_matched": match_items(predicted_items, truth_items, check_names=False) if truth_items is not None else None,
        "ocr_mean_confidence": round(result.ocr.mean_confidence, 3),
        "errors": " | ".join(result.errors),
    }
    # Fields the dataset does not label (e.g. CORD has no merchant or date)
    # are excluded from accuracy instead of counting as wrong.
    if not truth.get("category"):
        record["category_ok"] = None
    if not truth.get("merchant"):
        record["merchant_ok"] = None
    if not truth.get("date"):
        record["date_ok"] = None
    if truth.get("total") is None:
        record["total_ok"] = None
    if truth.get("currency_unlabeled"):
        record["currency_ok"] = None
    for stage in TIMING_STAGES:
        record[f"ms_{stage}"] = result.timings_ms.get(stage, 0)
    return record


def _rate(values: Iterable[Optional[bool]]) -> Optional[float]:
    values = [v for v in values if v is not None]
    return round(sum(bool(v) for v in values) / len(values), 4) if values else None


def _timing_stats(values: list[float]) -> dict[str, float]:
    if not values:
        return {"mean": 0.0, "median": 0.0, "p90": 0.0, "max": 0.0}
    ordered = sorted(values)
    p90_index = min(len(ordered) - 1, int(round(0.9 * (len(ordered) - 1))))
    return {
        "mean": round(statistics.fmean(ordered), 1),
        "median": round(statistics.median(ordered), 1),
        "p90": round(ordered[p90_index], 1),
        "max": round(ordered[-1], 1),
    }


def summarize(records: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Accuracy, correction rate, review-flag quality, items and timing for a group of records."""
    n = len(records)
    if n == 0:
        return {"n": 0}
    summary: dict[str, Any] = {"n": n}
    for name in ("merchant", "date", "total", "currency", "category"):
        summary[f"{name}_accuracy"] = _rate(r[f"{name}_ok"] for r in records)

    # Field-correction rate: share of the 5 header fields the user would have to fix.
    wrong = checked = 0
    for record in records:
        for name in REVIEW_FIELDS:
            if record[f"{name}_ok"] is None:
                continue
            checked += 1
            wrong += 0 if record[f"{name}_ok"] else 1
    summary["field_correction_rate"] = round(wrong / checked, 4) if checked else None

    # Review flags: does needs_review fire when the field is actually wrong?
    tp = fp = fn = 0
    for record in records:
        for name in REVIEW_FIELDS:
            if record[f"{name}_ok"] is None:
                continue
            flagged, is_wrong = bool(record[f"{name}_review"]), not record[f"{name}_ok"]
            tp += flagged and is_wrong
            fp += flagged and not is_wrong
            fn += (not flagged) and is_wrong
    summary["review_precision"] = round(tp / (tp + fp), 4) if tp + fp else None
    summary["review_recall"] = round(tp / (tp + fn), 4) if tp + fn else None
    summary["review_required_rate"] = _rate(r["review_required"] for r in records)

    labeled = [r for r in records if r["items_true"] is not None]
    matched = sum(r["items_matched"] for r in labeled)
    predicted = sum(r["items_predicted"] for r in labeled)
    true_total = sum(r["items_true"] for r in labeled)
    precision = matched / predicted if predicted else 0.0
    recall = matched / true_total if true_total else 0.0
    summary["items_precision"] = round(precision, 4) if labeled else None
    summary["items_recall"] = round(recall, 4) if labeled else None
    summary["items_f1"] = round(2 * precision * recall / (precision + recall), 4) if labeled and precision + recall else (0.0 if labeled else None)
    # Same, but only prices must match (names ignored).
    amount_matched = sum(r["items_amount_matched"] for r in labeled)
    amount_p = amount_matched / predicted if predicted else 0.0
    amount_r = amount_matched / true_total if true_total else 0.0
    summary["items_amount_f1"] = round(2 * amount_p * amount_r / (amount_p + amount_r), 4) if labeled and amount_p + amount_r else (0.0 if labeled else None)

    summary["consistency"] = dict(Counter(r["consistency"] for r in records))
    summary["status"] = dict(Counter(r["status"] for r in records))
    summary["language_detection_accuracy"] = _rate(
        r["detected_language"] == r["language"] for r in records if r["language"] in ("ar", "en", "mixed")
    )
    summary["timing_ms"] = {stage: _timing_stats([float(r[f"ms_{stage}"]) for r in records]) for stage in TIMING_STAGES}
    return summary


def summarize_groups(records: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Overall, per-language and per-noise-level summaries."""
    by_language: dict[str, list] = {}
    by_noise: dict[str, list] = {}
    for record in records:
        by_language.setdefault(record["language"], []).append(record)
        by_noise.setdefault(record["noise"], []).append(record)
    return {
        "overall": summarize(records),
        "by_language": {key: summarize(group) for key, group in sorted(by_language.items())},
        "by_noise": {key: summarize(group) for key, group in sorted(by_noise.items(), key=lambda kv: ["clean", "medium", "heavy", "real"].index(kv[0]) if kv[0] in ("clean", "medium", "heavy", "real") else 9)},
    }
