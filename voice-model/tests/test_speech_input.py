"""Text written by the phone's speech recognizer (Android SpeechRecognizer, source="speech")."""
from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pytest

from eval.metrics import score_record
from eval.recognizer_style import latin_to_arabic_aliases, rewrite
from voice_expense import process_text

NOW = "2026-11-20T14:00"


@pytest.mark.parametrize(
    ("text", "amount", "merchant", "category"),
    [
        # Arabic-Indic digits and brand names in Arabic letters, as the recognizer writes them.
        ("دفعت ١٥٠ جنيه في اوبر امبارح", "150", "Uber", "transport"),
        ("دفعت مية وخمسين جنيه في اوبر امبارح", "150", "Uber", "transport"),
        ("اشتريت من كارفور بتلتمية وعشرين جنيه", "320", "Carrefour", "groceries"),
        ("اتغديت في ماكدونالدز ب ٢٣٠ جنيه", "230", "McDonald's", "food_dining"),
        ("Spent 120 pounds on Uber yesterday", "120", "Uber", "transport"),
    ],
)
def test_recognizer_style_text(text: str, amount: str, merchant: str, category: str) -> None:
    d = process_text(text, now=NOW, extractor="rules", source="speech")
    assert d.amount == Decimal(amount) and d.merchant == merchant and d.category == category
    assert d.input_source == "speech" and d.needs_review == []


def test_typed_is_the_default_source() -> None:
    assert process_text("دفعت 50 جنيه", now=NOW, extractor="rules").input_source == "typed"


def test_better_alternative_is_used() -> None:
    d = process_text("دفعت جنيه في اوبر امبارح", now=NOW, extractor="rules", source="speech",
                     alternatives=["دفعت ١٥٠ جنيه في اوبر امبارح"])
    assert d.amount == Decimal("150") and d.transcript == "دفعت ١٥٠ جنيه في اوبر امبارح"
    assert any("guess #2" in w for w in d.warnings)


def test_first_guess_kept_on_a_tie() -> None:
    d = process_text("دفعت ١٥٠ جنيه في اوبر", now=NOW, extractor="rules", source="speech",
                     alternatives=["دفعت ١٥ جنيه في اوبر"])
    assert d.amount == Decimal("150") and not any("guess" in w for w in d.warnings)


def test_blank_and_duplicate_alternatives_are_ignored() -> None:
    d = process_text("دفعت ١٥٠ جنيه", now=NOW, extractor="rules", source="speech",
                     alternatives=["  ", "دفعت ١٥٠ جنيه"])
    assert d.amount == Decimal("150") and not any("guess" in w for w in d.warnings)


def test_low_speech_confidence_flags_the_amount() -> None:
    d = process_text("دفعت ١٥٠ جنيه في اوبر", now=NOW, extractor="rules", source="speech", speech_confidence=0.3)
    assert "amount" in d.needs_review and any("0.30" in w for w in d.warnings)


def test_high_speech_confidence_flags_nothing() -> None:
    d = process_text("دفعت ١٥٠ جنيه في اوبر", now=NOW, extractor="rules", source="speech", speech_confidence=0.9)
    assert d.needs_review == []


def test_confidence_is_dropped_when_another_guess_is_used() -> None:
    d = process_text("دفعت جنيه في اوبر", now=NOW, extractor="rules", source="speech",
                     alternatives=["دفعت ١٥٠ جنيه في اوبر"], speech_confidence=0.2)
    assert d.amount == Decimal("150") and "amount" not in d.needs_review


def test_several_expenses_keep_the_source_and_flag() -> None:
    d = process_text("دفعت ٢٠٠ في كارفور و ٥٠ في اوبر", now=NOW, extractor="rules", source="speech",
                     speech_confidence=0.2)
    assert d.expense_count == 2
    assert all(i.input_source == "speech" and "amount" in i.needs_review for i in d.items)


@pytest.mark.parametrize(
    ("text", "merchant"),
    [
        # The recognizer writes the English word "booking" as بوكينج; alone it is a booking, not the site.
        ("دفعت ٥٠ يورو على hotel بوكينج", None),
        ("حجزت الفندق من بوكينج ب ٣٠٠٠ جنيه", "Booking.com"),
        ("دفعت ٢٠٠ دولار على ابلكيشن بوكينج", "Booking.com"),
        ("حجزت فندق على بوكينج دوت كوم ب ٢٠٠ دولار", "Booking.com"),
    ],
)
def test_booking_in_arabic_letters_needs_a_cue(text: str, merchant: str | None) -> None:
    assert process_text(text, now=NOW, extractor="rules", source="speech").merchant == merchant


def _dataset_rows(name: str) -> list[dict]:
    path = Path(__file__).resolve().parent.parent / "eval" / "dataset" / f"{name}.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


_ALIASES = latin_to_arabic_aliases()
_RECOGNIZER_ROWS = [
    pytest.param(row, id=row["id"])
    for name in ("phrases", "challenge_unseen")
    for row in _dataset_rows(name)
    if row.get("lang_group") != "franco"
]


@pytest.mark.parametrize("row", _RECOGNIZER_ROWS)
def test_dataset_in_recognizer_style(row: dict) -> None:
    """Every dataset sentence, rewritten as an ar-EG recognizer writes it, still gives the expected fields."""
    text = rewrite(row["text"], row["lang_group"], _ALIASES)
    d = process_text(text, now=row["reference_time"], extractor="rules", source="speech")
    predicted = d.model_dump(mode="json")
    wrong = {f: (row["expected"].get(f), predicted.get(f))
             for f, ok in score_record(row["expected"], predicted, row.get("tags", [])).items() if not ok}
    assert not wrong, f"{text!r}: {wrong}"
