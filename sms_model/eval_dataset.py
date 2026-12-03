"""Run the local AraBERT -> MARBERT pipeline (test_sms.predict, the same inference gui_sms.py uses)
on every SMS of sms_eval_final/sms_dataset_2200.jsonl, save each prediction and the metrics to JSON,
and print the totals.

    python eval_dataset.py
    python eval_dataset.py --data ../sms_eval_final/sms_dataset_2200.jsonl --out eval_2200_results.json
    python eval_dataset.py --limit 50          # quick smoke test on the first 50 SMS
    python eval_dataset.py --rescore eval_2200_results.json   # recompute metrics, no model run

Metrics
  * detection     is_transaction (binary): accuracy, precision, recall, F1, specificity, TP/FP/FN/TN
  * type          7 transaction types + "none" for non-transactions, over all SMS:
                  accuracy, macro / weighted precision, recall, F1, per-class report, confusion matrix
  * fields        on true positives (gold and predicted transaction): accuracy of type, amount,
                  currency, merchant (exact and normalized: case / spaces), direction
  * full record   share of gold transactions whose type, amount, currency and merchant are all right
  * overall     summary table at the end: detection, type (macro / weighted) and END-TO-END
                  (a record is right only if detected with type, amount, currency, merchant all right)
  * latency       ms per SMS (mean, median, p95)
The model does not output fee, balance_after, channel, datetime or account_last4, so those are not scored.
"""
import argparse
import json
import os
import re
import statistics
import sys
import time
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from test_sms import load_models, predict      # noqa: E402  (sets the offline env vars on import)

DEFAULT_DATA = os.path.join(HERE, "..", "sms_eval_final", "sms_dataset_2200.jsonl")
DEFAULT_OUT = os.path.join(HERE, "eval_2200_results.json")
TYPE_DIRECTION = {"debit": "deducted", "transfer_out": "deducted", "atm_withdrawal": "deducted",
                  "bill_payment": "deducted", "credit": "added", "transfer_in": "added", "other": None}
NONE = "none"


def load_data(path):
    with open(path, encoding="utf-8") as f:
        text = f.read().strip()
    if text.startswith("["):                       # a plain JSON list also works
        return json.loads(text)
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def amount_eq(a, b):
    if a is None or b is None:
        return a is b
    return abs(float(a) - float(b)) < 0.005


def norm(s):
    return None if s is None else re.sub(r"\s+", " ", str(s)).strip().casefold()


def binary_metrics(gold, pred):
    tp = sum(g and p for g, p in zip(gold, pred))
    fp = sum((not g) and p for g, p in zip(gold, pred))
    fn = sum(g and not p for g, p in zip(gold, pred))
    tn = sum((not g) and not p for g, p in zip(gold, pred))
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    return {"accuracy": (tp + tn) / max(len(gold), 1), "precision": prec, "recall": rec,
            "f1": 2 * prec * rec / (prec + rec) if prec + rec else 0.0,
            "specificity": tn / (tn + fp) if tn + fp else None,
            "tp": tp, "fp": fp, "fn": fn, "tn": tn}


def multiclass_metrics(gold, pred):
    from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, precision_recall_fscore_support
    labels = sorted(set(gold) | set(pred))
    out = {"accuracy": accuracy_score(gold, pred), "labels": labels}
    for avg in ("macro", "weighted"):
        p, r, f, _ = precision_recall_fscore_support(gold, pred, labels=labels, average=avg, zero_division=0)
        out[avg] = {"precision": p, "recall": r, "f1": f}
    out["per_class"] = classification_report(gold, pred, labels=labels, output_dict=True, zero_division=0)
    out["confusion_matrix"] = {"rows_gold_cols_pred": labels,
                               "matrix": confusion_matrix(gold, pred, labels=labels).tolist()}
    out["report_text"] = classification_report(gold, pred, labels=labels, digits=3, zero_division=0)
    return out


def score(rows):
    gold_tx = [r["expected"]["is_transaction"] for r in rows]
    pred_tx = [r["pred"]["is_transaction"] for r in rows]
    gold_type = [r["expected"]["type"] or NONE if r["expected"]["is_transaction"] else NONE for r in rows]
    pred_type = [r["pred"]["type"] or NONE if r["pred"]["is_transaction"] else NONE for r in rows]

    fields = Counter()
    tp_rows = [r for r in rows if r["expected"]["is_transaction"] and r["pred"]["is_transaction"]]
    full = 0
    for r in tp_rows:
        g, p = r["expected"], r["pred"]
        ok = {"type": g["type"] == p["type"],
              "amount": amount_eq(g["amount"], p["amount"]),
              "currency": g["currency"] == p["currency"],
              "merchant_exact": g["merchant"] == p["merchant"],
              "merchant_normalized": norm(g["merchant"]) == norm(p["merchant"]),
              "direction": TYPE_DIRECTION.get(g["type"]) == p["direction"]}
        r["correct"] = ok
        fields.update(k for k, v in ok.items() if v)
        full += ok["type"] and ok["amount"] and ok["currency"] and ok["merchant_normalized"]
    n_tp, n_gold = len(tp_rows), sum(gold_tx)

    times = [r["pred"]["timing_ms"]["total"] for r in rows]
    det = binary_metrics(gold_tx, pred_tx)
    # end-to-end: a record counts as right only if detected AND type+amount+currency+merchant are right;
    # an SMS counts as right if it is a correctly rejected non-transaction or such a right record
    e_prec = full / (det["tp"] + det["fp"]) if det["tp"] + det["fp"] else 0.0
    e_rec = full / n_gold if n_gold else 0.0
    overall = {"accuracy": (det["tn"] + full) / max(len(rows), 1), "precision": e_prec, "recall": e_rec,
               "f1": 2 * e_prec * e_rec / (e_prec + e_rec) if e_prec + e_rec else 0.0,
               "correct_records": full, "predicted_records": det["tp"] + det["fp"], "gold_records": n_gold}
    return {
        "n": len(rows),
        "n_gold_transactions": n_gold,
        "detection": det,
        "type": multiclass_metrics(gold_type, pred_type),
        "fields_on_true_positives": {"n": n_tp, **{k: fields[k] / n_tp if n_tp else None
                                                   for k in ("type", "amount", "currency", "merchant_exact",
                                                             "merchant_normalized", "direction")}},
        "full_record_exact": full / n_gold if n_gold else None,
        "overall_end_to_end": overall,
        "predicted_class_counts": dict(Counter(r["pred"]["class"] for r in rows)),
        "no_record_reasons": dict(Counter(r["pred"]["reason"].split(":")[0] for r in rows
                                          if r["pred"]["reason"])),
        "latency_ms": {"mean": statistics.mean(times), "median": statistics.median(times),
                       "p95": sorted(times)[int(0.95 * (len(times) - 1))], "max": max(times)} if times else None,
    }


def print_report(m):
    d, t, f = m["detection"], m["type"], m["fields_on_true_positives"]
    pct = lambda v: "   -  " if v is None else f"{v:6.3f}"
    print(f"\n==================== {m['n']} SMS  ({m['n_gold_transactions']} gold transactions)")
    print("\nTransaction detection (is_transaction)")
    for k in ("accuracy", "precision", "recall", "f1", "specificity"):
        print(f"  {k:12s} {pct(d[k])}")
    print(f"  TP={d['tp']}  FP={d['fp']}  FN={d['fn']}  TN={d['tn']}")
    print("\nTransaction type (7 types + 'none', all SMS)")
    print(f"  accuracy     {pct(t['accuracy'])}")
    for avg in ("macro", "weighted"):
        a = t[avg]
        print(f"  {avg:8s} P={a['precision']:.3f}  R={a['recall']:.3f}  F1={a['f1']:.3f}")
    print("\n" + "\n".join("  " + line for line in t["report_text"].splitlines()))
    print(f"\nField accuracy on true positives (n={f['n']})")
    for k in ("type", "amount", "currency", "merchant_exact", "merchant_normalized", "direction"):
        print(f"  {k:20s} {pct(f[k])}")
    print(f"\nFull record exact (type+amount+currency+merchant, over gold tx)  {pct(m['full_record_exact'])}")
    print(f"Predicted classes: {m['predicted_class_counts']}")
    if m["latency_ms"]:
        lat = m["latency_ms"]
        print(f"Latency ms/SMS: mean {lat['mean']:.1f}  median {lat['median']:.1f}  p95 {lat['p95']:.1f}  "
              f"max {lat['max']:.1f}")

    o = m["overall_end_to_end"]
    print("\n==================== OVERALL")
    print(f"  {'':28s} {'accuracy':>9s} {'precision':>9s} {'recall':>9s} {'f1':>9s}")
    for name, r in (("detection (is_transaction)", d), ("type, macro avg", {**t["macro"], "accuracy": t["accuracy"]}),
                    ("type, weighted avg", {**t["weighted"], "accuracy": t["accuracy"]}),
                    ("END-TO-END (full record)", o)):
        print(f"  {name:28s} {r['accuracy']:9.3f} {r['precision']:9.3f} {r['recall']:9.3f} {r['f1']:9.3f}")
    print(f"  end-to-end: {o['correct_records']} fully correct records of {o['predicted_records']} predicted "
          f"and {o['gold_records']} real transactions; accuracy counts correctly rejected non-transactions too")


def main():
    ap = argparse.ArgumentParser(description="Evaluate test_sms.predict on the labelled SMS dataset")
    ap.add_argument("--data", default=DEFAULT_DATA)
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--limit", type=int, help="only the first N SMS")
    ap.add_argument("--rescore", metavar="RESULTS_JSON",
                    help="recompute and print the metrics from a saved results file, without running the models")
    a = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    if a.rescore:
        with open(a.rescore, encoding="utf-8") as f:
            saved = json.load(f)
        saved["metrics"] = score(saved["predictions"])
        with open(a.rescore, "w", encoding="utf-8") as f:
            json.dump(saved, f, ensure_ascii=False, indent=1, default=float)
        print_report(saved["metrics"])
        print(f"\nUpdated metrics in {os.path.abspath(a.rescore)}")
        return

    data = load_data(a.data)[: a.limit]
    print(f"{len(data)} SMS from {os.path.abspath(a.data)}", file=sys.stderr)
    t = time.time()
    models = load_models()
    print(f"models loaded in {time.time() - t:.1f} s", file=sys.stderr)

    rows, t0 = [], time.time()
    for i, r in enumerate(data, 1):
        rows.append({"id": r.get("id"), "sender": r.get("sender"), "sms": r["sms"],
                     "expected": r["expected"], "pred": predict(models, r["sms"])})
        if i % 50 == 0 or i == len(data):
            el = time.time() - t0
            print(f"  {i}/{len(data)}  {el:.0f} s elapsed, ~{el / i * (len(data) - i):.0f} s left",
                  file=sys.stderr)

    metrics, n_errors = save_results(rows, a.data, a.out)
    print_report(metrics)
    print(f"\nSaved predictions, metrics and {n_errors} errors to {os.path.abspath(a.out)}")


def is_error(r):
    """Wrong detection, or a detected transaction with a wrong field (score() must have run first)."""
    if r["expected"]["is_transaction"] != r["pred"]["is_transaction"]:
        return True
    return bool(r.get("correct")) and not all(v for k, v in r["correct"].items() if k != "merchant_exact")


def save_results(rows, data_path, out_path):
    """Score the rows and write metrics + errors + predictions to out_path. -> (metrics, n_errors)"""
    metrics = score(rows)
    errors = [{"id": r["id"], "sender": r["sender"], "sms": r["sms"], "expected": r["expected"],
               "pred": r["pred"], "correct": r.get("correct")} for r in rows if is_error(r)]
    out = {"data": os.path.abspath(data_path), "metrics": metrics, "n_errors": len(errors),
           "errors": errors, "predictions": rows}
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1, default=float)
    return metrics, len(errors)


if __name__ == "__main__":
    main()
