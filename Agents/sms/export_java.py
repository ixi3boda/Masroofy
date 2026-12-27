#!/usr/bin/env python3
"""Export a trained SmsTxnModel to the gzipped JSON that the Java port (sms-backend, package
com.example.sms) loads. Floats are written with repr, so Java reads back the exact same doubles.

Usage: python3 export_java.py sms_txn_model.joblib ../sms-backend/src/main/resources/sms/sms_model.json.gz

After retraining:  train -> export_java.py -> make_parity_fixture.py (into the Java test resources) -> mvn test
"""
import gzip, json, sys
import numpy as np
from sms_model import SmsTxnModel


def linear(clf, width=None, cols=None):
    """classes, intercept and a dense coef matrix. With cols, coef columns are scattered back to
    `width` (zeros elsewhere), so the Java side can score the full feature vector."""
    coef = clf.coef_
    if cols is not None:
        full = np.zeros((coef.shape[0], width))
        full[:, cols] = coef
        coef = full
    return {"classes": [str(c) for c in clf.classes_], "intercept": clf.intercept_.tolist(),
            "coef": coef.tolist()}


def names(dv):
    return list(dv.feature_names_)


def terms(tfidf):
    out = [None] * len(tfidf.vocabulary_)
    for t, i in tfidf.vocabulary_.items():
        out[i] = t
    return {"terms": out, "idf": tfidf.idf_.tolist()}


def export(m):
    width = len(m.v_char.vocabulary_) + len(m.v_word.vocabulary_) + len(m.v_lex.feature_names_)
    d = {
        "format": 1,
        "params": {"lex_w": m.lex_w, "anc_w": m.anc_w, "ens_w": m.ens_w, "thr": m.thr, "thr_last4": m.thr_last4},
        "char": terms(m.v_char), "word": terms(m.v_word), "lex": names(m.v_lex),
        "type": linear(m.type_clf),
        "chan": linear(m.chan_clf, width, m.chan_cols),
        "anc": names(m.v_anc), "type2": linear(m.type2_clf),
        "num": {"features": names(m.v_num), **linear(m.num_clf)},
        "tok": {"features": names(m.v_tok), **linear(m.tok_clf)},
        "date": ({"const": m.date_clf.const} if m.date_clf.const else
                 {"const": None, "features": names(m.date_clf.v), **linear(m.date_clf.clf)}),
    }
    assert m.v_char.get_params()["analyzer"] == "char_wb" and m.v_char.ngram_range == (2, 5)
    assert m.v_word.ngram_range == (1, 2) and m.v_char.sublinear_tf and m.v_word.sublinear_tf
    return d


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    model = SmsTxnModel.load(sys.argv[1])
    with gzip.open(sys.argv[2], "wt", encoding="utf-8") as f:
        json.dump(export(model), f, ensure_ascii=False, separators=(",", ":"))
    print("wrote", sys.argv[2])
