"""Result objects returned by the pipeline.

Every class has a ``to_dict()`` method that produces exactly the JSON contract
agreed with the mobile team (see README, "Output JSON contract"). Some classes
carry extra *internal* attributes (for example which OCR line a field came
from); those are used by the visualizer and duplicate store and are deliberately
left out of ``to_dict()`` so the contract never changes by accident.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Optional

import numpy as np

PIPELINE_VERSION = "1.1.0"

STATUS_OK = "ok"
STATUS_PARTIAL = "partial"
STATUS_FAILED = "failed"

TIMING_STAGES = ["load", "preprocess", "ocr", "parse", "categorize", "consistency", "duplicates", "total"]


def _round(value: Optional[float], digits: int) -> Optional[float]:
    """Round a float for JSON output, keeping ``None`` as ``None``."""
    if value is None:
        return None
    return round(float(value), digits)


@dataclass
class MerchantField:
    """Detected merchant (shop) name."""

    value: Optional[str] = None
    confidence: float = 0.0
    source: str = "none"  # dictionary | header_line | none
    needs_review: bool = True
    # Internal helpers (not part of the JSON contract):
    line_index: Optional[int] = None
    category_hint: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "value": self.value,
            "confidence": _round(self.confidence, 3),
            "source": self.source,
            "needs_review": bool(self.needs_review),
        }


@dataclass
class DateField:
    """Detected purchase date (ISO ``YYYY-MM-DD``) and optional time (``HH:MM``)."""

    value: Optional[str] = None
    time: Optional[str] = None
    confidence: float = 0.0
    source: str = "none"
    needs_review: bool = True
    ambiguous: bool = False
    is_future: bool = False
    line_index: Optional[int] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "value": self.value,
            "time": self.time,
            "confidence": _round(self.confidence, 3),
            "source": self.source,
            "needs_review": bool(self.needs_review),
        }


@dataclass
class TotalField:
    """The amount the customer paid (the most important field)."""

    value: Optional[float] = None
    confidence: float = 0.0
    source: str = "none"
    needs_review: bool = True
    line_index: Optional[int] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "value": _round(self.value, 2),
            "confidence": _round(self.confidence, 3),
            "source": self.source,
            "needs_review": bool(self.needs_review),
        }


@dataclass
class CurrencyField:
    """Currency code such as ``EGP``."""

    value: str = "EGP"
    confidence: float = 0.0
    source: str = "default"  # detected | default
    needs_review: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "value": self.value,
            "confidence": _round(self.confidence, 3),
            "source": self.source,
            "needs_review": bool(self.needs_review),
        }


@dataclass
class CategoryField:
    """Suggested spending category, in English (key) and Arabic (UI label)."""

    value: str = "Other"
    value_ar: str = "أخرى"
    confidence: float = 0.0
    matched_keywords: list[str] = field(default_factory=list)
    needs_review: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "value": self.value,
            "value_ar": self.value_ar,
            "confidence": _round(self.confidence, 3),
            "matched_keywords": list(self.matched_keywords),
            "needs_review": bool(self.needs_review),
        }


@dataclass
class AmountField:
    """A secondary amount: subtotal, tax, service or discount."""

    value: Optional[float] = None
    confidence: float = 0.0
    line_index: Optional[int] = None

    def to_dict(self) -> dict[str, Any]:
        return {"value": _round(self.value, 2), "confidence": _round(self.confidence, 3)}


@dataclass
class Fields:
    """All header-level fields of a receipt."""

    merchant: MerchantField = field(default_factory=MerchantField)
    date: DateField = field(default_factory=DateField)
    total: TotalField = field(default_factory=TotalField)
    currency: CurrencyField = field(default_factory=CurrencyField)
    category: CategoryField = field(default_factory=CategoryField)
    subtotal: AmountField = field(default_factory=AmountField)
    tax: AmountField = field(default_factory=AmountField)
    service: AmountField = field(default_factory=AmountField)
    discount: AmountField = field(default_factory=AmountField)
    # Delivery/small-order/packaging fees (sum). Internal: used by the
    # consistency check, not serialized, so the JSON contract stays exact.
    fees: AmountField = field(default_factory=AmountField)

    def to_dict(self) -> dict[str, Any]:
        return {
            "merchant": self.merchant.to_dict(),
            "date": self.date.to_dict(),
            "total": self.total.to_dict(),
            "currency": self.currency.to_dict(),
            "category": self.category.to_dict(),
            "subtotal": self.subtotal.to_dict(),
            "tax": self.tax.to_dict(),
            "service": self.service.to_dict(),
            "discount": self.discount.to_dict(),
        }


@dataclass
class Item:
    """One purchased line item."""

    name: str
    quantity: float = 1.0
    unit_price: Optional[float] = None
    line_total: Optional[float] = None
    confidence: float = 0.0
    raw_line: str = ""
    line_index: Optional[int] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "quantity": _round(self.quantity, 3),
            "unit_price": _round(self.unit_price, 2),
            "line_total": _round(self.line_total, 2),
            "confidence": _round(self.confidence, 3),
            "raw_line": self.raw_line,
        }


@dataclass
class Consistency:
    """Result of checking items vs subtotal vs tax/service vs total."""

    status: str = "insufficient_data"  # match | mismatch | no_items | insufficient_data
    items_sum: Optional[float] = None
    expected_total: Optional[float] = None
    difference: Optional[float] = None
    explanation: str = ""
    # Internal: which level failed, so review flags can be precise.
    total_consistent: Optional[bool] = None
    items_consistent: Optional[bool] = None
    item_issues: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "items_sum": _round(self.items_sum, 2),
            "expected_total": _round(self.expected_total, 2),
            "difference": _round(self.difference, 2),
            "explanation": self.explanation,
        }


@dataclass
class DuplicateMatch:
    """One earlier transaction that looks like the receipt being scanned."""

    transaction_id: int
    score: float
    strength: str  # strong | weak
    reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "transaction_id": int(self.transaction_id),
            "score": _round(self.score, 3),
            "strength": self.strength,
            "reasons": list(self.reasons),
        }


@dataclass
class DuplicateCheck:
    """Outcome of duplicate detection."""

    is_possible_duplicate: bool = False
    matches: list[DuplicateMatch] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "is_possible_duplicate": bool(self.is_possible_duplicate),
            "matches": [match.to_dict() for match in self.matches],
        }


@dataclass
class ReviewReason:
    """A short bilingual message telling the user what to double-check."""

    field: str
    en: str
    ar: str

    def to_dict(self) -> dict[str, Any]:
        return {"field": self.field, "en": self.en, "ar": self.ar}


@dataclass
class EngineAttempt:
    """Record of one OCR engine the registry considered."""

    name: str
    available: bool
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "available": bool(self.available), "reason": self.reason}


@dataclass
class OCRInfo:
    """OCR details included in the result for debugging and the UI."""

    engine: str = "none"
    engines_tried: list[EngineAttempt] = field(default_factory=list)
    variant: str = "none"
    mean_confidence: float = 0.0
    lines: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "engine": self.engine,
            "engines_tried": [attempt.to_dict() for attempt in self.engines_tried],
            "variant": self.variant,
            "mean_confidence": _round(self.mean_confidence, 3),
            "lines": [
                {
                    "text": line["text"],
                    "confidence": _round(line["confidence"], 3),
                    "bbox": [int(v) for v in line["bbox"]],
                }
                for line in self.lines
            ],
        }


@dataclass
class ScanResult:
    """Everything the pipeline knows about one scanned receipt."""

    receipt_id: str
    status: str = STATUS_FAILED
    language: str = "unknown"
    fields: Fields = field(default_factory=Fields)
    items: list[Item] = field(default_factory=list)
    consistency: Consistency = field(default_factory=Consistency)
    duplicate_check: DuplicateCheck = field(default_factory=DuplicateCheck)
    review_required: bool = True
    review_reasons: list[ReviewReason] = field(default_factory=list)
    ocr: OCRInfo = field(default_factory=OCRInfo)
    timings_ms: dict[str, int] = field(default_factory=lambda: {stage: 0 for stage in TIMING_STAGES})
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    pipeline_version: str = PIPELINE_VERSION
    # Internal (not serialized): used by duplicates.py and visualize.py.
    image_hash: Optional[str] = None
    source_path: Optional[str] = None
    debug_image: Optional[np.ndarray] = field(default=None, repr=False)

    def to_dict(self) -> dict[str, Any]:
        """Return the exact JSON contract as a Python dict."""
        return {
            "receipt_id": self.receipt_id,
            "status": self.status,
            "language": self.language,
            "fields": self.fields.to_dict(),
            "items": [item.to_dict() for item in self.items],
            "consistency": self.consistency.to_dict(),
            "duplicate_check": self.duplicate_check.to_dict(),
            "review_required": bool(self.review_required),
            "review_reasons": [reason.to_dict() for reason in self.review_reasons],
            "ocr": self.ocr.to_dict(),
            "timings_ms": {stage: int(self.timings_ms.get(stage, 0)) for stage in TIMING_STAGES},
            "warnings": list(self.warnings),
            "errors": list(self.errors),
            "pipeline_version": self.pipeline_version,
        }

    def to_json(self, indent: int = 2) -> str:
        """Serialize to JSON, keeping Arabic readable (``ensure_ascii=False``)."""
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)


# The exact top-level and nested keys of the contract. Tests compare against these.
CONTRACT_TOP_KEYS = [
    "receipt_id", "status", "language", "fields", "items", "consistency", "duplicate_check",
    "review_required", "review_reasons", "ocr", "timings_ms", "warnings", "errors", "pipeline_version",
]
CONTRACT_FIELD_KEYS = {
    "merchant": ["value", "confidence", "source", "needs_review"],
    "date": ["value", "time", "confidence", "source", "needs_review"],
    "total": ["value", "confidence", "source", "needs_review"],
    "currency": ["value", "confidence", "source", "needs_review"],
    "category": ["value", "value_ar", "confidence", "matched_keywords", "needs_review"],
    "subtotal": ["value", "confidence"],
    "tax": ["value", "confidence"],
    "service": ["value", "confidence"],
    "discount": ["value", "confidence"],
}
CONTRACT_ITEM_KEYS = ["name", "quantity", "unit_price", "line_total", "confidence", "raw_line"]
CONTRACT_CONSISTENCY_KEYS = ["status", "items_sum", "expected_total", "difference", "explanation"]
CONTRACT_OCR_KEYS = ["engine", "engines_tried", "variant", "mean_confidence", "lines"]
