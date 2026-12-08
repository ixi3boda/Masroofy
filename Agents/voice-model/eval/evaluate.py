"""Evaluate the pipeline on the labeled dataset and write a Markdown report.

Examples:
    python eval/evaluate.py --extractor rules
    python eval/evaluate.py --compare                 # rules vs hybrid
    python eval/evaluate.py --dataset eval/dataset/recognizer_style/phrases.jsonl   # as the phone recognizer writes

Outputs (in results/<timestamp>/):
    report.md        tables + environment + which column answers which proposal question
    predictions.csv  one row per example (expected vs predicted for every field)
    errors.csv       only wrong fields, with the text

The phone's speech recognizer turns speech into text on the device, so the service only sees text:
this measures extraction, fully offline, in seconds. `eval/recognizer_style.py` writes the datasets
the way the recognizer does (brands in Arabic letters, Arabic-Indic digits).
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import platform
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from eval.metrics import (  # noqa: E402
    EVAL_FIELDS,
    KEY_FIELDS,
    aggregate,
    latency_stats,
    score_record,
)
from voice_expense.config import get_settings  # noqa: E402
from voice_expense.pipeline import process_text  # noqa: E402

DEFAULT_DATASET = ROOT / "eval" / "dataset" / "phrases.jsonl"


def _setup_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except Exception:
            pass


def load_dataset(path: Path) -> list[dict[str, Any]]:
    rows = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def _pred_dict(draft: Any) -> dict[str, Any]:
    return {
        "transaction_type": draft.transaction_type,
        "amount": float(draft.amount) if draft.amount is not None else None,
        "currency": draft.currency,
        "merchant": draft.merchant,
        "category": draft.category,
        "date": draft.date.isoformat(),
        "time": draft.time,
        "payment_method": draft.payment_method,
    }


def run_once(examples: list[dict[str, Any]], extractor: str) -> dict[str, Any]:
    """Run one configuration. Returns records + timing lists."""
    if not examples:
        return {"records": [], "rows": [], "lat": {}}

    # Warm-up (excluded from statistics): fills caches.
    process_text(examples[0]["text"], now=examples[0]["reference_time"], extractor=extractor)

    records, rows = [], []
    lat: dict[str, list[float]] = {"extract_ms": [], "total_ms": []}
    for i, ex in enumerate(examples, 1):
        d = process_text(ex["text"], now=ex["reference_time"], extractor=extractor)
        pred = _pred_dict(d)
        correct = score_record(ex["expected"], pred, ex.get("tags", []))
        records.append({"id": ex["id"], "lang_group": ex["lang_group"], "difficulty": ex["difficulty"],
                        "correct": correct, "needs_review": d.needs_review,
                        "expected": ex["expected"], "predicted": pred})
        lat["extract_ms"].append(d.timings_ms.extract)
        lat["total_ms"].append(d.timings_ms.total)
        row = {"id": ex["id"], "lang_group": ex["lang_group"], "difficulty": ex["difficulty"],
               "text": ex["text"], "method": d.extraction_method,
               "needs_review": "|".join(d.needs_review), "total_ms": d.timings_ms.total}
        for f in EVAL_FIELDS:
            row[f"exp_{f}"] = ex["expected"].get(f)
            row[f"pred_{f}"] = pred.get(f)
            row[f"ok_{f}"] = int(correct[f])
        rows.append(row)
        if i % 25 == 0:
            print(f"  {i}/{len(examples)} done")
    return {"records": records, "rows": rows, "lat": {k: latency_stats(v) for k, v in lat.items()}}


def _na(v: Any) -> Any:
    """Show NaN (e.g. recall when nothing was wrong) as n/a."""
    return "n/a" if isinstance(v, float) and v != v else v


def _table(title: str, data: dict[str, dict[str, float]], cols: list[str]) -> str:
    lines = [f"**{title}**", "", "| group | " + " | ".join(cols) + " |", "|---|" + "---|" * len(cols)]
    for g, vals in data.items():
        lines.append(f"| {g} | " + " | ".join(f"{vals.get(c, float('nan')):.1f}" for c in cols) + " |")
    return "\n".join(lines) + "\n"


def _prf_section(agg: dict[str, Any]) -> list[str]:
    """Markdown tables: per-field precision/recall/F1, per-language F1, category report."""
    if "slot_prf" not in agg:
        return []
    md = ["**Precision / Recall / F1 per field (%)** — slot-filling scoring: a wrong value counts as a false "
          "positive AND a false negative; an empty prediction where a value was expected is a false negative.\n",
          "| field | accuracy | 95% CI | precision | recall | F1 | TP | FP | FN | TN |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for f, v in agg["slot_prf"].items():
        name = "**micro (all fields)**" if f == "micro" else f
        lo, hi = v.get("accuracy_ci", (float("nan"), float("nan")))
        md.append(f"| {name} | {_na(v['accuracy'])} | {_na(lo)}–{_na(hi)} | {_na(v['precision'])} | {_na(v['recall'])} | {_na(v['f1'])} | "
                  f"{v['tp']} | {v['fp']} | {v['fn']} | {v['tn']} |")
    md.append("")
    fields = ["amount", "merchant", "date", "category", "currency", "time", "payment_method"]
    md.append("**F1 by language group (%)**\n")
    md.append("| group | " + " | ".join(fields) + " | micro |")
    md.append("|---|" + "---|" * (len(fields) + 1))
    for g, prf in agg["slot_prf_by_lang"].items():
        md.append(f"| {g} | " + " | ".join(str(_na(prf[f]["f1"])) for f in fields) + f" | {_na(prf['micro']['f1'])} |")
    md.append("")
    for title, key in (("Category", "category_report"), ("Transaction type", "transaction_type_report"),
                       ("Payment method", "payment_report")):
        rep = agg[key]
        md.append(f"**{title} classification report (%)** — accuracy {rep['accuracy']}, "
                  f"macro F1 {_na(rep['macro']['f1'])}, weighted F1 {_na(rep['weighted']['f1'])}\n")
        md.append("| class | precision | recall | F1 | support |\n|---|---|---|---|---|")
        for c, v in rep["per_class"].items():
            md.append(f"| {c} | {_na(v['precision'])} | {_na(v['recall'])} | {_na(v['f1'])} | {v['support']} |")
        md.append(f"| *macro avg* | {_na(rep['macro']['precision'])} | {_na(rep['macro']['recall'])} | "
                  f"{_na(rep['macro']['f1'])} | |")
        md.append(f"| *weighted avg* | {_na(rep['weighted']['precision'])} | {_na(rep['weighted']['recall'])} | "
                  f"{_na(rep['weighted']['f1'])} | |\n")
    md.append("The category confusion matrix is in `confusion_category.csv` (rows = expected, columns = predicted).\n")
    return md


def write_confusion(out_dir: Path, agg: dict[str, Any], suffix: str = "") -> None:
    rep = agg.get("category_report")
    if not rep:
        return
    labels = rep["labels"]
    with open(out_dir / f"confusion_category{suffix}.csv", "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["expected \\ predicted"] + labels)
        for t in labels:
            w.writerow([t] + [rep["confusion"][t][p] for p in labels])


def environment(settings: Any, extractor: str, dataset: str) -> dict[str, str]:
    return {
        "date": datetime.now().isoformat(timespec="seconds"),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "cpu": f"{platform.processor() or platform.machine()} ({os.cpu_count()} logical cores)",
        "dataset": dataset,
        "extractor": extractor,
        "llm_provider": settings.llm_provider,
        "llm_model": settings.effective_llm_model or "n/a",
    }


def write_report(out_dir: Path, runs: dict[str, dict[str, Any]], env: dict[str, str]) -> str:
    md: list[str] = ["# Voice expense pipeline — evaluation report", ""]
    md.append("## Environment\n")
    md.append("| key | value |\n|---|---|")
    md.extend(f"| {k} | {v} |" for k, v in env.items())
    md.append("")
    md.append("## How to read this report (mapping to the project proposal)\n")
    md.append("- **\"Whether amount, date and merchant are captured correctly\"** → the `amount`, `date` and "
              "`merchant` columns of *Per-field accuracy* (by language group), plus *Full-record exact match*.")
    md.append("- **\"How often a user needs to correct a field\"** → *Estimated correction rate*: average number of "
              "fields per transaction that are wrong (= the user would edit them) and % of transactions needing at "
              "least one edit. Real-usage numbers come from `GET /v1/expenses/stats` after people use the app.")
    md.append("- **\"How long processing takes\"** → *Latency* (mean / p50 / p95 in ms; the first item is a warm-up "
              "and is excluded). Speech-to-text runs on the phone and is not included.")
    md.append("")
    names = list(runs)
    for name, run in runs.items():
        agg = run["agg"]
        md.append(f"## Results: {name}  (n = {agg['n']})\n")
        md.append(_table("Per-field accuracy (%) — all", {"all": agg["field_accuracy"]}, EVAL_FIELDS))
        md.append(_table("Per-field accuracy (%) — by language group", agg["by_lang"], EVAL_FIELDS))
        md.append(_table("Per-field accuracy (%) — by difficulty", agg["by_difficulty"], EVAL_FIELDS))
        md.append(f"**Full-record exact match** ({', '.join(KEY_FIELDS)} all correct): **{agg['exact_match']}%** — "
                  + ", ".join(f"{g}: {v}%" for g, v in agg["exact_match_by_lang"].items()) + "\n")
        md.append("**Estimated correction rate**\n")
        md.append("| group | avg fields to fix per transaction | % transactions needing ≥1 fix |\n|---|---|---|")
        md.append(f"| all | {agg['correction']['avg_fields_to_fix']} | {agg['correction']['pct_needing_fix']} |")
        for g, c in agg["correction_by_lang"].items():
            md.append(f"| {g} | {c['avg_fields_to_fix']} | {c['pct_needing_fix']} |")
        md.append("")
        rc = agg["review_counts"]
        md.append(f"**needs_review quality**: precision {_na(agg['review_precision'])}% (flagged fields that were really "
                  f"wrong), recall {_na(agg['review_recall'])}% (wrong fields that were flagged), "
                  f"F1 {_na(agg['review_f1'])}%. "
                  f"Counts: {rc['flagged']} flagged, {rc['wrong']} wrong, {rc['flagged_and_wrong']} both.\n")
        md.extend(_prf_section(agg))
        md.append("**Latency (ms)**\n")
        md.append("| stage | mean | p50 | p95 | n |\n|---|---|---|---|---|")
        for k, v in run["lat"].items():
            if v.get("n"):
                md.append(f"| {k} | {v['mean']} | {v['p50']} | {v['p95']} | {v['n']} |")
        md.append("")
    if len(names) == 2:
        a, b = runs[names[0]]["agg"], runs[names[1]]["agg"]
        md.append(f"## Side by side: {names[0]} vs {names[1]}\n")
        md.append(f"| field | {names[0]} | {names[1]} | Δ |\n|---|---|---|---|")
        for f in EVAL_FIELDS:
            x, y = a["field_accuracy"][f], b["field_accuracy"][f]
            md.append(f"| {f} | {x} | {y} | {y - x:+.1f} |")
        md.append(f"| exact match | {a['exact_match']} | {b['exact_match']} | {b['exact_match'] - a['exact_match']:+.1f} |")
        md.append(f"| avg fields to fix | {a['correction']['avg_fields_to_fix']} | {b['correction']['avg_fields_to_fix']} | |")
        md.append("")
    md.append("## Notes\n")
    md.append("- Run `python eval/recognizer_style.py` and evaluate `eval/dataset/recognizer_style/*.jsonl` to score "
              "the text the way the phone's speech recognizer writes it.")
    md.append("- Time is counted correct within ±60 min when the phrase used a time-of-day word (الصبح → 09:00).")
    md.append("- The main dataset (phrases.jsonl) was written together with the rules, so accuracy on it is an "
              "upper bound. `eval/dataset/challenge_unseen.jsonl` holds 30 phrasings written afterwards and never used "
              "for tuning: run `python eval/evaluate.py --dataset eval/dataset/challenge_unseen.jsonl` for a "
              "more honest generalization check, and add your team's own phrases.")
    text = "\n".join(md) + "\n"
    (out_dir / "report.md").write_text(text, encoding="utf-8")
    return text


def write_csvs(out_dir: Path, rows: list[dict[str, Any]], suffix: str = "") -> None:
    if not rows:
        return
    with open(out_dir / f"predictions{suffix}.csv", "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    with open(out_dir / f"errors{suffix}.csv", "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "lang_group", "difficulty", "field", "expected", "predicted", "text", "needs_review"])
        for r in rows:
            for f in EVAL_FIELDS:
                if not r[f"ok_{f}"]:
                    w.writerow([r["id"], r["lang_group"], r["difficulty"], f, r[f"exp_{f}"], r[f"pred_{f}"],
                                r["text"], r["needs_review"]])


def main(argv: Optional[list[str]] = None) -> int:
    _setup_console()
    ap = argparse.ArgumentParser(description="Evaluate the voice expense pipeline")
    ap.add_argument("--dataset", default=str(DEFAULT_DATASET))
    ap.add_argument("--extractor", choices=["rules", "llm", "hybrid"], default="rules")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--compare", action="store_true", help="rules vs hybrid")
    ap.add_argument("--out", default=str(ROOT / "results"))
    args = ap.parse_args(argv)

    settings = get_settings()
    examples = load_dataset(Path(args.dataset))
    if args.limit:
        examples = examples[: args.limit]
    configs = [("rules", "rules"), ("hybrid", "hybrid")] if args.compare else [(args.extractor, args.extractor)]

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir = Path(args.out) / stamp
    out_dir.mkdir(parents=True, exist_ok=True)
    runs: dict[str, dict[str, Any]] = {}
    t0 = time.perf_counter()
    for idx, (name, extractor) in enumerate(configs):
        print(f"Running [{name}] on {len(examples)} examples ...")
        run = run_once(examples, extractor)
        if not run["records"]:
            print("No examples were evaluated (the dataset is empty).")
            return 1
        run["agg"] = aggregate(run["records"])
        runs[name] = run
        write_confusion(out_dir, run["agg"], "" if idx == 0 else f"_{idx}")
        write_csvs(out_dir, run["rows"], "" if idx == 0 else f"_{name.replace('=', '-').replace(' ', '').replace('/', '_')}")
    env = environment(settings, args.extractor, Path(args.dataset).name)
    write_report(out_dir, runs, env)

    # Console summary
    for name, run in runs.items():
        agg = run["agg"]
        print(f"\n=== {name} (n={agg['n']}) ===")
        print("field accuracy %: " + ", ".join(f"{f}={agg['field_accuracy'][f]}" for f in EVAL_FIELDS))
        for g, vals in agg["by_lang"].items():
            print(f"  {g:7s}: " + ", ".join(f"{f}={vals[f]}" for f in ("amount", "merchant", "category", "date")))
        print(f"exact match: {agg['exact_match']}% | avg fields to fix: {agg['correction']['avg_fields_to_fix']} | "
              f"needing a fix: {agg['correction']['pct_needing_fix']}%")
        print(f"needs_review precision/recall/F1: {_na(agg['review_precision'])}% / {_na(agg['review_recall'])}% / "
              f"{_na(agg['review_f1'])}%")
        print("precision / recall / F1 per field (%):")
        for f, v in agg["slot_prf"].items():
            print(f"  {f:16s} P={_na(v['precision'])}  R={_na(v['recall'])}  F1={_na(v['f1'])}  "
                  f"(TP={v['tp']} FP={v['fp']} FN={v['fn']})")
        rep = agg["category_report"]
        print(f"category: accuracy {rep['accuracy']}%, macro F1 {_na(rep['macro']['f1'])}%, "
              f"weighted F1 {_na(rep['weighted']['f1'])}%")
        lt = run["lat"]["total_ms"]
        print(f"latency total ms: mean {lt['mean']} p50 {lt['p50']} p95 {lt['p95']}")
    print(f"\nReport written to {out_dir / 'report.md'}  ({time.perf_counter() - t0:.1f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
