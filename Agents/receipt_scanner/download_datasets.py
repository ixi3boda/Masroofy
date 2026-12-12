"""Download public labelled receipts into samples/public/ (images + labels.csv).

    pip install datasets
    python download_datasets.py --sroie 200            # 200 SROIE test receipts
    python download_datasets.py --sroie 600 --split train --cord 100

Each dataset gets its own folder with the images and a labels.csv in the same
format as samples/real/labels.csv, so you can look at the photos, scan them
with demo.py, or evaluate them:

    python benchmark.py --real-dir samples/public/sroie --synthetic 0 --engines paddleocr+tesseract

(``benchmark.py --sroie 200`` does the same without saving a copy.)

Datasets (both CC BY 4.0, see public_datasets.py):
  SROIE  real scanned shop receipts from Malaysia, English: merchant, date, total
  CORD   Indonesian restaurant receipts: total and items only
Neither is Arabic: use them for "many real photos", and samples/real for Egyptian receipts.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

import public_datasets  # noqa: E402

COLUMNS = ["filename", "language", "merchant", "merchant_aliases", "date", "total", "currency", "category", "notes", "items"]


def export(name: str, rows, out_dir: Path) -> int:
    """Save images and write labels.csv. Returns how many receipts were saved."""
    folder = out_dir / name
    folder.mkdir(parents=True, exist_ok=True)
    saved = 0
    with (folder / "labels.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        for image, truth in rows:
            filename = f"{truth['id']}.jpg"
            try:
                image.convert("RGB").save(folder / filename, quality=92)
            except Exception as exc:  # one bad image must not stop the download
                print(f"  skipped {truth['id']}: {exc}")
                continue
            writer.writerow({
                "filename": filename,
                "language": truth.get("language") or "unknown",
                "merchant": truth.get("merchant") or "",
                "merchant_aliases": "|".join(truth.get("merchant_aliases") or []),
                "date": truth.get("date") or "",
                "total": "" if truth.get("total") is None else f"{truth['total']:.2f}",
                # "?" = this currency is not scored (the pipeline is set up for EGP).
                "currency": f"{truth.get('currency') or ''}?",
                "category": truth.get("category") or "",
                "notes": f"public dataset: {name}",
                "items": json.dumps(truth["items"], ensure_ascii=False) if truth.get("items") else "",
            })
            saved += 1
            if saved % 50 == 0:
                print(f"  {name}: {saved} saved")
    return saved


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sroie", type=int, default=200, help="SROIE receipts to save (0 = none; test split has 347)")
    parser.add_argument("--split", default="test", choices=["test", "train"], help="SROIE split (train has 626)")
    parser.add_argument("--cord", type=int, default=0, help="CORD receipts to save (0 = none)")
    parser.add_argument("--out", default=str(PROJECT_ROOT / "samples" / "public"))
    args = parser.parse_args()
    out_dir = Path(args.out)
    total = 0
    for name, count, rows in (
        ("sroie", args.sroie, lambda: public_datasets.iter_sroie(args.sroie, args.split)),
        ("cord", args.cord, lambda: public_datasets.iter_cord(args.cord)),
    ):
        if count <= 0:
            continue
        print(f"Downloading {name} ({count} receipts; the first time this can take a few minutes)...")
        try:
            saved = export(name, rows(), out_dir)
        except public_datasets.DatasetUnavailable as exc:
            print(f"  {name} skipped: {exc}")
            continue
        print(f"  {name}: {saved} receipts in {out_dir / name}")
        total += saved
    if not total:
        print("Nothing downloaded.")
        return 1
    print("\nNext: python benchmark.py --real-dir samples/public/sroie --synthetic 0 --engines paddleocr+tesseract")
    return 0


if __name__ == "__main__":
    sys.exit(main())
