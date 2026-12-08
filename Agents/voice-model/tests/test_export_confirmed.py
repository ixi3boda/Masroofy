"""Confirmed expenses -> training sentences for the category model (training/category_classifier/export_confirmed.py)."""
from __future__ import annotations

import sys
from pathlib import Path

from voice_expense.pipeline import process_text
from voice_expense.schemas import ConfirmRequest
from voice_expense.storage import save_confirmed

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "training" / "category_classifier"))
from export_confirmed import is_test, load_examples  # noqa: E402


def _confirm(db: str, text: str, now, **corrections) -> None:
    save_confirmed(ConfirmRequest(draft=process_text(text, now=now, extractor="rules"), corrections=corrections), db)


def test_only_single_expenses_with_a_learnable_category_become_examples(tmp_path, now) -> None:
    db = str(tmp_path / "expenses.db")
    _confirm(db, "جبت كنبة للصالون ب٨٠٠٠", now, category="housing")   # fixed by the user: the label
    _confirm(db, "ركبت تاكسي ب ٥٠", now)                                 # left as proposed
    _confirm(db, "قبضت المرتب ١٢٠٠٠", now)                               # income: decided by the transaction type
    _confirm(db, "دفعت ١٠٠ جنيه", now, category="other")                 # other: never predicted
    _confirm(db, "دفعت ٢٠٠ في كارفور و ٥٠ في اوبر", now)                 # two expenses in one sentence
    assert sorted(load_examples(db)) == [("housing", "جبت كنبة للصالون ب٨٠٠٠"), ("transport", "ركبت تاكسي ب ٥٠")]


def test_a_sentence_confirmed_twice_keeps_its_most_frequent_category_and_drops_a_tie(tmp_path, now) -> None:
    db = str(tmp_path / "expenses.db")
    for category in ("housing", "housing", "personal_care"):
        _confirm(db, "جبت كنبة للصالون ب٨٠٠٠", now, category=category)
    for category in ("groceries", "food_dining"):
        _confirm(db, "اشتريت عدس وفول ب٩٠", now, category=category)
    assert load_examples(db) == [("housing", "جبت كنبة للصالون ب٨٠٠٠")]


def test_the_test_split_is_stable_and_about_one_in_five() -> None:
    # Different words, not only different numbers: numbers are all the same to the model (and to the split).
    words = ["قهوة", "تاكسي", "عيش", "دوا", "كتاب", "شاحن", "بنزين", "هدوم", "سينما", "رصيد"]
    sentences = [f"دفعت على {a} و {b} و {c}" for a in words for b in words for c in words[:5]]
    assert [is_test(s) for s in sentences] == [is_test(s) for s in sentences]
    assert 70 <= sum(map(is_test, sentences)) <= 130  # 500 sentences
