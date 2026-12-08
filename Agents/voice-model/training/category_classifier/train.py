"""Train the category model and export it for voice_expense/category_model.py.

    pip install -r requirements.txt -r requirements-train.txt
    python training/category_classifier/generate_data.py > training/category_classifier/train.tsv
    python training/category_classifier/train.py                                 # synthetic sentences only
    python training/category_classifier/train.py train.tsv confirmed_train.tsv   # + users' confirmed sentences
    python training/category_classifier/train.py ... --out /tmp/model.json.gz    # try it without replacing

Trains on every TSV given (`category<TAB>sentence`, names relative to this folder), writes the model
(default voice_expense/data/category_model.json.gz), then checks that the pure-Python predictor gives the same
answers as scikit-learn on every training and test sentence (it stops with an error if not).
When confirmed_test.tsv exists (export_confirmed.py), it also prints the accuracy of the model it replaces and of
the new one on those real sentences, which no model was trained on.
"""
from __future__ import annotations

import argparse
import gzip
import json
import sys
from pathlib import Path
from typing import Optional

import numpy as np
import sklearn
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, make_pipeline

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT))
from voice_expense.category_model import MODEL_PATH, CategoryModel, prepare  # noqa: E402

CHAR_RANGE = (2, 5)
WORD_RANGE = (1, 2)
DECIMALS = 5


def accuracy(model: Optional[CategoryModel], X: list[str], y: list[str]) -> str:
    if model is None:
        return "no model"
    right = sum(max(probs, key=probs.get) == cat for probs, cat in ((model.probabilities(t), c) for t, c in zip(X, y)))
    return f"{right}/{len(y)} = {right / len(y):.1%}"


def read_tsv(path: Path) -> tuple[list[str], list[str]]:
    rows = [l.split("\t") for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    return [r[1] for r in rows], [r[0] for r in rows]


def build():
    # lowercase=False: prepare() already lowercases, exactly like the run-time code.
    feats = FeatureUnion([
        ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=CHAR_RANGE, min_df=2, sublinear_tf=True,
                                 lowercase=False)),
        ("word", TfidfVectorizer(analyzer="word", ngram_range=WORD_RANGE, token_pattern=r"\S+", sublinear_tf=True,
                                 lowercase=False)),
    ])
    return make_pipeline(feats, LogisticRegression(C=10, max_iter=3000))


def export(clf, train_name: str, n: int) -> dict:
    union, lr = clf[0], clf[1]
    coef = lr.coef_  # (classes, features): char features first, then word features (FeatureUnion order)
    out = {"format": 1, "trained_on": f"{train_name} ({n} sentences)", "sklearn_version": sklearn.__version__,
           "classes": [str(c) for c in lr.classes_],
           "intercept": [round(float(v), DECIMALS) for v in lr.intercept_]}
    offset = 0
    for name, vec, rng in (("char", union.transformer_list[0][1], CHAR_RANGE),
                           ("word", union.transformer_list[1][1], WORD_RANGE)):
        feats = {}
        for gram, j in vec.vocabulary_.items():
            col = coef[:, offset + j]
            feats[gram] = [round(float(vec.idf_[j]), DECIMALS)] + [round(float(v), DECIMALS) for v in col]
        out[name] = {"ngram_range": list(rng), "features": feats}
        offset += len(vec.vocabulary_)
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("data", nargs="*", default=["train.tsv"], help="training TSVs, in this folder")
    parser.add_argument("--out", type=Path, default=MODEL_PATH, help="where to write the model")
    args = parser.parse_args()

    X, y = [], []
    for name in args.data:
        texts, cats = read_tsv(HERE / name)
        X += texts
        y += cats
    clf = build().fit([prepare(t) for t in X], y)
    data = export(clf, " + ".join(args.data), len(X))

    test_path = HERE / "confirmed_test.tsv"
    previous = CategoryModel(json.loads(gzip.decompress(args.out.read_bytes()))) if args.out.is_file() else None

    args.out.write_bytes(gzip.compress(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()))
    print(f"wrote {args.out} ({args.out.stat().st_size / 1e6:.2f} MB) from {len(X)} sentences, "
          f"{len(data['char']['features']) + len(data['word']['features'])} features")

    # Parity: the pure-Python predictor must agree with scikit-learn.
    model = CategoryModel(data)
    texts = X + read_tsv(HERE / "fresh_test.tsv")[0]
    sk = clf.predict_proba([prepare(t) for t in texts])
    worst, disagree = 0.0, 0
    for text, row in zip(texts, sk):
        mine = model.probabilities(text)
        worst = max(worst, max(abs(mine[c] - p) for c, p in zip(clf.classes_, row)))
        disagree += max(mine, key=mine.get) != clf.classes_[int(np.argmax(row))]
    print(f"parity on {len(texts)} sentences: max probability difference {worst:.2e}, top class differs {disagree}x")
    if worst > 1e-3 or disagree:
        sys.exit("parity check FAILED: category_model.py does not reproduce scikit-learn")

    if test_path.is_file():
        X_test, y_test = read_tsv(test_path)
        print(f"real held-out sentences ({test_path.name}): replaced model {accuracy(previous, X_test, y_test)}, "
              f"new model {accuracy(model, X_test, y_test)}")


if __name__ == "__main__":
    main()
