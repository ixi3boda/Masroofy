"""The phone export (mobile/, written by export_mobile.py) must be complete, readable without scikit-learn, and
in step with the shipped model."""
import hashlib
import json
import math
import re
from pathlib import Path

import numpy as np
import pytest

from sms_model import SmsTxnModel, lex_feats, normalize

HERE = Path(__file__).resolve().parent.parent
MOBILE = HERE / "mobile"


@pytest.fixture(scope="module")
def export():
    meta = json.loads((MOBILE / "sms_model.json").read_text(encoding="utf-8"))
    raw = (MOBILE / "sms_model.bin").read_bytes()

    def tensor(name):
        t = meta["tensors"][name]
        dt = np.dtype(t["dtype"]).newbyteorder("<")
        count = math.prod(t["shape"])
        return np.frombuffer(raw, dtype=dt, count=count, offset=t["offset"]).reshape(t["shape"]).astype(np.float64)

    return meta, raw, tensor


@pytest.fixture(scope="module")
def model():
    return SmsTxnModel.load(str(HERE / "sms_txn_model.joblib"))


@pytest.fixture(scope="module")
def parity():
    return [json.loads(l) for l in (MOBILE / "parity.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]


def test_weights_file_matches_its_checksum(export):
    meta, raw, _ = export
    assert hashlib.sha256(raw).hexdigest() == meta["weights_sha256"]


def test_every_array_lies_inside_the_weights_file(export):
    meta, raw, _ = export
    for name, t in meta["tensors"].items():
        assert t["offset"] % 4 == 0, name
        assert t["offset"] + math.prod(t["shape"]) * np.dtype(t["dtype"]).itemsize <= len(raw), name


# --- a minimal reader that uses only the exported files, as a phone port would --------------------------------
def char_wb_ngrams(text, lo, hi):
    """scikit-learn's char_wb analyzer: n-grams inside each space-padded word."""
    out = []
    for w in re.sub(r"\s\s+", " ", text).split():
        w = " " + w + " "
        for n in range(lo, hi + 1):
            offset = 0
            out.append(w[offset:offset + n])
            while offset + n < len(w):
                offset += 1
                out.append(w[offset:offset + n])
            if offset == 0:
                break
    return out


def word_ngrams(text, pattern, lo, hi):
    toks = re.findall(pattern, text)
    return [" ".join(toks[i:i + n]) for n in range(lo, hi + 1) for i in range(len(toks) - n + 1)]


def tfidf(grams, index, idf):
    counts = {}
    for g in grams:
        if g in index:
            counts[index[g]] = counts.get(index[g], 0) + 1
    vec = {j: (1 + math.log(c)) * idf[j] for j, c in counts.items()}
    norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
    return {j: v / norm for j, v in vec.items()}


def dict_features(d, index):
    """scikit-learn's DictVectorizer: strings become "key=value" with value 1, numbers stay as they are."""
    out = {}
    for k, v in d.items():
        name, val = (f"{k}={v}", 1.0) if isinstance(v, str) else (k, float(v))
        if name in index and val:
            out[index[name]] = out.get(index[name], 0.0) + val
    return out


def type_probabilities(meta, tensor, sms):
    n = normalize(sms).lower()
    c, w = meta["char"], meta["word"]
    ci = {t: i for i, t in enumerate(c["terms"])}
    wi = {t: i for i, t in enumerate(w["terms"])}
    li = {t: i for i, t in enumerate(meta["lex"])}
    x = {}
    x.update(tfidf(char_wb_ngrams(n, *c["ngram_range"]), ci, tensor(c["idf"])))
    off = len(c["terms"])
    x.update({off + j: v for j, v in tfidf(word_ngrams(n, w["token_pattern"], *w["ngram_range"]), wi,
                                           tensor(w["idf"])).items()})
    off += len(w["terms"])
    x.update({off + j: v * meta["params"]["lex_w"] for j, v in dict_features(lex_feats(normalize(sms)), li).items()})
    coef, b = tensor(meta["type"]["coef"]), tensor(meta["type"]["intercept"])
    z = b + sum(coef[:, j] * v for j, v in x.items())
    e = np.exp(z - z.max())
    return dict(zip(meta["type"]["classes"], e / e.sum()))


def test_reader_without_scikit_learn_gets_the_same_type_scores(export, model, parity):
    meta, _, tensor = export
    for row in parity[::25]:                      # 149 messages across every sender
        mine = type_probabilities(meta, tensor, row["sms"])
        X = model._text([normalize(row["sms"])])
        ref = dict(zip(model.type_clf.classes_, model.type_clf.predict_proba(X)[0]))
        for k in ref:
            assert abs(mine[k] - ref[k]) < 0.01, (row["id"], k, mine[k], ref[k])


def test_parity_file_is_in_step_with_the_shipped_model(model, parity):
    """Fails after a retrain until export_mobile.py is run again."""
    for row in parity[::10]:
        p = model.predict(row["sms"])
        for k, v in row["expected"].items():
            got = p["_confidence"] if k == "confidence" else p.get(k)
            assert got == pytest.approx(v, abs=0.01) if k == "confidence" else got == v, (row["id"], k)
