"""Income / expense words (type_words.py) and splitting a recording into phrases of different types."""
import json
from pathlib import Path

import pytest

from voice_expense.pipeline import process_text

NOW = "2026-12-12T14:00:00+02:00"
DATASET = Path(__file__).resolve().parents[1] / "eval" / "dataset" / "transaction_types.jsonl"


def _items(text):
    d = process_text(text, now=NOW)
    return d.items or [d]


@pytest.mark.parametrize("text,tx_type,kind", [
    ("ابويا اداني 500 جنيه", "income", "gift_in"),
    ("إداني ابويا ٥٠٠ جنيه", "income", "gift_in"),          # hamza and Arabic-Indic digits
    ("اخويا حولي 2000 على انستا باي", "income", "transfer_in"),
    ("قبضت المرتب 12000 جنيه", "income", "salary"),
    ("وصلني تحويل 800 جنيه", "income", "transfer_in"),
    ("اتسلفت 500 من احمد", "income", "loan_in"),
    ("رجعولي 350 جنيه من امازون", "income", "refund"),     # a shop gives money back
    ("محمد رجعلي 200", "income", "debt_back"),              # a person gives money back
    ("بعت الموبايل القديم ب 4000", "income", "sale"),
    ("I got 3000 pounds from freelancing", "income", "other_income"),
    ("the client paid me 6000", "income", "other_income"),
    ("المرتب 15000", "income", "salary"),                   # no verb: the noun decides
    ("اديت البواب 50 جنيه", "expense", "gift_out"),
    ("بعتله 500 جنيه على فودافون كاش", "expense", "transfer_out"),
    ("بعت فلوس لاخويا 300", "expense", "transfer_out"),      # "بعت" + money = sent, not sold
    ("سلفت صاحبي 400 جنيه", "expense", "loan_out"),
    ("I paid back Sara 150", "expense", "debt_repay"),
    ("حطيت 1000 جنيه في الحصالة", "expense", "saving"),
    ("got a coffee from starbucks for 90", "expense", "purchase"),  # "got" + a shop = buying
    ("خدت تاكسي من التحرير ب 50", "expense", "purchase"),    # "خدت" + no money right after = not income
    ("جالي فاتورة الكهربا 500", "expense", "purchase"),       # a bill that arrived
    ("150 جنيه اوبر", "expense", "purchase"),                 # nothing said: expense
])
def test_type_and_kind(text, tx_type, kind):
    d = _items(text)[0]
    assert (d.transaction_type, d.transaction_kind) == (tx_type, kind)


def test_type_words_are_reported():
    d = _items("My dad gave me 500 pounds")[0]
    assert d.type_words == ["gave", "me"]
    assert d.category == "income"


def test_first_verb_decides_and_relative_clause_is_ignored():
    d = _items("اشتريت جزمة بالفلوس اللي ابويا اداني 700")
    assert len(d) == 1
    assert d[0].transaction_type == "expense"
    assert "transaction_type" not in d[0].needs_review


def test_both_directions_in_one_phrase_are_flagged():
    d = _items("اداني اديته 500")[0]
    assert "transaction_type" in d.needs_review


def test_saving_and_loan_warn():
    saving = _items("حطيت 1000 جنيه في الحصالة")[0]
    assert "transaction_type" in saving.needs_review
    assert any("saving" in w for w in saving.warnings)
    loan = _items("سلفت صاحبي 400 جنيه")[0]
    assert any("lent" in w for w in loan.warnings)
    assert loan.category == "other"  # not the category model's guess


def test_mixed_phrases_are_split_with_their_own_type():
    d = _items("ابويا اداني 500 واشتريت بيهم جزمة ب 300")
    assert [(i.transaction_type, i.transaction_kind, int(i.amount)) for i in d] == [
        ("income", "gift_in", 500), ("expense", "purchase", 300)]


def test_subject_moves_to_the_next_phrase():
    d = _items("اديت البواب 50 وماما ادتني 200")
    assert [i.transcript for i in d] == ["اديت البواب 50", "ماما ادتني 200"]
    assert [i.transaction_type for i in d] == ["expense", "income"]


def test_dataset_all_right():
    for line in DATASET.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        got = process_text(row["text"], now=row["reference_time"])
        items = got.items or [got]
        want = row["expected_items"]
        assert [(i.transaction_type, i.transaction_kind, float(i.amount)) for i in items] == [
            (w["transaction_type"], w["transaction_kind"], float(w["amount"])) for w in want], row["id"]
