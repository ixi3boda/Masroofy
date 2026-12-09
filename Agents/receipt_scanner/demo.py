"""One-command demo of the receipt pipeline.

    python demo.py                                  # generate 6 synthetic receipts and scan them
    python demo.py --image path/to/receipt.jpg      # scan your own photo
    python demo.py --image r.jpg --engine tesseract --json
    python demo.py --reset-history                  # clear the duplicate history first

Works with no OCR engine installed: it then uses the "sidecar" engine, which
reads the true text saved next to each synthetic image. That checks the
parsing logic only, NOT OCR accuracy, and the demo says so loudly.
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
import unicodedata
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

from receipt_pipeline import PipelineConfig, ReceiptPipeline, __version__  # noqa: E402
from receipt_pipeline.console import display, wrap_display  # noqa: E402
from receipt_pipeline.duplicates import DuplicateStore  # noqa: E402
from receipt_pipeline.ocr.registry import REAL_ENGINES, list_engines  # noqa: E402
from receipt_pipeline.visualize import save_annotated  # noqa: E402

OUTPUTS = PROJECT_ROOT / "outputs"
SAMPLES_DIR = OUTPUTS / "demo_samples"
RESULTS_DIR = OUTPUTS / "demo_results"
ANNOTATED_DIR = OUTPUTS / "annotated"
DEMO_DB = OUTPUTS / "demo_history.sqlite"


def ensure_utf8() -> None:
    """Make Arabic printable on Windows consoles."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except Exception:
            pass


def install_hint() -> str:
    """One-line Tesseract install command for this OS."""
    system = platform.system()
    if "google.colab" in sys.modules or Path("/content").exists():
        return "!apt-get -qq install -y tesseract-ocr tesseract-ocr-ara && pip install pytesseract"
    if system == "Darwin":
        return "brew install tesseract tesseract-lang && pip install pytesseract"
    if system == "Windows":
        return ("install https://github.com/UB-Mannheim/tesseract/wiki (tick Arabic), then "
                "pip install pytesseract and set TESSERACT_CMD")
    return "sudo apt-get install -y tesseract-ocr tesseract-ocr-ara && pip install pytesseract"


def fit(text: object, width: int) -> str:
    """Truncate/pad to a display width. Arabic is cut first, then put in display order."""
    value = "-" if text is None else str(text)
    out, used = "", 0
    for ch in value:
        w = 0 if unicodedata.combining(ch) else 1
        if used + w > width:
            out = out[:-1] + "…" if out else "…"
            break
        out += ch
        used += w
    shown = display(out)
    visible = sum(0 if unicodedata.combining(ch) else 1 for ch in shown)
    return shown + " " * max(0, width - visible)


def print_reason(field: str, english: str, arabic: str) -> None:
    """English on one line, Arabic underneath (wrapped so the terminal never splits it)."""
    print(f"  review [{field}]: {english}")
    for line in wrap_display(arabic, 70):
        print(f"      {line}")


def print_engine_status(config: PipelineConfig) -> bool:
    """Print engine availability; return True if a real OCR engine is usable."""
    print("\n== OCR engines ==")
    real_available = False
    for status in list_engines(config):
        mark = "OK " if status.available else "-- "
        print(f"  {mark} {status.name:10s} {status.reason}")
        if status.available and status.name in REAL_ENGINES:
            real_available = True
    return real_available


def print_banner_no_ocr() -> None:
    line = "!" * 78
    print(f"\n{line}")
    print("!!  No real OCR engine is installed. The demo is showing the PARSING step")
    print("!!  on ground-truth text (sidecar engine). This is NOT an OCR accuracy test.")
    print(f"!!  Install Tesseract: {install_hint()}")
    print(f"{line}\n")


def print_table(rows: list[dict]) -> None:
    header = (f"{fit('file', 18)} {fit('lang', 5)} {fit('engine', 9)} {fit('merchant', 20)} {fit('date', 10)} "
              f"{fit('total', 14)} {fit('category', 16)} {fit('items', 5)} {fit('consist.', 9)} {fit('review', 6)} {fit('ms', 6)}")
    print(header)
    print("-" * len(header))
    for row in rows:
        print(f"{fit(row['file'], 18)} {fit(row['lang'], 5)} {fit(row['engine'], 9)} {fit(row['merchant'], 20)} "
              f"{fit(row['date'], 10)} {fit(row['total'], 14)} {fit(row['category'], 16)} {fit(row['items'], 5)} "
              f"{fit(row['consistency'], 9)} {fit(row['review'], 6)} {fit(row['ms'], 6)}")


def row_for(name: str, result) -> dict:
    fields = result.fields
    total = f"{fields.total.value:.2f} {fields.currency.value}" if fields.total.value is not None else None
    return {
        "file": name, "lang": result.language, "engine": result.ocr.engine,
        "merchant": fields.merchant.value, "date": fields.date.value, "total": total,
        "category": fields.category.value, "items": len(result.items),
        "consistency": result.consistency.status, "review": "yes" if result.review_required else "no",
        "ms": result.timings_ms.get("total", 0),
    }


def scan_single(args: argparse.Namespace) -> int:
    config = PipelineConfig.from_env(engine=args.engine)
    store = DuplicateStore(config.resolved_db_path(), config)
    if args.reset_history:
        store.clear()
    result = ReceiptPipeline(config, duplicate_store=store).scan(args.image)
    if args.json:
        print(result.to_json())
    else:
        print_table([row_for(Path(args.image).name, result)])
        for reason in result.review_reasons:
            print_reason(reason.field, reason.en, reason.ar)
        for error in result.errors:
            print(f"  ERROR: {error}")
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out_json = RESULTS_DIR / f"{Path(args.image).stem}.json"
    out_json.write_text(result.to_json(), encoding="utf-8")
    if result.status != "failed":
        annotated = save_annotated(result, ANNOTATED_DIR / f"{Path(args.image).stem}_annotated.png")
        if not args.json:
            print(f"\nJSON: {out_json}\nAnnotated image: {annotated}")
    return 0 if result.status != "failed" else 1


def run_demo(args: argparse.Namespace) -> int:
    from synthetic.generator import arabic_available, generate_dataset

    print(f"Receipt pipeline demo v{__version__}  (Python {platform.python_version()}, {platform.system()})")
    config = PipelineConfig.from_env(engine=args.engine)
    real_ocr = print_engine_status(config)
    if args.engine in ("auto", None) and not real_ocr:
        print_banner_no_ocr()

    print("\n== 1. Generating 6 synthetic receipts (en/ar/mixed x clean/heavy) ==")
    if not arabic_available():
        print("  (Arabic font or shaping support missing: only English receipts will be made)")
    receipts = generate_dataset(SAMPLES_DIR, 6, seed=args.seed, noise_levels=("clean", "heavy"))
    print(f"  written to {SAMPLES_DIR}")

    print("\n== 2. Scanning ==")
    config = config.with_overrides(duplicate_db_path=str(DEMO_DB))
    store = DuplicateStore(DEMO_DB, config)
    store.clear()  # the demo always starts from an empty history
    pipeline = ReceiptPipeline(config, duplicate_store=store)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    rows, results = [], []
    for receipt in receipts:
        result = pipeline.scan(receipt.image_path, image_id=receipt.receipt_id)
        results.append(result)
        rows.append(row_for(receipt.image_path.name, result))
        (RESULTS_DIR / f"{receipt.receipt_id}.json").write_text(result.to_json(), encoding="utf-8")
        save_annotated(result, ANNOTATED_DIR / f"{receipt.receipt_id}_annotated.png")
    print_table(rows)
    correct = sum(
        1 for receipt, result in zip(receipts, results)
        if result.fields.total.value is not None and abs(result.fields.total.value - receipt.truth["total"]) <= 0.01
    )
    print(f"\n  Totals matching ground truth: {correct}/{len(receipts)}"
          + ("  (sidecar: parsing only, not OCR accuracy)" if results and results[0].ocr.engine == "sidecar" else ""))
    print(f"  Full JSON results: {RESULTS_DIR}")
    print(f"  Annotated images:  {ANNOTATED_DIR}")
    if results:
        example = results[0].to_dict()
        example["ocr"]["lines"] = example["ocr"]["lines"][:3] + ([{"...": f"{len(results[0].ocr.lines) - 3} more lines"}] if len(results[0].ocr.lines) > 3 else [])
        print("\n  Example JSON (first receipt, OCR lines shortened):")
        print("  " + json.dumps(example, ensure_ascii=False, indent=2)[:2500].replace("\n", "\n  "))

    print("\n== 3. Duplicate detection demo ==")
    first, first_receipt = results[0], receipts[0]
    transaction_id = store.confirm_transaction(first, corrections={})
    print(f"  The user confirmed {first_receipt.image_path.name} -> saved as transaction #{transaction_id}.")
    rescan = pipeline.scan(first_receipt.image_path, image_id=first_receipt.receipt_id + "_again")
    check = rescan.duplicate_check
    if check.is_possible_duplicate:
        match = check.matches[0]
        print(f"  Re-scanning the same photo -> POSSIBLE DUPLICATE of transaction #{match.transaction_id} "
              f"({match.strength}, reasons: {', '.join(match.reasons)}).")
        reason = next((r for r in rescan.review_reasons if r.field == "duplicate"), None)
        if reason:
            print(f"  App message: {reason.en}")
            for line in wrap_display(reason.ar, 70):
                print(f"               {line}")
        print("  Nothing was saved automatically: the user decides.")
    else:
        print("  (No duplicate detected; this should not happen for the same photo.)")

    print("\n== What to try next ==")
    print("  * Scan your own photo:   python demo.py --image path/to/receipt.jpg")
    print("  * Check your setup:      python check_setup.py")
    print("  * Measure accuracy:      python evaluate.py --n 30")
    print("  * Run the tests:         pytest -q")
    if not real_ocr:
        print(f"  * Install real OCR:      {install_hint()}")
    return 0


def main() -> int:
    ensure_utf8()
    parser = argparse.ArgumentParser(description="Receipt pipeline demo")
    parser.add_argument("--image", help="Scan this photo instead of generated samples")
    parser.add_argument("--engine", default="auto", help="auto | tesseract | easyocr | paddleocr | sidecar")
    parser.add_argument("--json", action="store_true", help="Print the full JSON (with --image)")
    parser.add_argument("--reset-history", action="store_true", help="Clear the duplicate-history database first")
    parser.add_argument("--seed", type=int, default=7, help="Seed for the synthetic receipts")
    args = parser.parse_args()
    if args.reset_history and not args.image:
        config = PipelineConfig.from_env()
        DuplicateStore(config.resolved_db_path(), config).clear()
        print(f"Cleared duplicate history at {config.resolved_db_path()}")
    if args.image:
        return scan_single(args)
    return run_demo(args)


if __name__ == "__main__":
    sys.exit(main())
