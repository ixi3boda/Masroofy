"""Rules vs classifier vs hybrid for the expense category.

    python run_experiment.py train.tsv           # optimistic: items may also appear in the test set
    python run_experiment.py train_strict.tsv    # pessimistic: every test item is unseen in training

Hybrid = the current rules first; only when their category confidence is below 0.6 (no keyword, weak merchant,
a tie, or `other`) is the classifier used, and only if its top probability is at least TAU.
"""
from __future__ import annotations

import collections
import glob
import json
import re
import sys
from pathlib import Path

import numpy as np
from scipy.sparse import hstack
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import cross_val_score
from sklearn.pipeline import FeatureUnion, make_pipeline

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))
from voice_expense.config import get_settings  # noqa: E402
from voice_expense.normalize import normalize_text  # noqa: E402
from voice_expense.pipeline import process_text  # noqa: E402

REF = "2026-11-20T14:00:00+02:00"
RULE_CONF = 0.6
SETTINGS = get_settings().with_overrides(multi_expense=False, category_model=False)  # the rules alone


def prep(text: str) -> str:
    return re.sub(r"\d+([.,]\d+)?", " 0 ", normalize_text(text))


def read_tsv(path: Path) -> tuple[list[str], list[str]]:
    rows = [l.rstrip("\n").split("\t") for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    return [r[1] for r in rows], [r[0] for r in rows]


def build() -> object:
    feats = FeatureUnion([
        ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=2, sublinear_tf=True)),
        ("word", TfidfVectorizer(analyzer="word", ngram_range=(1, 2), token_pattern=r"\S+", sublinear_tf=True)),
    ])
    return make_pipeline(feats, LogisticRegression(C=10, max_iter=3000))


def rules(texts: list[str]) -> list[tuple[str, float]]:
    out = []
    for t in texts:
        d = process_text(t, now=REF, extractor="rules", settings=SETTINGS)
        out.append((d.category, d.confidence.get("category", 0.0)))
    return out


def score(texts, gold, rule_out, clf, taus=(0.0, 0.3, 0.4, 0.5, 0.6)):
    proba = clf.predict_proba([prep(t) for t in texts])
    classes = clf.classes_
    top = classes[proba.argmax(1)]
    topp = proba.max(1)
    n = len(gold)
    res = {"rules": sum(r[0] == g for r, g in zip(rule_out, gold)) / n,
           "classifier": sum(c == g for c, g in zip(top, gold)) / n}
    for tau in taus:
        pred = [c if (r[1] < RULE_CONF and p >= tau) else r[0] for r, c, p in zip(rule_out, top, topp)]
        res[f"hybrid tau={tau}"] = sum(p == g for p, g in zip(pred, gold)) / n
    return res, top, topp


def main() -> None:
    train_path = HERE / (sys.argv[1] if len(sys.argv) > 1 else "train.tsv")
    X, y = read_tsv(train_path)
    Xp = [prep(t) for t in X]
    clf = build()
    cv = cross_val_score(build(), Xp, y, cv=5)
    clf.fit(Xp, y)
    print(f"training data: {train_path.name}, {len(X)} sentences; 5-fold CV on it: {cv.mean():.3f}"
          " (same generator, so expect it to be high)\n")

    tx, ty = read_tsv(HERE / "fresh_test.tsv")
    r_out = rules(tx)
    res, top, topp = score(tx, ty, r_out, clf)
    print(f"FRESH TEST (n={len(ty)})")
    for k, v in res.items():
        print(f"  {k:18s} {v:.3f}")
    # Where the rules were confident, does the classifier agree? (it never overrides them in the hybrid)
    conf_idx = [i for i, r in enumerate(r_out) if r[1] >= RULE_CONF]
    low_idx = [i for i, r in enumerate(r_out) if r[1] < RULE_CONF]
    print(f"  rules confident on {len(conf_idx)}: rules right {sum(r_out[i][0] == ty[i] for i in conf_idx)}")
    print(f"  rules unsure on {len(low_idx)}: classifier right {sum(top[i] == ty[i] for i in low_idx)}")
    print("\n  classifier mistakes on the sentences the rules were unsure about:")
    for i in low_idx:
        if top[i] != ty[i]:
            print(f"    {ty[i]:16s} -> {top[i]:16s} p={topp[i]:.2f}  {tx[i]}")

    print("\nOLD TEST SETS (regression check; the rules were tuned on these)")
    files = sorted(glob.glob(str(HERE.parent.parent / "eval/dataset/**/*.jsonl"), recursive=True))
    for f in files:
        if "multi" in f:
            continue
        rows = [json.loads(l) for l in open(f, encoding="utf-8") if l.strip()]
        texts = [r["text"] for r in rows]
        gold = [r["expected"]["category"] for r in rows]
        res, _, _ = score(texts, gold, rules(texts), clf, taus=(0.5,))
        name = str(Path(f).relative_to(HERE.parent.parent / "eval/dataset"))
        print(f"  {name:40s} n={len(rows):3d}  rules {res['rules']:.3f}  classifier {res['classifier']:.3f}"
              f"  hybrid(tau=0.5) {res['hybrid tau=0.5']:.3f}")


if __name__ == "__main__":
    main()
