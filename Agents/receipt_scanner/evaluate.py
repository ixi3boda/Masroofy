"""Evaluate accuracy, consistency and speed of the receipt pipeline.

    python evaluate.py --n 30
    python evaluate.py --n 30 --engine tesseract
    python evaluate.py --n 30 --compare-engines
    python evaluate.py --real-dir samples/real --labels samples/real/labels.csv

Outputs (default folder outputs/eval/):
    per_receipt.csv   every prediction next to its ground truth
    summary.json      all metrics, overall / per language / per noise level
    report.md         tables ready to paste into the graduation report

Results produced by the "sidecar" engine use the true text instead of OCR.
They test the parsing logic only and are NOT an OCR accuracy measurement;
the report says so explicitly.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import platform
import shutil
import sys
from pathlib import Path
from typing import Any, Optional

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

from receipt_pipeline import PipelineConfig, ReceiptPipeline, __version__  # noqa: E402
from receipt_pipeline.metrics import make_record, summarize_groups  # noqa: E402
from receipt_pipeline.ocr.registry import REAL_ENGINES, list_engines  # noqa: E402
from synthetic.generator import arabic_available, generate_dataset  # noqa: E402

SIDECAR_NOTE = (
    "**Note:** these results were produced with the *sidecar* engine, which reads the true text "
    "saved next to each synthetic image instead of running OCR. They measure the parsing logic "
    "only and are **not an OCR accuracy measurement**."
)


def ensure_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except Exception:
            pass


def _parse_items_column(value: Optional[str]) -> Optional[list[dict[str, Any]]]:
    """Optional "items" column: a JSON list of {name, quantity, unit_price, line_total}."""
    if not value or not value.strip():
        return None
    try:
        items = json.loads(value)
    except ValueError:
        print(f"  WARNING: could not read the items column (must be JSON): {value[:60]}...")
        return None
    return items if isinstance(items, list) else None


def load_real_labels(real_dir: Path, labels_csv: Path) -> list[tuple[Path, dict[str, Any]]]:
    """Read ``filename,language,merchant,date,total,currency,category,notes[,items]`` rows."""
    samples = []
    with labels_csv.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            filename = (row.get("filename") or "").strip()
            if not filename:
                continue
            image_path = real_dir / filename
            if not image_path.exists():
                print(f"  WARNING: labelled file not found, skipped: {image_path}")
                continue
            total_text = (row.get("total") or "").strip()
            truth = {
                "id": Path(filename).stem,
                "language": (row.get("language") or "unknown").strip(),
                "noise": "real",
                "merchant": (row.get("merchant") or "").strip() or None,
                # Optional "merchant_aliases" column: other printed names, separated by "|".
                "merchant_aliases": [a.strip() for a in (row.get("merchant_aliases") or "").split("|") if a.strip()],
                "date": (row.get("date") or "").strip() or None,
                "total": float(total_text) if total_text else None,
                "currency": (row.get("currency") or "EGP").strip().strip("?") or "EGP",
                # "?" after the code (e.g. "MYR?") = not scored (public datasets).
                "currency_unlabeled": (row.get("currency") or "").strip().endswith("?"),
                "category": (row.get("category") or "").strip() or None,
                "items": _parse_items_column(row.get("items")),
            }
            samples.append((image_path, truth))
    return samples


def run_engine(engine: str, samples: list[tuple[Path, dict[str, Any]]], seed_label: str) -> list[dict[str, Any]]:
    """Scan every sample with one engine and return evaluation records."""
    config = PipelineConfig.from_env(engine=engine, check_duplicates=False)
    pipeline = ReceiptPipeline(config)
    records = []
    for index, (image_path, truth) in enumerate(samples, start=1):
        result = pipeline.scan(image_path, image_id=truth.get("id"))
        source = "real" if truth.get("noise") == "real" else "synthetic"
        record = make_record(result, truth, source)
        records.append(record)
        mark = "".join("✓" if record[f"{f}_ok"] else "✗" for f in ("merchant", "date", "total"))
        print(f"  [{engine}] {index:3d}/{len(samples)} {record['id']:22s} M/D/T {mark}  {record['ms_total']} ms")
    return records


def pct(value: Optional[float]) -> str:
    return "n/a" if value is None else f"{100 * value:.1f}%"


def summary_table(groups: dict[str, dict[str, Any]], title: str) -> list[str]:
    lines = [f"### {title}", "",
             "| Group | n | Merchant | Date | Total | Currency | Category | Field-correction rate | Review precision | Review recall | Items F1 |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    for name, s in groups.items():
        if not s.get("n"):
            continue
        lines.append(
            f"| {name} | {s['n']} | {pct(s['merchant_accuracy'])} | {pct(s['date_accuracy'])} | {pct(s['total_accuracy'])} | "
            f"{pct(s['currency_accuracy'])} | {pct(s['category_accuracy'])} | {pct(s['field_correction_rate'])} | "
            f"{pct(s['review_precision'])} | {pct(s['review_recall'])} | {pct(s['items_f1'])} |"
        )
    return lines + [""]


def timing_table(summary: dict[str, Any]) -> list[str]:
    lines = ["| Stage | Mean ms | Median ms | p90 ms | Max ms |", "|---|---|---|---|---|"]
    for stage, stats in summary["timing_ms"].items():
        lines.append(f"| {stage} | {stats['mean']} | {stats['median']} | {stats['p90']} | {stats['max']} |")
    return lines + [""]


def per_language_timing(groups: dict[str, dict[str, Any]]) -> list[str]:
    lines = ["| Language | n | Mean total ms | Median | p90 | Max |", "|---|---|---|---|---|---|"]
    for name, s in groups.items():
        if s.get("n"):
            t = s["timing_ms"]["total"]
            lines.append(f"| {name} | {s['n']} | {t['mean']} | {t['median']} | {t['p90']} | {t['max']} |")
    return lines + [""]


def machine_info() -> dict[str, str]:
    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "processor": platform.processor() or platform.machine(),
        "cpu_count": str(os.cpu_count()),
    }


def write_report(out_dir: Path, results: dict[str, dict[str, Any]], args: argparse.Namespace, dataset_note: str) -> Path:
    info = machine_info()
    lines = [
        "# Receipt pipeline evaluation report",
        "",
        f"- Date: {dt.datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"- Pipeline version: {__version__}",
        f"- Engine(s): {', '.join(results)}",
        f"- Machine: {info['platform']}, CPU: {info['processor']} ({info['cpu_count']} cores), Python {info['python']}",
        f"- Dataset: {dataset_note}",
        "",
        "Metric definitions: *Merchant* is correct when the normalized similarity to the true name is at least 0.80; "
        "*Date* must match exactly; *Total* must be within 0.01. *Field-correction rate* is the share of the five "
        "header fields (merchant, date, total, currency, category) that are wrong or missing, i.e. what the user would "
        "have to correct. *Review precision/recall* measure whether `needs_review` fires on fields that are actually "
        "wrong. *Items F1* matches item names (similarity ≥ 0.75) and line totals (±0.01).",
        "",
    ]
    for engine, groups in results.items():
        lines.append(f"## Engine: `{engine}`")
        lines.append("")
        if engine == "sidecar":
            lines += [SIDECAR_NOTE, ""]
        overall = groups["overall"]
        lines += summary_table({"overall": overall, **{f"lang={k}": v for k, v in groups["by_language"].items()}},
                               "Accuracy by language")
        lines += summary_table({f"noise={k}": v for k, v in groups["by_noise"].items()}, "Accuracy by noise level")
        lines += ["### Scan time per language", ""] + per_language_timing(groups["by_language"])
        lines += ["### Time per stage (all receipts)", ""] + timing_table(overall)
        lines += [
            "### Other statistics", "",
            f"- Status distribution: {overall['status']}",
            f"- Consistency distribution: {overall['consistency']}",
            f"- Receipts needing review: {pct(overall['review_required_rate'])}",
            f"- Language detection accuracy: {pct(overall['language_detection_accuracy'])}",
            "",
        ]
    if len(results) > 1:
        lines += ["## Engine comparison", "",
                  "| Engine | n | Merchant | Date | Total | Field-correction rate | Mean ms |", "|---|---|---|---|---|---|---|"]
        for engine, groups in results.items():
            o = groups["overall"]
            note = " (parsing only)" if engine == "sidecar" else ""
            lines.append(f"| {engine}{note} | {o['n']} | {pct(o['merchant_accuracy'])} | {pct(o['date_accuracy'])} | "
                         f"{pct(o['total_accuracy'])} | {pct(o['field_correction_rate'])} | {o['timing_ms']['total']['mean']} |")
        lines.append("")
    lines += [
        "## Caveats", "",
        "- Synthetic receipts are rendered from fonts, so they are cleaner and more regular than real photos even at "
        "the 'heavy' noise level in some ways (perfect layout, known fonts), and harsher in others. Always also "
        "report results on real labelled receipts (`--real-dir`).",
        "- The sample is small; treat differences of a few percentage points as noise.",
        "",
    ]
    path = out_dir / "report.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def main() -> int:
    ensure_utf8()
    parser = argparse.ArgumentParser(description="Evaluate the receipt pipeline")
    parser.add_argument("--n", type=int, default=30, help="Number of synthetic receipts (0 for none)")
    parser.add_argument("--engine", default="auto", help="auto | tesseract | easyocr | paddleocr | sidecar")
    parser.add_argument("--real-dir", default=None, help="Folder with real receipt photos")
    parser.add_argument("--labels", default=None, help="CSV with labels for the real receipts")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", default=str(PROJECT_ROOT / "outputs" / "eval"))
    parser.add_argument("--compare-engines", action="store_true", help="Run every available engine on the same data")
    args = parser.parse_args()

    out_dir = Path(args.out)
    data_dir = out_dir / "data"
    if data_dir.exists():
        shutil.rmtree(data_dir)  # always evaluate on a fresh, reproducible dataset
    data_dir.mkdir(parents=True, exist_ok=True)

    samples: list[tuple[Path, dict[str, Any]]] = []
    notes = []
    if args.n > 0:
        print(f"Generating {args.n} synthetic receipts (seed {args.seed}) in {data_dir} ...")
        if not arabic_available():
            print("  Arabic rendering unavailable: generating English receipts only.")
        for receipt in generate_dataset(data_dir, args.n, seed=args.seed):
            samples.append((receipt.image_path, receipt.truth))
        notes.append(f"{args.n} synthetic receipts (seed {args.seed}, balanced over language x noise)")
    if args.real_dir:
        real_dir = Path(args.real_dir)
        labels = Path(args.labels) if args.labels else real_dir / "labels.csv"
        if labels.exists():
            real = load_real_labels(real_dir, labels)
            samples.extend(real)
            notes.append(f"{len(real)} real labelled receipts from {real_dir}")
        else:
            print(f"  WARNING: labels file not found: {labels}")
    if not samples:
        print("Nothing to evaluate (use --n > 0 or --real-dir).")
        return 1

    config = PipelineConfig.from_env()
    if args.compare_engines:
        engines = [s.name for s in list_engines(config) if s.available]
    else:
        engines = [args.engine]

    results: dict[str, dict[str, Any]] = {}
    all_records: list[dict[str, Any]] = []
    for engine in engines:
        records = run_engine(engine, samples, str(args.seed))
        actual = {r["engine"] for r in records}
        label = engine if engine != "auto" else "+".join(sorted(actual))
        results[label] = summarize_groups(records)
        all_records.extend(records)

    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / "per_receipt.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(all_records[0].keys()))
        writer.writeheader()
        writer.writerows(all_records)
    summary = {
        "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "pipeline_version": __version__,
        "machine": machine_info(),
        "dataset": notes,
        "sidecar_used": any(name == "sidecar" or "sidecar" in name.split("+") for name in results),
        "results": results,
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    report = write_report(out_dir, results, args, "; ".join(notes))

    print("\n== Summary ==")
    for engine, groups in results.items():
        o = groups["overall"]
        note = "  (sidecar: parsing only, NOT OCR accuracy)" if "sidecar" in engine else ""
        print(f"  {engine}: merchant {pct(o['merchant_accuracy'])}, date {pct(o['date_accuracy'])}, "
              f"total {pct(o['total_accuracy'])}, field-correction rate {pct(o['field_correction_rate'])}, "
              f"mean {o['timing_ms']['total']['mean']} ms{note}")
        for language, s in groups["by_language"].items():
            print(f"     {language:6s} n={s['n']:3d}  merchant {pct(s['merchant_accuracy'])}, date {pct(s['date_accuracy'])}, "
                  f"total {pct(s['total_accuracy'])}, mean {s['timing_ms']['total']['mean']} ms")
    if not any(name in REAL_ENGINES for engine in results for name in engine.split("+")):
        print("\n  No real OCR engine was used. Install Tesseract to measure OCR accuracy (see README).")
    print(f"\nWrote {csv_path}\n      {out_dir / 'summary.json'}\n      {report}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
