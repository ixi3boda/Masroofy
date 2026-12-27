"""Merchant gazetteer: aliases in both scripts, ambiguity rules, fuzzy and pattern matching."""
from __future__ import annotations

import pytest

from voice_expense.merchants import get_gazetteer
from voice_expense.rule_extractor import extract_rules


def test_gazetteer_size() -> None:
    assert len(get_gazetteer()) >= 60


@pytest.mark.parametrize("text,merchant", [
    ("دفعت 150 في اوبر", "Uber"), ("دفعت 150 في أوبر", "Uber"), ("دفعت 150 في Uber", "Uber"),
    ("dafa3t 150 f uber", "Uber"), ("دفعت 150 فأوبر", "Uber"), ("دفعت بـUber 150", "Uber"),
    ("اشتريت من كارفور", "Carrefour"), ("from Carrefour", "Carrefour"),
    ("من بي تك", "B.Tech"), ("at B.Tech", "B.Tech"), ("men btech", "B.Tech"),
    ("في ستاربكس", "Starbucks"), ("كشري التحرير", "Koshary El Tahrir"), ("ابو طارق", "Abou Tarek"),
    ("من هايبر وان", "Hyper One"), ("at McDonald's", "McDonald's"), ("ماكدونالدز", "McDonald's"),
    ("صيدلية العزبي", "El Ezaby Pharmacy"), ("فودافون", "Vodafone"), ("نتفليكس", "Netflix"),
    ("ركبت المترو", "Cairo Metro"), ("من مترو ماركت", "Metro Market"), ("H&M", "H&M"),
])
def test_aliases(text: str, merchant: str, now) -> None:
    assert extract_rules(text, now).fields["merchant"] == merchant


@pytest.mark.parametrize("text", [
    "We paid the internet bill 450",      # "we" is a pronoun here
    "In total I paid 300 for lunch",      # "total" is a word here
    "paid 30 at noon for a sandwich",     # "noon" is a time here
    "اشتريت ايس كريم ب 20",               # "كريم" is cream, not Careem
    "عصير orange ب 15",                   # fruit, not the telecom company
])
def test_ambiguous_aliases_not_matched_without_context(text: str, now) -> None:
    assert extract_rules(text, now).fields["merchant"] is None


@pytest.mark.parametrize("text,merchant", [
    ("دفعت فاتورة النت لوي ٤٥٠", "WE"),
    ("Filled up gas at Total for 600 pounds", "TotalEnergies"),
    ("ordered from noon a phone case for 150", "Noon"),
    ("طلبت أكل من طلبات", "Talabat"),
    ("Recharged 50 pounds Orange credit", "Orange"),
])
def test_ambiguous_aliases_with_context(text: str, merchant: str, now) -> None:
    assert extract_rules(text, now).fields["merchant"] == merchant


def test_category_word_is_not_a_merchant(now) -> None:
    r = extract_rules("صرفت 250 على groceries", now)
    assert r.fields["merchant"] is None and r.fields["category"] == "groceries"


def test_fuzzy_match_typo(now) -> None:
    r = extract_rules("paid 90 at Starbuks", now)
    assert r.fields["merchant"] == "Starbucks"


def test_unknown_merchant_from_pattern_is_flagged(now) -> None:
    r = extract_rules("دفعت 20 جنيه في Route 66", now)
    assert r.fields["merchant"] == "Route 66"
    assert "merchant" in r.needs_review


def test_payment_wallet_is_not_merchant(now) -> None:
    r = extract_rules("حولت 500 جنيه فودافون كاش", now)
    assert r.fields["merchant"] is None and r.fields["payment_method"] == "wallet"


def test_canonical() -> None:
    g = get_gazetteer()
    assert g.canonical("أوبر") == "Uber"
    assert g.canonical("unknown shop") is None


# Shops that are not in the gazetteer but are named after a venue word or "اسمه/called".
@pytest.mark.parametrize("text,merchant,category", [
    ("دفعت حساب العشا في مطعم أبو شقرة ٦٥٠ جنيه", "ابو شقره", "food_dining"),
    ("اتغديت في مطعم الشبراوي ب 120 جنيه", "الشبراوي", "food_dining"),
    ("paid 90 at a cafe called Beanos", "Beanos", "food_dining"),
    ("اشتريت هدوم من محل اسمه السلطان ب 800", "السلطان", "shopping"),
])
def test_venue_word_pattern(text: str, merchant: str, category: str, now) -> None:
    r = extract_rules(text, now)
    assert r.fields["merchant"] is not None
    assert r.fields["merchant"].replace("أ", "ا").replace("ة", "ه") == merchant
    assert r.fields["category"] == category
    assert "merchant" in r.needs_review  # unknown shops are always shown to the user


def test_venue_descriptor_is_not_a_name(now) -> None:
    assert extract_rules("اكلت في مطعم كبير ب 300 جنيه", now).fields["merchant"] is None


@pytest.mark.parametrize("text,merchant", [
    ("دفعت 60 جنيه parking في City Stars", "City Stars"), ("دفعت 200 في مول مصر", "Mall of Egypt"),
    ("paid 450 at Mall of Arabia", "Mall of Arabia"), ("من سان ستيفانو", "San Stefano Grand Plaza"),
])
def test_malls(text: str, merchant: str, now) -> None:
    assert extract_rules(text, now).fields["merchant"] == merchant


@pytest.mark.parametrize("text", ["دفعت 300 في عيادة الأسنان", "كشف في عيادة العيون ب 500", "paid 400 at the dental clinic"])
def test_clinic_specialty_is_not_a_name(text: str, now) -> None:
    r = extract_rules(text, now)
    assert r.fields["merchant"] is None and r.fields["category"] == "health"


@pytest.mark.parametrize("text,merchant,category", [
    ("اشتريت كتب من ديوان بـ 400", "Diwan", "education"),
    ("اشتريت طلبات البيت من كازيون ب 350", "Kazyon", "groceries"),
    ("bought sneakers from Nike for 3500", "Nike", "shopping"),
    ("اكلت في بوبايز ب 280", "Popeyes", "food_dining"),
    ("حللت في معامل البرج ب 600", "Al Borg Lab", "health"),
    ("اشتراك ChatGPT ب 1000 جنيه", "ChatGPT", "subscriptions"),
])
def test_new_merchants(text: str, merchant: str, category: str, now) -> None:
    r = extract_rules(text, now)
    assert r.fields["merchant"] == merchant and r.fields["category"] == category


@pytest.mark.parametrize("text,merchant", [
    # Brands Whisper wrote in Arabic letters with a spelling that is not in the alias list.
    ("دفعت 80 جنيه كوفي في سلوانترا", "Cilantro"),
    ("دفعت 45 جنيه في استرقس", "Starbucks"),
    ("طلبت من تلبات بـ 75 جنيه", "Talabat"),
    # A Latin brand split in two.
    ("اتعشيت في Mc Donalds بـ 320 جنيه", "McDonald's"),
])
def test_whisper_spellings(text: str, merchant: str, now) -> None:
    assert extract_rules(text, now).fields["merchant"] == merchant


@pytest.mark.parametrize("text", [
    "Breakfast for 70 pounds",          # "breakfast" sounds like Breadfast: Latin words are never matched by sound
    "طلبت أكل بـ 200 جنيه",            # "طلبت" (I ordered) has Talabat's consonants: verbs are blocked
    "اشتريت كريم للشعر بـ 90 جنيه",     # short skeletons (كريم ~ Careem) are not matched by sound
])
def test_sound_matching_does_not_invent_merchants(text: str, now) -> None:
    assert extract_rules(text, now).fields["merchant"] is None


def test_sound_match_is_flagged_for_review(now) -> None:
    r = extract_rules("دفعت 45 جنيه في استرقس", now)
    assert r.fields["merchant"] == "Starbucks" and "merchant" in r.needs_review
