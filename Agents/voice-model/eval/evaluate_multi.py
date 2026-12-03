"""Evaluate recordings that hold several expenses ("200 at Carrefour and 50 for Uber").

evaluate.py scores only the first expense of each draft. This script checks the whole `items` list:

    * count correct   - the number of expenses found equals the number said
    * all items exact - count correct AND every item has the right amount, currency, merchant, category, date
    * field accuracy  - per field, over every EXPECTED item (a missing item counts as wrong)

Items are compared in order (the order they were said).

Examples:
    python eval/evaluate_multi.py --mode text
    python eval/generate_audio.py --dataset eval/dataset/multi_expense.jsonl --out eval/audio/multi_expense
    python eval/evaluate_multi.py --mode audio --manifest eval/audio/multi_expense/manifest.csv
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from eval.metrics import compare_field  # noqa: E402
from voice_expense.pipeline import process_audio, process_text  # noqa: E402

DEFAULT_DATASET = ROOT / "eval" / "dataset" / "multi_expense.jsonl"
FIELDS = ["amount", "currency", "merchant", "category", "date"]


def _pred(item: Any) -> dict[str, Any]:
    return {
        "amount": float(item.amount) if item.amount is not None else None,
        "currency": item.currency,
        "merchant": item.merchant,
        "category": item.category,
        "date": item.date.isoformat(),
    }


def score(examples: list[dict[str, Any]], drafts: dict[str, Any]) -> dict[str, Any]:
    n = count_ok = exact = 0
    field_ok = {f: 0 for f in FIELDS}
    expected_items = 0
    by_lang: dict[str, list[int]] = {}
    rows = []
    for ex in examples:
        d = drafts.get(ex["id"])
        if d is None:
            continue
        n += 1
        exp = ex["expected_items"]
        got = [_pred(i) for i in (d.items or [d])]
        c_ok = len(got) == len(exp)
        count_ok += c_ok
        all_ok = c_ok
        wrong = []
        for k, e in enumerate(exp):
            expected_items += 1
            p = got[k] if k < len(got) else {}
            for f in FIELDS:
                ok = k < len(got) and compare_field(f, e.get(f), p.get(f))
                field_ok[f] += ok
                if not ok:
                    all_ok = False
                    wrong.append(f"#{k + 1} {f}: expected {e.get(f)!r}, got {p.get(f)!r}")
        exact += all_ok
        g = by_lang.setdefault(ex["lang_group"], [0, 0])
        g[0] += all_ok
        g[1] += 1
        rows.append({"id": ex["id"], "lang_group": ex["lang_group"], "expected_count": len(exp),
                     "found_count": len(got), "all_exact": int(all_ok), "text": ex["text"],
                     "transcript": d.transcript, "errors": "; ".join(wrong)})
    pct = lambda a, b: round(100.0 * a / b, 1) if b else float("nan")  # noqa: E731
    return {
        "n": n,
        "count_correct": pct(count_ok, n),
        "all_items_exact": pct(exact, n),
        "field_accuracy": {f: pct(v, expected_items) for f, v in field_ok.items()},
        "exact_by_lang": {g: pct(a, b) for g, (a, b) in by_lang.items()},
        "rows": rows,
    }


def main(argv: Optional[list[str]] = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except Exception:
            pass
    ap = argparse.ArgumentParser(description="Evaluate several expenses per recording")
    ap.add_argument("--mode", choices=["text", "audio"], default="text")
    ap.add_argument("--dataset", default=str(DEFAULT_DATASET))
    ap.add_argument("--manifest", help="CSV with id,path (audio mode)")
    ap.add_argument("--extractor", choices=["rules", "llm", "hybrid"], default="rules")
    ap.add_argument("--asr-language", choices=["ar_en", "ar", "en", "auto"], default=None)
    ap.add_argument("--errors-csv", help="write one row per recording with the wrong fields")
    args = ap.parse_args(argv)

    examples = [json.loads(line) for line in open(args.dataset, encoding="utf-8") if line.strip()]
    drafts: dict[str, Any] = {}
    if args.mode == "text":
        for ex in examples:
            drafts[ex["id"]] = process_text(ex["text"], now=ex["reference_time"], extractor=args.extractor)
    else:
        if not args.manifest or not Path(args.manifest).is_file():
            print(f"Manifest not found: {args.manifest}")
            return 1
        by_id = {e["id"]: e for e in examples}
        with open(args.manifest, encoding="utf-8-sig", newline="") as fh:
            for row in csv.DictReader(fh):
                ex = by_id.get(row.get("id", ""))
                if ex is None:
                    continue
                p = row["path"] if os.path.isabs(row["path"]) else str(ROOT / row["path"])
                drafts[ex["id"]] = process_audio(p, now=ex["reference_time"], language=args.asr_language,
                                                 extractor=args.extractor)
    res = score(examples, drafts)
    print(f"n={res['n']}  count correct: {res['count_correct']}%  all items exact: {res['all_items_exact']}%")
    print("field accuracy over expected items %: "
          + ", ".join(f"{f}={v}" for f, v in res["field_accuracy"].items()))
    print("all items exact by language %: " + ", ".join(f"{g}={v}" for g, v in res["exact_by_lang"].items()))
    for r in res["rows"]:
        if not r["all_exact"]:
            print(f"  {r['id']} found {r['found_count']}/{r['expected_count']} | {r['errors'] or 'count wrong'}"
                  f" | heard: {r['transcript']}")
    if args.errors_csv:
        with open(args.errors_csv, "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(res["rows"][0].keys()))
            w.writeheader()
            w.writerows(res["rows"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
