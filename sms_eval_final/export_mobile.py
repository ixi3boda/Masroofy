#!/usr/bin/env python3
"""Export the trained SMS model for running on the phone (offline), and check the export.

    python3 export_mobile.py sms_txn_model.joblib sms_dataset.jsonl mobile/

Writes to the output folder:
  sms_model.bin    the numbers: classifier weights as float16, idf and intercepts as float32, column lists as
                   int32, all little-endian, each array starting at a multiple of 4 bytes
  sms_model.json   everything else: where each array is in sms_model.bin (dtype, shape, byte offset), the
                   vocabularies and feature names in column order, class names, vectorizer settings, thresholds
  parity.jsonl     for every dataset message, what the Python model answers: a port must give the same answers
                   (confidence within 0.01)

Float16 halves the size of float32 and changed 0 of 3,707 answers when measured (2026-12-09). The rules
(numbers, dates, currency, "no fee", leading zeros, merchant spans) are code in sms_model.py: a port carries them
over and is checked with parity.jsonl.

Before writing, the export is checked: the model is rebuilt from the exported values only (weights rounded to
float16) and its answers on the whole dataset are compared with the original model's. It stops if any differ.
"""
from __future__ import annotations

import copy
import gzip
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

from sms_model import SmsTxnModel

FIELDS = ["is_transaction", "type", "amount", "currency", "fee", "balance_after", "merchant", "channel", "datetime",
          "account_last4"]
CONF_TOL = 0.01
FORMAT = 1


class Tensors:
    """Collects arrays into one little-endian buffer and remembers where each one is."""

    def __init__(self):
        self.buf, self.index = bytearray(), {}

    def add(self, name, arr, dtype):
        a = np.ascontiguousarray(np.asarray(arr), dtype=np.dtype(dtype).newbyteorder("<"))
        self.buf += b"\0" * (-len(self.buf) % 4)
        self.index[name] = {"dtype": np.dtype(dtype).name, "shape": list(a.shape), "offset": len(self.buf)}
        self.buf += a.tobytes()
        return a.astype(np.float64) if a.dtype.kind == "f" else a      # what a reader gets back


def ordered(vocabulary):
    terms = [None] * len(vocabulary)
    for t, i in vocabulary.items():
        terms[i] = t
    return terms


def linear(T, name, clf, coef=None):
    """Write a logistic regression; returns the coef and intercept as a reader will see them."""
    c = T.add(name + ".coef", clf.coef_ if coef is None else coef, "float16")
    b = T.add(name + ".intercept", clf.intercept_, "float32")
    return {"classes": [str(x) for x in clf.classes_], "coef": name + ".coef", "intercept": name + ".intercept"}, c, b


def export(m: SmsTxnModel):
    """(json meta, binary weights, model rebuilt from the exported values only)."""
    for v, kind in ((m.v_char, "char_wb"), (m.v_word, "word")):
        p = v.get_params()
        assert p["analyzer"] == kind and p["norm"] == "l2" and p["sublinear_tf"] and p["lowercase"], p
        assert p["strip_accents"] is None and p["use_idf"], p
    T, r = Tensors(), copy.deepcopy(m)
    meta = {"format": FORMAT,
            "params": {"lex_w": m.lex_w, "anc_w": m.anc_w, "ens_w": m.ens_w, "thr": m.thr, "thr_last4": m.thr_last4},
            "text_columns": "char terms, then word terms, then lex features (lex values multiplied by lex_w)"}
    for key, v, rv in (("char", m.v_char, r.v_char), ("word", m.v_word, r.v_word)):
        p = v.get_params()
        meta[key] = {"analyzer": p["analyzer"], "ngram_range": list(p["ngram_range"]), "lowercase": True,
                     "token_pattern": p["token_pattern"] if key == "word" else None, "sublinear_tf": True,
                     "norm": "l2", "terms": ordered(v.vocabulary_), "idf": key + ".idf"}
        rv.idf_ = T.add(key + ".idf", v.idf_, "float32")
    meta["lex"] = list(m.v_lex.feature_names_)

    meta["type"], r.type_clf.coef_, r.type_clf.intercept_ = linear(T, "type", m.type_clf)
    meta["chan"], r.chan_clf.coef_, r.chan_clf.intercept_ = linear(T, "chan", m.chan_clf)
    meta["chan"]["columns"] = "chan.columns"           # the text columns the channel classifier reads, in order
    T.add("chan.columns", m.chan_cols, "int32")
    meta["anc"] = list(m.v_anc.feature_names_)
    meta["type2"], r.type2_clf.coef_, r.type2_clf.intercept_ = linear(T, "type2", m.type2_clf)
    meta["type2"]["columns"] = "text columns, then anc features (multiplied by anc_w)"
    meta["num"], r.num_clf.coef_, r.num_clf.intercept_ = linear(T, "num", m.num_clf)
    meta["num"]["features"] = list(m.v_num.feature_names_)
    meta["tok"], r.tok_clf.coef_, r.tok_clf.intercept_ = linear(T, "tok", m.tok_clf)
    meta["tok"]["features"] = list(m.v_tok.feature_names_)
    if m.date_clf.const:
        meta["date"] = {"const": m.date_clf.const}
    else:
        meta["date"], r.date_clf.clf.coef_, r.date_clf.clf.intercept_ = linear(T, "date", m.date_clf.clf)
        meta["date"].update(const=None, features=list(m.date_clf.v.feature_names_))
    meta["weights_sha256"] = hashlib.sha256(T.buf).hexdigest()
    meta["tensors"] = T.index
    return meta, bytes(T.buf), r


def answer(m, sms):
    p = m.predict(sms)
    return {**{f: p.get(f) for f in FIELDS}, "confidence": p["_confidence"]}


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    model = SmsTxnModel.load(sys.argv[1])
    rows = [json.loads(l) for l in open(sys.argv[2], encoding="utf-8") if l.strip()]
    out = Path(sys.argv[3])

    meta, weights, rebuilt = export(model)
    expected = [answer(model, r["sms"]) for r in rows]
    changed, worst = [], 0.0
    for r, e in zip(rows, expected):
        g = answer(rebuilt, r["sms"])
        worst = max(worst, abs(g["confidence"] - e["confidence"]))
        if any(g[f] != e[f] for f in FIELDS):
            changed.append(r["id"])
    if changed or worst > CONF_TOL:
        sys.exit(f"export check failed: {len(changed)} answers changed (ids {changed[:10]}), "
                 f"largest confidence change {worst:.4f}")

    out.mkdir(parents=True, exist_ok=True)
    (out / "sms_model.bin").write_bytes(weights)
    (out / "sms_model.json").write_text(json.dumps(meta, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    with open(out / "parity.jsonl", "w", encoding="utf-8") as f:
        for r, e in zip(rows, expected):
            f.write(json.dumps({"id": r["id"], "sms": r["sms"], "expected": e}, ensure_ascii=False) + "\n")

    size = lambda b: f"{len(b) / 1e6:.2f} MB (gzipped {len(gzip.compress(b, 9)) / 1e6:.2f} MB)"
    print(f"export check: 0 of {len(rows)} answers changed, largest confidence change {worst:.4f}")
    print("sms_model.bin ", size(weights))
    print("sms_model.json", size((out / "sms_model.json").read_bytes()))
    print("parity.jsonl  ", f"{len(rows)} messages")


if __name__ == "__main__":
    main()
