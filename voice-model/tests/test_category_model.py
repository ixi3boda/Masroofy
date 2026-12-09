"""The trained category model: only a fallback after keywords and merchants, never raises, reviewed when unsure."""
from __future__ import annotations

import gzip
import json

import pytest

from voice_expense import category_model
from voice_expense.categories import CONTESTED_CONFIDENCE, DISAGREE_PROB, category_ids, classify
from voice_expense.category_model import (MIN_PROB, TRUST_PROB, CategoryModel, ModelGuess, guess_category,
                                          load_model, prepare)
from voice_expense.config import get_settings
from voice_expense.extractor import extract
from voice_expense.normalize import normalize_text, tokenize
from voice_expense.pipeline import process_text
from voice_expense.rule_extractor import extract_rules

from .test_extractor_fallbacks import FakeClient, _good, _llm


def _tokens(text: str):
    return tokenize(normalize_text(text))


def test_shipped_model_loads_with_every_category() -> None:
    model = load_model()
    assert model is not None
    assert set(model.classes) == set(category_ids())


def test_prepare_normalizes_and_hides_numbers() -> None:
    assert prepare("Paid ١٥٠ for COFFEE") == "paid  0  for coffee"


def test_probabilities_sum_to_one() -> None:
    probs = load_model().probabilities("جبت بطاطس وبصل ب٤٠")
    assert abs(sum(probs.values()) - 1) < 1e-9


@pytest.mark.parametrize("text,category", [
    ("جبت بطاطس وبصل ب٤٠", "groceries"),               # no keyword, no merchant
    ("paid 150 for a toothbrush and deodorant", "personal_care"),
])
def test_model_fills_the_category_when_rules_have_none(now, text: str, category: str) -> None:
    assert extract_rules(text, now, use_category_model=False).fields["category"] == "other"
    r = extract_rules(text, now)
    assert r.fields["category"] == category
    assert r.debug["category_source"] == "model"
    assert r.category_candidates[0]["source"] == "model"


def test_keyword_and_merchant_beat_the_model() -> None:
    wrong = lambda: ModelGuess("travel", 0.99)  # noqa: E731
    assert classify(_tokens("دفعت 100 جنيه بنزين"), model_guess=wrong).category == "fuel"
    res = classify(_tokens("دفعت 150 جنيه في اوبر"), merchant_category="transport", merchant_confidence=0.9,
                   model_guess=wrong)
    assert res.category == "transport" and res.source == "merchant"


def test_model_is_not_called_when_the_merchant_backs_the_keyword() -> None:
    calls = []
    classify(_tokens("ركبت تاكسي"), merchant_category="transport", model_guess=lambda: calls.append(1))
    assert calls == []


def test_a_sure_model_that_disagrees_sends_the_keyword_category_for_review() -> None:
    res = classify(_tokens("روحت الصالون"), model_guess=lambda: ModelGuess("housing", 0.7))
    assert res.category == "personal_care"  # the keyword still wins...
    assert res.confidence == CONTESTED_CONFIDENCE  # ...but the user checks it
    assert [c["category"] for c in res.candidates] == ["personal_care", "housing"]


def test_an_unsure_or_agreeing_model_leaves_the_keyword_alone() -> None:
    unsure = classify(_tokens("روحت الصالون"), model_guess=lambda: ModelGuess("housing", DISAGREE_PROB - 0.01))
    agreeing = classify(_tokens("ركبت تاكسي"), model_guess=lambda: ModelGuess("transport", 0.9))
    assert unsure.confidence == agreeing.confidence == 0.85


def test_a_disagreeing_merchant_alone_does_not_question_the_keyword() -> None:
    # Department stores: "هدوم من كارفور" is shopping, whatever Carrefour's default is.
    res = classify(_tokens("اشتريت هدوم"), merchant_category="groceries")
    assert res.category == "shopping" and res.confidence == 0.85
    # The model may still question it.
    asked = classify(_tokens("دفعت فاتورة"), merchant_category="mobile_internet",
                     model_guess=lambda: ModelGuess("mobile_internet", 0.8))
    assert asked.confidence == CONTESTED_CONFIDENCE


def test_model_beats_llm_and_other() -> None:
    res = classify(_tokens("دفعت 100 جنيه"), llm_category="travel", model_guess=lambda: ModelGuess("groceries", 0.9))
    assert res.category == "groceries" and res.source == "model"


def test_confidence_follows_probability() -> None:
    assert ModelGuess("groceries", TRUST_PROB).confidence == 0.75          # trusted: not reviewed
    assert ModelGuess("groceries", 0.7).confidence == 0.55                 # unsure: reviewed
    assert ModelGuess("groceries", 0.35).confidence == 0.35


def test_trusted_guess_is_not_reviewed_unsure_guess_is(now, monkeypatch) -> None:
    monkeypatch.setattr("voice_expense.rule_extractor.guess_category", lambda t: ModelGuess("groceries", 0.95))
    assert "category" not in extract_rules("دفعت 100 جنيه", now).needs_review
    monkeypatch.setattr("voice_expense.rule_extractor.guess_category", lambda t: ModelGuess("groceries", 0.5))
    r = extract_rules("دفعت 100 جنيه", now)
    assert r.fields["category"] == "groceries" and "category" in r.needs_review


def test_unsure_or_forbidden_guesses_are_dropped() -> None:
    model = load_model()
    assert model.guess("") is None
    assert model.guess("دفعت 100 جنيه") is None  # no clue at all: below MIN_PROB, stays `other`
    probs = model.probabilities("got a 2000 bonus")
    assert max(probs, key=probs.get) == "income" and model.guess("got a 2000 bonus") is None
    assert MIN_PROB < TRUST_PROB


def test_setting_turns_it_off(now, monkeypatch) -> None:
    text = "جبت بطاطس وبصل ب٤٠"
    assert process_text(text, now=now).category == "groceries"
    monkeypatch.setenv("CATEGORY_MODEL", "0")
    assert get_settings().category_model is False
    assert process_text(text, now=now).category == "other"


def test_field_sources_name_the_model(now) -> None:
    d = process_text("جبت بطاطس وبصل ب٤٠", now=now)
    assert d.field_sources["category"] == "model"


def test_llm_still_replaces_an_unsure_guess(now, monkeypatch) -> None:
    monkeypatch.setattr("voice_expense.rule_extractor.guess_category", lambda t: ModelGuess("groceries", 0.4))
    client = FakeClient([_good(amount=100, merchant=None, category="gifts_donations")])
    out = extract("دفعت 100 جنيه", now, mode="hybrid", llm=_llm(client))
    assert out.fields["category"] == "gifts_donations"
    assert out.field_sources["category"] == "llm"


def test_llm_agreeing_with_the_model_is_recorded(now, monkeypatch) -> None:
    monkeypatch.setattr("voice_expense.rule_extractor.guess_category", lambda t: ModelGuess("groceries", 0.95))
    client = FakeClient([_good(amount=None, merchant=None, category="groceries")])
    out = extract("جبت حاجات", now, mode="hybrid", llm=_llm(client))  # no amount -> the LLM is asked
    assert out.fields["category"] == "groceries"
    assert out.field_sources["category"] == "model+llm"


def test_missing_or_broken_model_never_raises(tmp_path, monkeypatch, now) -> None:
    assert load_model(str(tmp_path / "missing.json.gz")) is None
    broken = tmp_path / "broken.json.gz"
    broken.write_bytes(gzip.compress(b"{not json"))
    assert load_model(str(broken)) is None
    monkeypatch.setattr(category_model, "MODEL_PATH", tmp_path / "missing.json.gz")
    load_model.cache_clear()
    try:
        assert guess_category("جبت بطاطس وبصل ب٤٠") is None
        assert extract_rules("جبت بطاطس وبصل ب٤٠", now).fields["category"] == "other"
    finally:
        load_model.cache_clear()


def test_inference_matches_a_hand_computed_model() -> None:
    # One char n-gram and one word, two classes: checks tf-idf, l2 norm and softmax by hand.
    data = {"classes": ["a", "b"], "intercept": [0.0, 0.0],
            "char": {"ngram_range": [5, 5], "features": {" xyz ": [1.0, 2.0, 0.0]}},
            "word": {"ngram_range": [1, 1], "features": {"xyz": [1.0, 0.0, 1.0]}}}
    probs = CategoryModel(json.loads(json.dumps(data))).probabilities("xyz")
    # both blocks have one feature -> normalized weight 1: scores a=2, b=1
    import math
    assert probs["a"] == pytest.approx(math.exp(2) / (math.exp(2) + math.exp(1)))
