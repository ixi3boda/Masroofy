"""Bundle the project into receipt_scanner_<YYYYMMDD_HHMM>.zip (standard library only).

    python make_zip.py                     # zip next to the project folder
    python make_zip.py --out my.zip        # choose the file name
    python make_zip.py --include-outputs   # also include outputs/ (evaluation results)

After writing, the zip is reopened, checked with testzip(), and compared with
REQUIRED_FILES. The script exits with code 1 if anything is missing.
"""

from __future__ import annotations

import argparse
import datetime as dt
import fnmatch
import sys
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
ARCHIVE_ROOT = "receipt_scanner"

EXCLUDED_DIRS = {"__pycache__", ".pytest_cache", ".venv", "venv", "outputs", ".git", ".ipynb_checkpoints", ".mypy_cache"}
EXCLUDED_PATTERNS = ["*.pyc", "*.zip", ".DS_Store"]

REQUIRED_FILES = [
    "README.md", "COLAB_QUICKSTART.md", "INTEGRATION.md", "pyproject.toml", "Dockerfile", ".dockerignore",
    "requirements-core.txt", "requirements-ocr.txt", "requirements-api.txt",
    "requirements-dev.txt", "pytest.ini", "demo.py", "evaluate.py", "benchmark.py", "public_datasets.py", "download_datasets.py", "make_zip.py", "check_setup.py",
    "receipt_pipeline/__init__.py", "receipt_pipeline/config.py", "receipt_pipeline/schemas.py",
    "receipt_pipeline/logging_utils.py", "receipt_pipeline/image_io.py", "receipt_pipeline/preprocessing.py",
    "receipt_pipeline/text_normalize.py", "receipt_pipeline/text_render.py", "receipt_pipeline/console.py", "receipt_pipeline/metrics.py",
    "receipt_pipeline/ocr/__init__.py", "receipt_pipeline/ocr/base.py", "receipt_pipeline/ocr/tesseract_engine.py",
    "receipt_pipeline/ocr/easyocr_engine.py", "receipt_pipeline/ocr/paddle_engine.py",
    "receipt_pipeline/ocr/sidecar_engine.py", "receipt_pipeline/ocr/registry.py",
    "receipt_pipeline/ocr/http_utils.py", "receipt_pipeline/ocr/gemini_engine.py", "receipt_pipeline/ocr/google_vision_engine.py",
    "receipt_pipeline/llm_fields.py",
    "receipt_pipeline/parsing/__init__.py", "receipt_pipeline/parsing/keywords.py", "receipt_pipeline/parsing/amounts.py",
    "receipt_pipeline/parsing/dates.py", "receipt_pipeline/parsing/currency.py", "receipt_pipeline/parsing/merchant.py",
    "receipt_pipeline/parsing/items.py", "receipt_pipeline/parsing/language.py",
    "receipt_pipeline/categorizer.py", "receipt_pipeline/consistency.py", "receipt_pipeline/duplicates.py",
    "receipt_pipeline/review.py", "receipt_pipeline/pipeline.py", "receipt_pipeline/visualize.py",
    "receipt_pipeline/cli.py", "receipt_pipeline/api.py",
    "synthetic/__init__.py", "synthetic/fonts.py", "synthetic/merchants_data.py", "synthetic/generator.py",
    "synthetic/noise.py",
    "samples/real/README.md", "samples/real/labels_template.csv", "samples/real/labels.csv",
    "samples/real/kh_gomla_market_2026-03-19.jpg", "samples/real/kh_gomla_market_2026-03-19_b.jpg",
    "samples/real/al_baraka_delivery_2026-10-31.png", "samples/real/konafa_w_basbosa_app_2026-11-22.jpg",
    "tests/conftest.py", "tests/test_text_normalize.py", "tests/test_amounts.py", "tests/test_dates.py",
    "tests/test_currency.py", "tests/test_merchant.py", "tests/test_items.py", "tests/test_categorizer.py",
    "tests/test_consistency.py", "tests/test_duplicates.py", "tests/test_preprocessing.py",
    "tests/test_generator.py", "tests/test_engine_fallback.py", "tests/test_pipeline_end_to_end.py",
    "tests/test_cloud_engines.py", "tests/test_benchmark.py", "tests/test_local_engines.py",
    "tests/test_console.py", "tests/test_real_fixtures.py", "tests/test_review_safety.py", "tests/test_public_receipts.py",
    "tests/fixtures/kh_gomla_market_b.txt", "tests/fixtures/al_baraka_delivery.txt", "tests/fixtures/konafa_app.txt",
]


def is_excluded(relative: Path, include_outputs: bool) -> bool:
    # Downloaded public datasets (download_datasets.py) are big and can be re-downloaded.
    if relative.parts[:2] == ("samples", "public"):
        return True
    """True if a file should not go into the zip."""
    for part in relative.parts[:-1]:
        if part in EXCLUDED_DIRS and not (include_outputs and part == "outputs"):
            return True
    if relative.parts and relative.parts[0] == "outputs" and not include_outputs:
        return True
    return any(fnmatch.fnmatch(relative.name, pattern) for pattern in EXCLUDED_PATTERNS)


def collect_files(include_outputs: bool) -> list[Path]:
    files = []
    for path in sorted(PROJECT_ROOT.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(PROJECT_ROOT)
        if not is_excluded(relative, include_outputs):
            files.append(relative)
    return files


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except Exception:
            pass
    parser = argparse.ArgumentParser(description="Zip the project")
    parser.add_argument("--out", default=None, help="Output .zip path")
    parser.add_argument("--include-outputs", action="store_true", help="Also include the outputs/ folder")
    args = parser.parse_args()

    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M")
    out_path = Path(args.out) if args.out else PROJECT_ROOT.parent / f"receipt_scanner_{stamp}.zip"
    out_path = out_path.resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    files = collect_files(args.include_outputs)
    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for relative in files:
            archive.write(PROJECT_ROOT / relative, f"{ARCHIVE_ROOT}/{relative.as_posix()}")

    # Verify what we just wrote.
    with zipfile.ZipFile(out_path) as archive:
        bad = archive.testzip()
        names = set(archive.namelist())
    if bad is not None:
        print(f"❌ Corrupted entry in zip: {bad}")
        return 1
    missing = [f for f in REQUIRED_FILES if f"{ARCHIVE_ROOT}/{f}" not in names]
    size = out_path.stat().st_size
    print(f"Files: {len(names)}")
    print(f"Size:  {size / 1024:.1f} KB")
    print(f"Path:  {out_path}")
    if missing:
        print("❌ Missing required files:")
        for name in missing:
            print(f"   - {name}")
        return 1
    print("✅ Zip verified: testzip() passed and all required files are present.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
