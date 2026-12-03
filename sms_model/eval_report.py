"""Print an evaluate.py-style report (sms_eval_final/evaluate.py) for the AraBERT -> MARBERT pipeline.

    python eval_report.py                     # reuse the predictions in eval_2200_results.json (seconds)
    python eval_report.py --run               # run the models on every SMS first (~15-20 min on CPU)
    python eval_report.py --results other.json --manifest ../sms_eval_final/manifest_2200.csv

Same metrics and layout as evaluate.py: tx precision / recall / F1, share of non-transactions rejected,
full-record exact, per-field accuracy on true positives, then "by provenance" and "by sender".

Differences from evaluate.py, and why:
  * No random / unseen_wording / unseen_sender folds. evaluate.py retrains its small model on every
    fold; the BERT checkpoints are already trained (on sms_v2's corpus, not on this dataset), so every
    SMS here is unseen and each block is a fixed subset of the data instead:
        all            every SMS
        fictional      the generated fictional-sender messages (provenance = fictional)
        real_formats   the real bank / wallet formats (provenance = verified or approximate),
                       the same test set as evaluate.py's real_formats split
  * The model only outputs type, amount, currency and merchant (+ direction). fee, balance_after,
    channel, datetime and account_last4 are printed as "-" and full_record_exact uses the 4 predicted
    fields only.
Writes eval_report_results.json and errors_<block>.json (up to 15 examples per field) next to this file.
"""
import argparse
import csv
import json
import os
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
EVAL_DIR = os.path.join(HERE, "..", "sms_eval_final")
DEFAULT_DATA = os.path.join(EVAL_DIR, "sms_dataset_2200.jsonl")
DEFAULT_MANIFEST = os.path.join(EVAL_DIR, "manifest_2200.csv")
DEFAULT_RESULTS = os.path.join(HERE, "eval_2200_results.json")

ALL_FIELDS = ["type", "amount", "currency", "fee", "balance_after", "merchant", "channel", "datetime",
              "account_last4"]
PREDICTED = ["type", "amount", "currency", "merchant"]          # what the model outputs


def eq(field, a, b):
    if field == "amount" and a is not None and b is not None:
        return abs(float(a) - float(b)) < 0.005
    return a == b


def score(pairs):
    """pairs = [(row, pred)] -> (metrics, errors); same definitions as evaluate.score."""
    tp = fp = fn = tn = 0
    fc, ft, full, errors = Counter(), Counter(), 0, defaultdict(list)
    for r, p in pairs:
        g = r["expected"]
        gt, pt = g["is_transaction"], p["is_transaction"]
        tp += gt and pt
        fp += (not gt) and pt
        fn += gt and not pt
        tn += (not gt) and not pt
        if gt and pt:
            ok_all = True
            for f in PREDICTED:
                ft[f] += 1
                if eq(f, g[f], p[f]):
                    fc[f] += 1
                else:
                    ok_all = False
                    errors[f].append((r, g[f], p[f]))
            full += ok_all
        elif gt != pt:
            errors["is_transaction"].append((r, gt, pt))
    prec = tp / max(tp + fp, 1)
    rec = tp / max(tp + fn, 1)
    res = {"n": len(pairs), "tx_precision": prec, "tx_recall": rec,
           "tx_f1": 2 * prec * rec / max(prec + rec, 1e-9),
           "non_tx_rejected": tn / (tn + fp) if tn + fp else None,
           "full_record_exact": full / max(tp + fn, 1)}
    res.update({f: (fc[f] / max(ft[f], 1) if f in PREDICTED else None) for f in ALL_FIELDS})
    return res, errors


def fmt(v):
    return "     -" if v is None else "%6.3f" % v


def f2(v):
    return "   -" if v is None else "%.2f" % v


def breakdown(pairs, key_fn):
    groups = defaultdict(list)
    for r, p in pairs:
        groups[key_fn(r)].append((r, p))
    return {k: score(v)[0] for k, v in sorted(groups.items(), key=lambda kv: kv[0].casefold())}


def run_models(data):
    sys.path.insert(0, HERE)
    from test_sms import load_models, predict
    models = load_models()
    out = []
    for i, r in enumerate(data, 1):
        out.append({"id": r["id"], "sender": r["sender"], "sms": r["sms"], "expected": r["expected"],
                    "pred": predict(models, r["sms"])})
        if i % 100 == 0 or i == len(data):
            print(f"  {i}/{len(data)}", file=sys.stderr)
    return out


def main():
    ap = argparse.ArgumentParser(description="evaluate.py-style report for the AraBERT -> MARBERT pipeline")
    ap.add_argument("--results", default=DEFAULT_RESULTS, help="saved predictions (from eval_dataset.py)")
    ap.add_argument("--data", default=DEFAULT_DATA, help="dataset, used with --run")
    ap.add_argument("--manifest", default=DEFAULT_MANIFEST, help="CSV with id, template_id, provenance")
    ap.add_argument("--run", action="store_true", help="run the models now instead of reading --results")
    ap.add_argument("--out-dir", default=HERE)
    a = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    if a.run:
        with open(a.data, encoding="utf-8") as f:
            rows = run_models([json.loads(line) for line in f if line.strip()])
    else:
        if not os.path.exists(a.results):
            sys.exit(f"{a.results} not found: run eval_dataset.py first, or use --run")
        with open(a.results, encoding="utf-8") as f:
            rows = json.load(f)["predictions"]
    with open(a.manifest, encoding="utf-8-sig") as f:
        man = {int(r["id"]): r for r in csv.DictReader(f)}

    def prov(r):
        return (man.get(int(r["id"])) or {}).get("provenance") or "fictional"

    pairs_all = [(r, r["pred"]) for r in rows]
    blocks = [("all", pairs_all),
              ("fictional", [(r, p) for r, p in pairs_all if prov(r) == "fictional"]),
              ("real_formats", [(r, p) for r, p in pairs_all if prov(r) != "fictional"])]

    out = {}
    for name, pairs in blocks:
        if not pairs:
            continue
        res, errs = score(pairs)
        out[name] = res
        out[name + "_by_provenance"] = breakdown(pairs, prov)
        out[name + "_by_sender"] = breakdown(pairs, lambda r: r["sender"])
        print(f"\n=== {name}  (n={res['n']})")
        for k, v in res.items():
            if k != "n":
                print(f"  {k:18s} {fmt(v)}")
        print("  by provenance:   " + "  ".join(f"{p}: full={r['full_record_exact']:.2f} tx_f1={r['tx_f1']:.2f}"
                                             for p, r in out[name + "_by_provenance"].items()))
        print("  by sender:")
        for s, rs in out[name + "_by_sender"].items():
            print(f"    [{s:12s}] n={rs['n']:4d} tx_f1={rs['tx_f1']:.2f} rejected={fmt(rs['non_tx_rejected'])} "
                  f"amount={f2(rs['amount'])} type={f2(rs['type'])} merchant={f2(rs['merchant'])} "
                  f"datetime={f2(rs['datetime'])} full={rs['full_record_exact']:.2f}")
        with open(os.path.join(a.out_dir, f"errors_{name}.json"), "w", encoding="utf-8") as f:
            json.dump({fld: [{"id": r["id"], "sender": r["sender"],
                              "template_id": (man.get(int(r["id"])) or {}).get("template_id"),
                              "gold": g, "pred": p, "sms": r["sms"]} for r, g, p in v[:15]]
                       for fld, v in errs.items()}, f, ensure_ascii=False, indent=1, default=str)
    print("\n(fee, balance_after, channel, datetime, account_last4 are not output by the model: '-';"
          " full_record_exact = type + amount + currency + merchant)")
    with open(os.path.join(a.out_dir, "eval_report_results.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)


if __name__ == "__main__":
    main()
