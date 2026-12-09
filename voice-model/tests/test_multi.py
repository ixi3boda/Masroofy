"""Several expenses in one recording -> one draft per expense in `items`."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

import pytest

from voice_expense.config import get_settings
from voice_expense.multi import split_expenses
from voice_expense.pipeline import process_text

NOW = datetime(2026, 11, 20, 14, 0)


@pytest.mark.parametrize("text,count", [
    ("دفعت ٢٠٠ جنيه في كارفور و ٥٠ جنيه في أوبر امبارح", 2),
    ("صرفت 100 على أكل و 30 على مواصلات امبارح", 2),
    ("I paid 50 for coffee and 120 for lunch", 2),
    ("دفعت 200 جنيه بنزين وبعدين اشتريت سجاير بـ 80", 2),
    ("صرفت 100 على الأكل، 40 مواصلات، و 200 فاتورة الكهربا", 3),
    ("قبضت مرتبي 10000 جنيه و دفعت 3000 ايجار", 2),
])
def test_splits_several_expenses(text: str, count: int) -> None:
    assert len(split_expenses(text, NOW)) == count


@pytest.mark.parametrize("text", [
    "دفعت 150 جنيه في Uber امبارح",
    "اشتريت عيش وجبنة من البقال بـ 45 جنيه",      # glued "و" between two items
    "bought bread and cheese for 45",             # "and" between items, one price
    "دفعت ألف و خمسمية جنيه",                     # one number said in two words
    "اشتريت شاحن من بي تك بألف وخمسمية جنيه",
    "100 جنيه و نص",                              # "and a half"
    "two hundred and fifty pounds at Zara",
    "اشتريت 2 قهوة و كرواسون بـ 150",              # "2" is a quantity
    "I bought 3 shirts and pants for 900",
])
def test_keeps_single_expense_together(text: str) -> None:
    assert split_expenses(text, NOW) == [text]


def test_items_share_date_currency_and_payment() -> None:
    d = process_text("دفعت ٢٠٠ جنيه في كارفور و ٥٠ جنيه في أوبر امبارح كاش", now=NOW)
    assert d.expense_count == 2 and len(d.items) == 2
    a, b = d.items
    assert (a.amount, a.merchant, a.category) == (Decimal("200.00"), "Carrefour", "groceries")
    assert (b.amount, b.merchant, b.category) == (Decimal("50.00"), "Uber", "transport")
    assert a.date == b.date == date(2026, 11, 19)          # "امبارح" said once, at the end
    assert a.payment_method == b.payment_method == "cash"  # "كاش" said once
    # top level = first expense, full transcript (older clients keep working)
    assert d.amount == Decimal("200.00") and "أوبر" in d.transcript
    assert any("2 expenses" in w for w in d.warnings)
    assert all(not it.items for it in d.items)


def test_different_dates_are_kept() -> None:
    d = process_text("دفعت 50 امبارح و 30 النهارده", now=NOW)
    assert [it.date for it in d.items] == [date(2026, 11, 19), date(2026, 11, 20)]


def test_currency_is_shared_in_english() -> None:
    d = process_text("I paid 50 dollars for coffee and 120 for lunch yesterday", now=NOW)
    assert [it.currency for it in d.items] == ["USD", "USD"]
    assert [it.amount for it in d.items] == [Decimal("50.00"), Decimal("120.00")]


def test_single_expense_still_has_one_item() -> None:
    d = process_text("دفعت 150 جنيه في Uber امبارح", now=NOW)
    assert d.expense_count == 1 and len(d.items) == 1 and d.items[0].amount == d.amount


def test_multi_expense_can_be_turned_off(monkeypatch) -> None:
    monkeypatch.setenv("MULTI_EXPENSE", "0")
    d = process_text("I paid 50 for coffee and 120 for lunch", now=NOW, settings=get_settings())
    assert d.expense_count == 1


@pytest.mark.parametrize("text,count", [
    # real Whisper transcript from the demo: "and" glued to the verb, "امبارح" heard as "من بارح", "كاش" as "كش"
    ("اشتريت من بارح تشيرت بـ 200 جنيه من Carrefour ودفعت Uber 50 جنيه كش", 2),
    ("دفعت 200 في كارفور دفعت 50 لأوبر", 2),                     # no "and" at all
    ("اشتريت قميص بـ 300 واشتريت جزمة بـ 700 امبارح", 2),
    ("I paid 50 for coffee then paid 30 for a taxi", 2),
    ("dafa3t 100 f carrefour w dafa3t 50 f uber", 2),
])
def test_splits_at_a_new_paying_verb(text: str, count: int) -> None:
    assert len(split_expenses(text, NOW)) == count


def test_real_demo_transcript() -> None:
    d = process_text("اشتريت من بارح تشيرت بـ 200 جنيه من Carrefour ودفعت Uber 50 جنيه كش", now=NOW)
    a, b = d.items
    assert (a.amount, a.merchant, a.category) == (Decimal("200.00"), "Carrefour", "shopping")  # "تشيرت" beats the shop default
    assert (b.amount, b.merchant, b.category) == (Decimal("50.00"), "Uber", "transport")
    assert a.date == b.date == date(2026, 11, 19)
    assert a.payment_method == b.payment_method == "cash"
    assert b.transcript.startswith("دفعت")  # glued "و" removed


def test_no_trailing_connector_in_item_text() -> None:
    d = process_text("I paid 50 for coffee then paid 30 for a taxi", now=NOW)
    assert d.items[0].transcript == "i paid 50 for coffee"


def test_and_glued_to_a_noun_starts_the_next_item() -> None:
    d = process_text("اشتريت هدوم من ديفاكتو بألف جنيه وجزمة من باتا بسبعمية جنيه وشنطة بتلتمية جنيه",
                     now="2026-11-20T14:00")
    assert [(i.amount, i.merchant) for i in d.items] == [
        (Decimal("1000"), "Defacto"), (Decimal("700"), "Bata"), (Decimal("300"), None)]


def test_piece_starting_with_and_belongs_to_the_next_expense() -> None:
    d = process_text("Paid the electricity bill, 450 pounds, and the internet bill, 300 pounds", now="2026-11-20T14:00")
    assert [(i.amount, i.category) for i in d.items] == [
        (Decimal("450"), "bills_utilities"), (Decimal("300"), "mobile_internet")]


def test_glued_and_inside_an_amount_does_not_split() -> None:
    assert process_text("دفعت عشرة جنيه ونص", now="2026-11-20T14:00").expense_count == 1
