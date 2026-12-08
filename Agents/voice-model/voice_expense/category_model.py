"""A small trained category classifier, used only when the keyword and merchant rules find no category.

WHY it exists:
    Keywords miss things people actually say ("جبت كيلو موز", "صلحت الحنفية"): with no keyword and no
    merchant, the rules can only answer `other`. This model still makes a guess from the whole sentence
    (character and word n-grams), so the user starts from a likely category instead of `other`.
    It never overrides a keyword or a merchant (see categories.classify for the order).

WHY pure Python (no scikit-learn at run time):
    The model is TF-IDF (character 2-5-grams + word 1-2-grams) followed by logistic regression, trained with
    scikit-learn and exported to plain JSON (data/category_model.json.gz) by
    training/category_classifier/train.py. Prediction is a sparse dot product followed by a softmax, so the
    service needs no numpy/scikit-learn, there is no pickle to load, and no library version to pin.
    train.py checks that this code gives the same probabilities as scikit-learn.

WHY these thresholds (measured in training/category_classifier/RESULTS.md, on items never seen in training):
    probability >= TRUST_PROB (0.8): 11/11 right -> confidence 0.75 (like a strong merchant match), no review.
    MIN_PROB (0.3) <= probability < 0.8: about half right -> confidence at most 0.55, so the category stays in
        needs_review and hybrid mode still asks the LLM.
    probability < MIN_PROB: about 1 in 5 right -> not used; `other` as before.

Loading never raises: a missing or broken model file logs one warning and the rules work as before.
"""
from __future__ import annotations

import gzip
import json
import logging
import math
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Optional

from .config import DATA_DIR
from .normalize import normalize_text

logger = logging.getLogger("voice_expense")

MODEL_PATH = DATA_DIR / "category_model.json.gz"
MIN_PROB = 0.3
TRUST_PROB = 0.8
TRUSTED_CONFIDENCE = 0.75
UNSURE_CONFIDENCE_CAP = 0.55
# Categories the model may not choose: income comes from the transaction type, and `other` is the
# rules' own fallback.
NOT_PREDICTED = frozenset({"income", "other"})

_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
_SPACES = re.compile(r"\s\s+")


def prepare(text: str) -> str:
    """The text exactly as the model sees it, in training and at run time: normalized, every number -> 0."""
    return _NUMBER.sub(" 0 ", normalize_text(text or "")).lower()


@dataclass(frozen=True)
class ModelGuess:
    category: str
    probability: float

    @property
    def confidence(self) -> float:
        if self.probability >= TRUST_PROB:
            return TRUSTED_CONFIDENCE
        return round(min(self.probability, UNSURE_CONFIDENCE_CAP), 2)


class CategoryModel:
    """TF-IDF + logistic regression inference over the exported JSON."""

    def __init__(self, data: dict) -> None:
        self.classes: list[str] = data["classes"]
        self.intercept: list[float] = data["intercept"]
        self.char_range: tuple[int, int] = tuple(data["char"]["ngram_range"])  # type: ignore[assignment]
        self.char: dict[str, list[float]] = data["char"]["features"]  # n-gram -> [idf, coef per class...]
        self.word_range: tuple[int, int] = tuple(data["word"]["ngram_range"])  # type: ignore[assignment]
        self.word: dict[str, list[float]] = data["word"]["features"]

    # The two analyzers below follow scikit-learn's TfidfVectorizer (analyzer="char_wb" and analyzer="word"
    # with token_pattern=r"\S+") exactly, so the n-grams match the ones the model was trained on.
    def _char_ngrams(self, text: str) -> list[str]:
        lo, hi = self.char_range
        out: list[str] = []
        for w in _SPACES.sub(" ", text).split():
            w = f" {w} "
            for n in range(lo, hi + 1):
                offset = 0
                out.append(w[offset:offset + n])
                while offset + n < len(w):
                    offset += 1
                    out.append(w[offset:offset + n])
                if offset == 0:  # the word is shorter than n: counted once
                    break
        return out

    def _word_ngrams(self, text: str) -> list[str]:
        lo, hi = self.word_range
        tokens = text.split()
        out: list[str] = []
        for n in range(lo, min(hi, len(tokens)) + 1):
            out.extend(" ".join(tokens[i:i + n]) for i in range(len(tokens) - n + 1))
        return out

    @staticmethod
    def _add(scores: list[float], grams: list[str], features: dict[str, list[float]]) -> None:
        """Add one TF-IDF block (sublinear tf, L2-normalized) times its coefficients to the class scores."""
        weights = {}
        for gram, count in Counter(grams).items():
            row = features.get(gram)
            if row is not None:
                weights[gram] = (1.0 + math.log(count)) * row[0]
        norm = math.sqrt(sum(v * v for v in weights.values()))
        if not norm:
            return
        for gram, value in weights.items():
            coefs = features[gram]
            x = value / norm
            for k in range(len(scores)):
                scores[k] += x * coefs[k + 1]

    def probabilities(self, text: str) -> dict[str, float]:
        prepared = prepare(text)
        scores = list(self.intercept)
        self._add(scores, self._char_ngrams(prepared), self.char)
        self._add(scores, self._word_ngrams(prepared), self.word)
        top = max(scores)
        exp = [math.exp(s - top) for s in scores]
        total = sum(exp)
        return {c: e / total for c, e in zip(self.classes, exp)}

    def guess(self, text: str) -> Optional[ModelGuess]:
        """The most likely category the rules may use, or None when it is too unsure or not allowed."""
        if not (text or "").strip():
            return None
        probs = self.probabilities(text)
        category = max(probs, key=probs.__getitem__)
        if category in NOT_PREDICTED or probs[category] < MIN_PROB:
            return None
        return ModelGuess(category, round(probs[category], 4))


@lru_cache(maxsize=4)
def load_model(path: Optional[str] = None) -> Optional[CategoryModel]:
    """Load the model once per process. None (with a warning) when the file is missing or unreadable."""
    p = Path(path) if path else MODEL_PATH
    try:
        with gzip.open(p, "rt", encoding="utf-8") as f:
            return CategoryModel(json.load(f))
    except Exception as exc:  # a missing/broken model must never break the rules
        logger.warning("Category model not loaded from %s (%s); categories come from keywords and merchants only.",
                       p, exc)
        return None


def guess_category(text: str) -> Optional[ModelGuess]:
    model = load_model()
    return model.guess(text) if model else None
