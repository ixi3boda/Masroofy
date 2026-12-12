"""Compare OCR engines/models on several datasets and recommend the best one.

    python benchmark.py                                   # every available engine, synthetic + samples/real
    python benchmark.py --engines tesseract gemini google_vision
    python benchmark.py --gemini-models gemini-3.8-flash gemini-3.5-flash-lite
    python benchmark.py --synthetic 30 --real-dir samples/real --cord 50
    python benchmark.py --engines paddleocr+tesseract --sroie 100      # 100 real public receipts
    python benchmark.py --ocr-lines-dir data/CORU/OCR/test --limit 300

Engines ("configurations") compared:
    tesseract          Tesseract 5 LSTM, 3 preprocessing variants (default pipeline)
    tesseract_fast     Tesseract, one preprocessing variant (faster)
    tesseract+easyocr  Tesseract, plus EasyOCR as a second opinion when needed (merged)
    tesseract+paddleocr  same, with PaddleOCR as the second opinion
    paddleocr+tesseract  PaddleOCR first, Tesseract as the second opinion (the default when both are installed)
    paddleocr_server   PaddleOCR with its large (slower) detection model
    paddleocr_combined the final default: Arabic PaddleOCR + Tesseract + general PaddleOCR, each only when needed
    paddleocr_general  PaddleOCR's general (non-Arabic) recognition model, for comparison
    easyocr            EasyOCR (if installed)
    paddleocr          PaddleOCR (if installed)
    google_vision      Google Cloud Vision (needs GOOGLE_VISION_API_KEY)
    gemini:<model>     Gemini vision-language model (needs GEMINI_API_KEY), one per --gemini-models
    sidecar            true text instead of OCR: the parsing upper bound, NOT an OCR result

Datasets:
    synthetic          generated Egyptian receipts with full labels (ar / en / mixed x noise)
    real               your labelled photos (samples/real/labels.csv), the most important one
    sroie              SROIE (ICDAR 2019) from Hugging Face: real scanned shop receipts from Malaysia,
                       English, with merchant, date and total labels (test 347, train 626).
                       Needs `pip install datasets` and internet the first time. Currency not scored.
    cord               CORD-v2 test split from Hugging Face (Indonesian receipts; total + items).
                       Needs `pip install datasets` and internet. Merchant/date are not labelled.
    ocr_lines          a folder of text-line images + transcriptions (for example the OCR part
                       of the Arabic-English CORU/ReceiptSense dataset). Measures character
                       error rate (CER) of the raw OCR, no field parsing.

Outputs in outputs/benchmark/: results.csv, ocr_lines.csv, summary.json, report.md.
Cloud engines send photos to Google; they are skipped unless their API key is set.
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
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

from receipt_pipeline import PipelineConfig, ReceiptPipeline, __version__  # noqa: E402
from receipt_pipeline.image_io import load_image  # noqa: E402
from receipt_pipeline.metrics import make_record, summarize, summarize_groups  # noqa: E402
from receipt_pipeline.ocr.registry import create_engine  # noqa: E402
from receipt_pipeline.parsing.amounts import parse_amount  # noqa: E402
from receipt_pipeline.text_normalize import normalize_text  # noqa: E402
from synthetic.generator import generate_dataset  # noqa: E402

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}
# Real photos decide the recommendation only when there are enough of them;
# with fewer, one lucky receipt would decide everything.
MIN_REAL_FOR_DECISION = 10
SIDECAR_NOTE = "sidecar = true text instead of OCR: shows the parsing upper bound, not OCR accuracy"


@dataclass
class Configuration:
    """One engine setup to benchmark."""

    label: str
    engine: str
    overrides: dict[str, Any] = field(default_factory=dict)
    description: str = ""
    cloud: bool = False

    def config(self) -> PipelineConfig:
        return PipelineConfig.from_env(engine=self.engine, check_duplicates=False, **self.overrides)


@dataclass
class Sample:
    """One labelled receipt image."""

    dataset: str
    image: Any  # path or PIL image
    truth: dict[str, Any]


def ensure_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Configurations
# ---------------------------------------------------------------------------
def build_configurations(engine_names: Optional[list[str]], gemini_models: list[str]) -> tuple[list[Configuration], list[str]]:
    """All configurations to run, plus notes about skipped ones."""
    pure = {"second_opinion_engine": ""}  # each engine on its own
    candidates = [
        Configuration("tesseract", "tesseract", dict(pure), "Tesseract 5 LSTM, up to 3 preprocessing variants"),
        Configuration("tesseract_fast", "tesseract", {**pure, "try_multiple_variants": False}, "Tesseract 5 LSTM, 1 variant"),
        Configuration("easyocr", "easyocr", dict(pure), "EasyOCR (CRAFT detector + recognition network), 1 gray image"),
        Configuration("paddleocr", "paddleocr", dict(pure), "PaddleOCR, Arabic model, mobile detection model, 1 gray image"),
        Configuration("paddleocr_general", "paddleocr", {**pure, "paddle_rec_model": "general"},
                      "PaddleOCR general model (English/Chinese, cannot read Arabic), for comparison"),
        Configuration("paddleocr_general+tesseract", "paddleocr", {"second_opinion_engine": "tesseract", "paddle_rec_model": "general"},
                      "PaddleOCR general model first; Tesseract as a second opinion (what versions 1.0-1.3 really ran)"),
        Configuration("tesseract+easyocr", "tesseract", {"second_opinion_engine": "easyocr"},
                      "Tesseract first; EasyOCR as a second opinion for Arabic or unverified receipts, readings merged"),
        Configuration("paddleocr_server", "paddleocr", {**pure, "paddle_det_model": "PP-OCRv5_server_det"},
                      "PaddleOCR with the large server detection model (slower)"),
        Configuration("paddleocr_combined", "paddleocr", {"second_opinion_engine": "auto"},
                      "FINAL DEFAULT: PaddleOCR Arabic model; Tesseract, then PaddleOCR general model fill what is "
                      "still missing (the general model goes first on English-only receipts)"),
        Configuration("paddleocr+tesseract", "paddleocr", {"second_opinion_engine": "tesseract"},
                      "PaddleOCR first; Tesseract as a second opinion (fills missing fields, PaddleOCR wins disagreements)"),
        Configuration("tesseract+paddleocr", "tesseract", {"second_opinion_engine": "paddleocr"},
                      "Tesseract first; PaddleOCR as a second opinion for Arabic or unverified receipts, readings merged"),
        Configuration("google_vision", "google_vision", dict(pure), "Google Cloud Vision DOCUMENT_TEXT_DETECTION", cloud=True),
    ]
    for model in gemini_models:
        candidates.append(Configuration(f"gemini:{model}", "gemini", {**pure, "gemini_model": model},
                                        f"Gemini {model}: reads text and fields in one call", cloud=True))
    candidates.append(Configuration("sidecar", "sidecar", dict(pure), SIDECAR_NOTE))

    selected, skipped = [], []
    for candidate in candidates:
        base_name = candidate.label.split(":")[0]
        if engine_names and base_name not in engine_names and candidate.label not in engine_names:
            continue
        available, reason = create_engine(candidate.engine, candidate.config()).is_available()
        second = candidate.overrides.get("second_opinion_engine")
        # "auto"/"none" are modes, not engines: the pipeline picks (or skips)
        # the extra engines itself and runs fine with whatever is installed.
        if available and second and second not in ("auto", "none"):
            available, reason = create_engine(second, candidate.config()).is_available()
            reason = f"needs {second}: {reason}"
        if available:
            selected.append(candidate)
        else:
            skipped.append(f"{candidate.label}: {reason}")
    return selected, skipped


# ---------------------------------------------------------------------------
# Datasets
# ---------------------------------------------------------------------------
def load_synthetic(out_dir: Path, n: int, seed: int) -> list[Sample]:
    if n <= 0:
        return []
    if out_dir.exists():
        shutil.rmtree(out_dir)
    return [Sample("synthetic", r.image_path, r.truth) for r in generate_dataset(out_dir, n, seed=seed)]


def load_real(real_dir: Path, labels: Optional[Path]) -> list[Sample]:
    from evaluate import load_real_labels

    labels = labels or real_dir / "labels.csv"
    if not labels.exists():
        return []
    return [Sample("real", path, truth) for path, truth in load_real_labels(real_dir, labels)]


def load_public(name: str, limit: int, split: str = "test") -> tuple[list[Sample], Optional[str]]:
    """SROIE or CORD from Hugging Face (see public_datasets.py). Returns (samples, problem)."""
    if limit <= 0:
        return [], None
    import public_datasets

    loader = {"sroie": public_datasets.iter_sroie, "cord": public_datasets.iter_cord}[name]
    try:
        return [Sample(name, image, truth) for image, truth in loader(limit, split)], None
    except public_datasets.DatasetUnavailable as exc:
        return [], f"{name.upper()} skipped: {exc}."


def load_ocr_lines(folder: Path, limit: int) -> tuple[list[tuple[Path, str]], Optional[str]]:
    """Line images + transcriptions. Supports `<image>.txt` next to each image, or a
    labels file (labels.csv/.tsv/.json/.jsonl, or gt.txt "filename<TAB>text")."""
    if not folder.exists():
        return [], f"OCR-lines folder not found: {folder}"
    pairs: list[tuple[Path, str]] = []
    images = {p.name: p for p in folder.rglob("*") if p.suffix.lower() in IMAGE_EXTENSIONS}
    for path in images.values():
        text_file = path.with_suffix(".txt")
        if text_file.exists():
            pairs.append((path, text_file.read_text(encoding="utf-8").strip()))
    if not pairs:
        for label_file in sorted(folder.rglob("*")):
            suffix = label_file.suffix.lower()
            if suffix not in (".csv", ".tsv", ".json", ".jsonl", ".txt"):
                continue
            if any(label_file.with_suffix(ext).exists() for ext in IMAGE_EXTENSIONS):
                continue  # a per-image transcription, already handled above
            for name, text in _read_label_file(label_file):
                image = images.get(Path(name).name)
                if image is not None:
                    pairs.append((image, text))
            if pairs:
                break
    if not pairs:
        return [], (f"No line labels found in {folder}. Expected <image>.txt files, or a labels file with "
                    "filename and text columns. Look inside the dataset and adapt load_ocr_lines() if needed.")
    pairs.sort(key=lambda pair: pair[0].name)
    return pairs[:limit] if limit > 0 else pairs, None


def _read_label_file(path: Path) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    try:
        if path.suffix.lower() in (".json", ".jsonl"):
            text = path.read_text(encoding="utf-8")
            records = [json.loads(line) for line in text.splitlines() if line.strip()] if path.suffix.lower() == ".jsonl" else json.loads(text)
            if isinstance(records, dict):
                records = [{"filename": k, "text": v} for k, v in records.items()]
            for record in records:
                if isinstance(record, dict):
                    name = record.get("filename") or record.get("file") or record.get("image") or record.get("img")
                    label = record.get("text") or record.get("label") or record.get("transcription")
                    if name and label is not None:
                        rows.append((str(name), str(label)))
        else:
            delimiter = "\t" if path.suffix.lower() in (".tsv", ".txt") else ","
            with path.open(encoding="utf-8-sig", newline="") as handle:
                for row in csv.reader(handle, delimiter=delimiter):
                    if len(row) >= 2 and row[0].lower() not in ("filename", "file", "image"):
                        rows.append((row[0].strip(), delimiter.join(row[1:]).strip()))
    except (ValueError, OSError, csv.Error):
        return []
    return rows


# ---------------------------------------------------------------------------
# Running
# ---------------------------------------------------------------------------
def levenshtein(a: str, b: str) -> int:
    """Edit distance (insertions, deletions, substitutions)."""
    if len(a) < len(b):
        a, b = b, a
    previous = list(range(len(b) + 1))
    for i, char_a in enumerate(a, start=1):
        current = [i]
        for j, char_b in enumerate(b, start=1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (char_a != char_b)))
        previous = current
    return previous[-1]


def character_error_rate(predicted: str, truth: str) -> float:
    """CER = edit distance / length of the true text, on normalized text (digits, spaces)."""
    predicted, truth = normalize_text(predicted), normalize_text(truth)
    if not truth:
        return 0.0 if not predicted else 1.0
    return levenshtein(predicted, truth) / len(truth)


def warm_up(configuration: Configuration) -> None:
    """Load models before timing, so the first receipt is not charged with model loading."""
    config = configuration.config()
    for name in (configuration.engine, config.second_opinion_engine):
        if name and name not in ("none", "sidecar"):
            try:
                create_engine(name, config).prepare()  # EasyOCR/PaddleOCR keep loaded models in a shared cache
            except Exception:
                pass


def run_receipts(configuration: Configuration, samples: list[Sample]) -> list[dict[str, Any]]:
    warm_up(configuration)
    pipeline = ReceiptPipeline(configuration.config())
    records = []
    for index, sample in enumerate(samples, start=1):
        result = pipeline.scan(sample.image, image_id=sample.truth.get("id"))
        record = make_record(result, sample.truth, sample.dataset)
        record["configuration"] = configuration.label
        record["dataset"] = sample.dataset
        records.append(record)
        marks = "".join("-" if record[f"{f}_ok"] is None else ("✓" if record[f"{f}_ok"] else "✗") for f in ("merchant", "date", "total"))
        print(f"  [{configuration.label}] {sample.dataset:9s} {index:3d}/{len(samples)} {record['id']:28s} M/D/T {marks} {record['ms_total']} ms")
    return records


def run_ocr_lines(configuration: Configuration, pairs: list[tuple[Path, str]]) -> list[dict[str, Any]]:
    """Raw OCR on line images (no parsing): character error rate per image."""
    engine = create_engine(configuration.engine, configuration.config())
    ok, reason = engine.prepare()
    if not ok:
        return []
    rows = []
    for path, truth in pairs:
        loaded = load_image(path)
        if not loaded.ok:
            continue
        start = time.perf_counter()
        output = engine.recognize(loaded.image, path)
        elapsed = (time.perf_counter() - start) * 1000
        predicted = " ".join(line.text for line in output.lines)
        rows.append({"configuration": configuration.label, "image": path.name, "truth": truth, "predicted": predicted,
                     "cer": round(character_error_rate(predicted, truth), 4), "exact": normalize_text(predicted) == normalize_text(truth),
                     "ms": round(elapsed), "error": output.error or ""})
    return rows


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------
def pct(value: Optional[float]) -> str:
    return "n/a" if value is None else f"{100 * value:.1f}%"


def overall_score(summary: dict[str, Any]) -> Optional[float]:
    """Single ranking number: mean of the labelled header-field accuracies (merchant, date, total)."""
    values = [summary.get(f"{name}_accuracy") for name in ("merchant", "date", "total")]
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


def choose_recommendation(results: dict[str, dict[str, Any]], configurations: list[Configuration]) -> list[str]:
    """Plain-language recommendation from the measured numbers."""
    lines = []
    real_or_all = {}
    broken: list[str] = []
    for label, by_dataset in results.items():
        if label == "sidecar":
            continue
        real = by_dataset.get("real", {}).get("overall", {})
        public = by_dataset.get("sroie", {}).get("overall", {})
        if real.get("n", 0) >= MIN_REAL_FOR_DECISION:
            summary, source = real, f"{real['n']} real receipts"
        elif public.get("n", 0) >= MIN_REAL_FOR_DECISION:
            summary, source = public, f"{public['n']} real SROIE receipts (English)"
        else:
            summary = by_dataset.get("all", {}).get("overall", {})
            source = f"all {summary.get('n', 0)} receipts"
        score = overall_score(summary)
        failed = summary.get("status", {}).get("failed", 0)
        if score is None or not summary.get("n"):
            continue
        if failed >= summary["n"] or score == 0:
            broken.append(label)  # every scan failed: not a real result
            continue
        real_or_all[label] = (score, summary["timing_ms"]["total"]["mean"], source)
    if broken:
        lines.append(f"- Not ranked because every scan failed (see the `errors` column in results.csv): {', '.join(broken)}.")
    if not real_or_all:
        return lines + ["- No OCR engine produced usable results, so there is nothing to recommend yet."]
    by_cloud = {c.label: c.cloud for c in configurations}
    best = max(real_or_all.items(), key=lambda kv: (kv[1][0], -kv[1][1]))
    lines.append(f"- Most accurate: **{best[0]}** ({pct(best[1][0])} mean merchant/date/total accuracy on {best[1][2]}, "
                 f"{best[1][1] / 1000:.1f} s per receipt).")
    offline = {k: v for k, v in real_or_all.items() if not by_cloud.get(k)}
    if offline:
        best_offline = max(offline.items(), key=lambda kv: (kv[1][0], -kv[1][1]))
        lines.append(f"- Best offline option (no internet, nothing sent to Google): **{best_offline[0]}** "
                     f"({pct(best_offline[1][0])}, {best_offline[1][1] / 1000:.1f} s).")
    fastest = min(real_or_all.items(), key=lambda kv: kv[1][1])
    lines.append(f"- Fastest: **{fastest[0]}** ({fastest[1][1] / 1000:.1f} s per receipt, {pct(fastest[1][0])}).")
    if any(by_cloud.get(k) for k in real_or_all):
        lines.append("- Cloud engines send the photo to Google and cost money after the free tier; keep an offline "
                     "engine as the fallback (the pipeline does this automatically in auto mode).")
    real_counts = [by_dataset.get("real", {}).get("overall", {}).get("n", 0) for by_dataset in results.values()]
    public_counts = [by_dataset.get("sroie", {}).get("overall", {}).get("n", 0) for by_dataset in results.values()]
    if max(real_counts or [0]) < MIN_REAL_FOR_DECISION and max(public_counts or [0]) >= MIN_REAL_FOR_DECISION:
        lines.append(f"- Ranked on public SROIE receipts (real photos, but English and Malaysian). Fewer than "
                     f"{MIN_REAL_FOR_DECISION} Egyptian receipts are labelled, so confirm on Arabic ones too "
                     "(samples/real/labels.csv).")
    elif max(real_counts or [0]) < MIN_REAL_FOR_DECISION:
        lines.append(f"- Fewer than {MIN_REAL_FOR_DECISION} labelled real receipts, so this ranking leans on synthetic "
                     "receipts. Label 30+ real receipts (samples/real/labels.csv) before making a final choice.")
    return lines


def write_outputs(out_dir: Path, records: list[dict[str, Any]], line_rows: list[dict[str, Any]],
                  configurations: list[Configuration], skipped: list[str], notes: list[str]) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    if records:
        with (out_dir / "results.csv").open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(records[0].keys()))
            writer.writeheader()
            writer.writerows(records)
    if line_rows:
        with (out_dir / "ocr_lines.csv").open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(line_rows[0].keys()))
            writer.writeheader()
            writer.writerows(line_rows)

    results: dict[str, dict[str, Any]] = {}
    for configuration in configurations:
        own = [r for r in records if r["configuration"] == configuration.label]
        by_dataset: dict[str, Any] = {}
        for dataset in sorted({r["dataset"] for r in own}):
            by_dataset[dataset] = summarize_groups([r for r in own if r["dataset"] == dataset])
        if own:
            by_dataset["all"] = {"overall": summarize(own)}
        results[configuration.label] = by_dataset
    line_summary: dict[str, Any] = {}
    for configuration in configurations:
        own = [r for r in line_rows if r["configuration"] == configuration.label]
        if own:
            line_summary[configuration.label] = {
                "n": len(own), "mean_cer": round(sum(r["cer"] for r in own) / len(own), 4),
                "exact_line_rate": round(sum(r["exact"] for r in own) / len(own), 4),
                "mean_ms": round(sum(r["ms"] for r in own) / len(own), 1),
            }

    recommendation = choose_recommendation(results, configurations)
    summary = {
        "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "pipeline_version": __version__,
        "machine": {"python": platform.python_version(), "platform": platform.platform(), "cpu_count": os.cpu_count()},
        "configurations": [{"label": c.label, "description": c.description, "cloud": c.cloud} for c in configurations],
        "skipped": skipped, "notes": notes, "results": results, "ocr_lines": line_summary,
        "recommendation": recommendation,
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    md = ["# OCR engine / model comparison", "",
          f"- Date: {summary['generated_at']}", f"- Pipeline version: {__version__}",
          f"- Machine: {summary['machine']['platform']}, {summary['machine']['cpu_count']} CPU cores, Python {summary['machine']['python']}",
          "", "## Configurations", ""]
    md += [f"- `{c.label}`: {c.description}{' (cloud)' if c.cloud else ''}" for c in configurations]
    if skipped:
        md += ["", "Skipped (not available on this machine):", ""] + [f"- {s}" for s in skipped]
    if notes:
        md += ["", "Dataset notes:", ""] + [f"- {n}" for n in notes]
    datasets = sorted({r["dataset"] for r in records})
    for dataset in datasets + (["all"] if len(datasets) > 1 else []):
        md += ["", f"## Dataset: {dataset}", "",
               "| Configuration | n | Failed scans | Merchant | Date | Total | Field-correction rate | Items F1 | Item prices F1 | Review recall | Mean time | p90 time |",
               "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for configuration in configurations:
            s = results.get(configuration.label, {}).get(dataset, {}).get("overall")
            if not s or not s.get("n"):
                continue
            t = s["timing_ms"]["total"]
            name = configuration.label + (" *" if configuration.label == "sidecar" else "")
            md.append(f"| {name} | {s['n']} | {s['status'].get('failed', 0)} | {pct(s['merchant_accuracy'])} | {pct(s['date_accuracy'])} | {pct(s['total_accuracy'])} | "
                      f"{pct(s['field_correction_rate'])} | {pct(s['items_f1'])} | {pct(s['items_amount_f1'])} | {pct(s['review_recall'])} | {t['mean'] / 1000:.2f} s | {t['p90'] / 1000:.2f} s |")
        if dataset == "synthetic":
            md += ["", "Per language (total accuracy):", "", "| Configuration | ar | en | mixed |", "|---|---|---|---|"]
            for configuration in configurations:
                groups = results.get(configuration.label, {}).get("synthetic", {}).get("by_language", {})
                if groups:
                    md.append(f"| {configuration.label} | " + " | ".join(pct(groups.get(lang, {}).get("total_accuracy")) for lang in ("ar", "en", "mixed")) + " |")
    if line_summary:
        md += ["", "## OCR text lines (character error rate, lower is better)", "",
               "| Configuration | Lines | CER | Exact lines | Mean time |", "|---|---|---|---|---|"]
        for label, s in line_summary.items():
            md.append(f"| {label} | {s['n']} | {pct(s['mean_cer'])} | {pct(s['exact_line_rate'])} | {s['mean_ms']:.0f} ms |")
    md += ["", "\\* " + SIDECAR_NOTE + ".",
           "Items F1 needs the item name AND price to match; Item prices F1 checks prices only (OCR often garbles names).",
           "Models are loaded before timing starts, so times are per receipt with a warm engine.",
           "", "## Recommendation", ""] + recommendation
    md += ["", "Small samples give noisy numbers: treat differences of a few points as a tie."]
    path = out_dir / "report.md"
    path.write_text("\n".join(md) + "\n", encoding="utf-8")
    return path


def main() -> int:
    ensure_utf8()
    parser = argparse.ArgumentParser(description="Compare OCR engines and models on several datasets")
    parser.add_argument("--engines", nargs="*", default=None,
                        help="Limit to these: paddleocr_combined tesseract tesseract_fast easyocr paddleocr paddleocr_general paddleocr_general+tesseract paddleocr_server tesseract+easyocr tesseract+paddleocr paddleocr+tesseract google_vision gemini sidecar")
    parser.add_argument("--gemini-models", nargs="*", default=None,
                        help="Gemini models to compare (default: the model in config.py)")
    parser.add_argument("--synthetic", type=int, default=18, help="Number of synthetic receipts (0 = none)")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--real-dir", default=str(PROJECT_ROOT / "samples" / "real"))
    parser.add_argument("--labels", default=None, help="Labels CSV for --real-dir (default: <real-dir>/labels.csv)")
    parser.add_argument("--sroie", type=int, default=0,
                        help="Number of SROIE receipts (real English shop receipts with merchant/date/total; "
                             "needs `pip install datasets` + internet the first time)")
    parser.add_argument("--sroie-split", default="test", choices=["test", "train"])
    parser.add_argument("--cord", type=int, default=0, help="Number of CORD-v2 test receipts (needs `datasets` + internet)")
    parser.add_argument("--ocr-lines-dir", default=None, help="Folder of text-line images + labels (e.g. CORU OCR test)")
    parser.add_argument("--limit", type=int, default=200, help="Max line images for --ocr-lines-dir")
    parser.add_argument("--out", default=str(PROJECT_ROOT / "outputs" / "benchmark"))
    args = parser.parse_args()

    gemini_models = args.gemini_models or [PipelineConfig.from_env().gemini_model]
    configurations, skipped = build_configurations(args.engines, gemini_models)
    print("Configurations:", ", ".join(c.label for c in configurations) or "none")
    for note in skipped:
        print(f"  skipped {note}")
    if not configurations:
        print("No engine available. Install Tesseract or set an API key (see README).")
        return 1

    out_dir = Path(args.out)
    notes: list[str] = []
    samples = load_synthetic(out_dir / "synthetic_data", args.synthetic, args.seed)
    if samples:
        notes.append(f"synthetic: {len(samples)} generated receipts (seed {args.seed})")
    real = load_real(Path(args.real_dir), Path(args.labels) if args.labels else None)
    samples += real
    notes.append(f"real: {len(real)} labelled photos from {args.real_dir}" if real else
                 f"real: no labelled photos found in {args.real_dir} (add labels.csv, see samples/real/README.md)")
    sroie, problem = load_public("sroie", args.sroie, args.sroie_split)
    samples += sroie
    if problem:
        notes.append(problem)
    elif sroie:
        notes.append(f"sroie: {len(sroie)} SROIE {args.sroie_split} receipts (real scans from Malaysia, English; "
                     "merchant, date and total are labelled, currency is not scored)")
    cord, problem = load_public("cord", args.cord)
    samples += cord
    if problem:
        notes.append(problem)
    elif cord:
        notes.append(f"cord: {len(cord)} CORD-v2 test receipts (Indonesian; only total and items are labelled)")
    line_pairs: list[tuple[Path, str]] = []
    if args.ocr_lines_dir:
        line_pairs, problem = load_ocr_lines(Path(args.ocr_lines_dir), args.limit)
        notes.append(problem or f"ocr_lines: {len(line_pairs)} line images from {args.ocr_lines_dir}")

    records: list[dict[str, Any]] = []
    line_rows: list[dict[str, Any]] = []
    for configuration in configurations:
        print(f"\n== {configuration.label} ==")
        usable = samples if configuration.engine != "sidecar" else [s for s in samples if s.dataset == "synthetic"]
        records += run_receipts(configuration, usable)
        if line_pairs and configuration.engine != "sidecar":
            line_rows += run_ocr_lines(configuration, line_pairs)

    report = write_outputs(out_dir, records, line_rows, configurations, skipped, notes)
    print("\n" + report.read_text(encoding="utf-8"))
    print(f"Wrote {report.parent}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
