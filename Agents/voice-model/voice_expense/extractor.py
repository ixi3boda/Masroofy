"""Run the rule-based extractor on one sentence and package the result.

WHY rules only:
    The rules are right on 97-100% of normal sentences, cost nothing, work
    offline and give the same answer every time. When no keyword or merchant
    gives the category, the small trained model (category_model.py) guesses it.
    An optional LLM step was removed (it was never switched on: no API key).
`field_sources` records where each field came from ("rules" or, for the
category, "model"), which is useful when debugging.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional

from .config import Settings, get_settings
from .rule_extractor import extract_rules

FIELDS = ("transaction_type", "amount", "currency", "merchant", "category", "date", "time", "payment_method", "note")


@dataclass
class ExtractionOutcome:
    fields: dict[str, Any]
    confidence: dict[str, float]
    needs_review: list[str]
    method: str
    normalized_text: str
    language: str
    warnings: list[str] = field(default_factory=list)
    field_sources: dict[str, str] = field(default_factory=dict)
    category_candidates: list[dict] = field(default_factory=list)
    debug: dict[str, Any] = field(default_factory=dict)


def extract(text: str, now: datetime, settings: Optional[Settings] = None) -> ExtractionOutcome:
    """Extract the expense fields from one sentence with the rules."""
    settings = settings or get_settings()
    rules = extract_rules(text, now, settings.default_currency, settings.review_confidence_threshold,
                          use_category_model=settings.category_model)
    out = ExtractionOutcome(
        fields=dict(rules.fields),
        confidence=dict(rules.confidence),
        needs_review=list(rules.needs_review),
        method="rules",
        normalized_text=rules.normalized_text,
        language=rules.language,
        warnings=list(rules.warnings),
        field_sources={k: "rules" for k in FIELDS},
        category_candidates=list(rules.category_candidates),
        debug=dict(rules.debug),
    )
    if rules.debug.get("category_source") == "model":
        out.field_sources["category"] = "model"
    return out
