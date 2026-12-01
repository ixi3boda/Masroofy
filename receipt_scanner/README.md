# Receipt Scanning Pipeline (OCR + field & item extraction)

Backend component of the *Personal Finance and Investment Mobile App* graduation project
(Alexandria University, Faculty of Engineering, Computer and Communications Engineering, 2026–2027).

## 1. What this does

You give it a photo of a receipt (Arabic, English or mixed, usually Egyptian, in EGP).
It returns structured JSON: **merchant, date, total, currency, category and item lines**, each with a
confidence score and a `needs_review` flag, bilingual messages telling the user what to check, a
duplicate warning if the same receipt was saved before, and per-stage timings. It never crashes: a bad
photo or a missing OCR engine gives `status: "failed"` with a readable error.

```
 photo ──► load ──► preprocess ──► OCR ──► normalize ──► parse ──► categorize ──► consistency ──► duplicates ──► review ──► JSON
          (EXIF,    (resize, crop,  (Tesseract /  (Arabic      (merchant,  (merchant      (items vs        (image hash,   (needs_review
           size      deskew,         EasyOCR /     digits,      date,       dictionary,    subtotal vs      total+date+     + bilingual
           checks)   shadows,        PaddleOCR /   letters)     total,      item           total)           merchant)       reasons)
                     binarize)       sidecar)                   items)      keywords)
```

## 2. Quick start (3 commands, works without any OCR engine)

```
pip install -r requirements-core.txt -r requirements-dev.txt
python demo.py
pytest -q
```

Without an OCR engine, `demo.py` uses the **sidecar** engine: it reads the true text the generator saved
next to each synthetic image. That proves the parsing works, but it is **not** an OCR accuracy test, and
the demo prints a large banner saying so. Install Tesseract (next section) to see real OCR.

Run `python check_setup.py` at any time: it lists what is installed and prints the exact fix command
for your OS.

## 3. Install real OCR

### Tesseract with Arabic (recommended default)

Tesseract is small, free, works offline on CPU and installs in one command. Install the program **and**
the Python wrapper (`pip install -r requirements-ocr.txt` or just `pip install pytesseract`):

| Where | Command |
|---|---|
| Google Colab | `!apt-get -qq install -y tesseract-ocr tesseract-ocr-ara` |
| Ubuntu / Debian | `sudo apt-get install -y tesseract-ocr tesseract-ocr-ara` |
| macOS (Homebrew) | `brew install tesseract tesseract-lang` |
| Windows | Download the installer from <https://github.com/UB-Mannheim/tesseract/wiki>. During setup open **Additional language data** and tick **Arabic**. Then tell Python where it is (new terminal afterwards): `setx TESSERACT_CMD "C:\Program Files\Tesseract-OCR\tesseract.exe"` |

Check: `tesseract --list-langs` must show both `ara` and `eng`.

### EasyOCR (optional)

`pip install easyocr` (pulls in PyTorch, 1–2 GB; for CPU-only first run
`pip install torch --index-url https://download.pytorch.org/whl/cpu`). The **first run downloads the
Arabic and English models from the internet**; after that it works offline. It is slow on CPU but often
better than Tesseract on Arabic and blurry photos. Use it with `--engine easyocr`.

### PaddleOCR (optional, heavy, experimental)

`pip install paddlepaddle paddleocr`. The adapter supports both the 2.x and 3.x APIs, but it was not run
in our test environment, so compare it with Tesseract before relying on it (`evaluate.py --compare-engines`).

The pipeline's `auto` mode tries **tesseract → easyocr → paddleocr → sidecar** and uses the first one that
works. Force one with `--engine` or the environment variable `RECEIPT_ENGINE=easyocr`.

## 4. Scan your own receipt

```
python demo.py --image path/to/receipt.jpg
python demo.py --image path/to/receipt.jpg --engine tesseract --json     # full JSON
python -m receipt_pipeline.cli scan path/to/receipt.jpg --annotate out.png
```

Results are saved in `outputs/demo_results/<name>.json` and an annotated picture (OCR boxes, merchant /
date / total highlighted, summary panel) in `outputs/annotated/`.

In Python:

```python
from receipt_pipeline import scan_receipt
result = scan_receipt("receipt.jpg")            # or bytes, a PIL image, a numpy array
print(result.fields.total.value, result.fields.total.needs_review)
print(result.to_json())                         # Arabic stays readable (ensure_ascii=False)
```

Tips for good photos (put these in the app's capture screen): flat receipt, whole receipt in frame,
daylight or bright light without hard shadows, phone parallel to the paper, hold still.

## 5. Run the evaluation

```
python evaluate.py --n 30                         # 30 fresh synthetic receipts, auto engine
python evaluate.py --n 30 --compare-engines       # same data through every available engine
python evaluate.py --n 0 --real-dir samples/real --labels samples/real/labels.csv
```

Outputs in `outputs/eval/`:

* `per_receipt.csv`: every prediction next to the truth (open in Excel to see *why* things fail),
* `summary.json`: all numbers,
* `report.md`: tables to paste into the graduation report (accuracy per language and per noise level,
  field-correction rate, review-flag precision/recall, item F1, time per stage, machine info). When the
  sidecar engine was used the report says clearly that it is **not** an OCR measurement.

How to read it: **Total / Date / Merchant accuracy** are what the proposal asks for. **Field-correction
rate** = share of the five header fields the user would have to fix. **Review recall** = how many wrong
fields were flagged for review (you want this near 100%: a wrong field the app did *not* flag is the worst
case). **Review precision** = how many flagged fields were really wrong (low precision means the user is
asked to check fields that were fine; annoying but safe).

**Adding real receipts:** put photos in `samples/real/`, copy `labels_template.csv` to `labels.csv`, fill
one row per photo (see `samples/real/README.md`). Crop or blur card numbers, phone numbers and personal
names first, and never commit real receipts to a public repository.

## 6. Run the API (for the mobile app)

```
pip install -r requirements-api.txt
uvicorn receipt_pipeline.api:app --reload --port 8000
```

```
curl http://localhost:8000/health
curl -F "file=@receipt.jpg" "http://localhost:8000/scan?engine=auto&check_duplicates=true"
curl -X POST http://localhost:8000/confirm -H "Content-Type: application/json" \
     -d '{"receipt_id": "3f9a1c2b7d4e", "merchant": "Carrefour", "total": 250.5, "date": "2026-03-14"}'
curl http://localhost:8000/history
```

How the app should use it:

1. Upload the photo to `POST /scan` and show a progress indicator (scans take ~1–9 s on a laptop CPU).
2. Show the returned fields pre-filled. Highlight every field with `needs_review: true` and show the
   matching `review_reasons[].ar` (or `.en`) text under it. If `duplicate_check.is_possible_duplicate` is
   true, show the duplicate message and let the user cancel.
3. Let the user edit any field, then call `POST /confirm` with the `receipt_id` and the corrected fields.
   Only `/confirm` saves a transaction; `/scan` never does.
4. If `status` is `failed`, show `errors[0]` and offer manual entry. Bad uploads get HTTP 400 with a
   bilingual `error` message; the API never returns a stack trace.

## 7. Expected output

Real output of `python demo.py` on our test machine (Linux, 2 CPU cores, Python 3.13, Tesseract 5.3.4 with
`ara+eng`). "heavy" receipts are deliberately brutal (faded, bent, shadowed, motion-blurred, JPEG 35):

```
file               lang  engine    merchant             date       total          category         items consist.  review ms
--------------------------------------------------------------------------------------------------------------------------------
000_en_clean.png   en    tesseract Misr Petroleum       2025-11-07 2332.16 EGP    Transport & Fuel 3     match     yes    1226
001_ar_clean.png   ar    tesseract Raya                 2025-07-17 927.96 EGP     Shopping & Elec… 2     match     no     1666
002_mixed_clean.p… mixed tesseract Metro Market         2025-08-17 528.08 EGP     Groceries        6     mismatch  yes    888
003_en_heavy.png   en    tesseract 1: 0-6 YAL-Nour. Ma… -          259.92 EGP     Groceries        1     mismatch  yes    6425
004_ar_heavy.png   mixed tesseract Po Og                -          61.00 EGP      Groceries        2     mismatch  yes    6357
005_mixed_heavy.p… mixed tesseract Metro Market         2020-03-17 574.82 EGP     Groceries        1     mismatch  yes    7929

  Totals matching ground truth: 5/6

== 3. Duplicate detection demo ==
  The user confirmed 000_en_clean.png -> saved as transaction #1.
  Re-scanning the same photo -> POSSIBLE DUPLICATE of transaction #1 (strong, reasons: same_image (hash distance 0), same_total, same_date, similar_merchant (1.00)).
```

Notice that every receipt with a wrong field has `review = yes`: the app would ask the user to check it.
Without Tesseract the same command shows `sidecar` in the engine column and 6/6 totals (parsing only).

A real JSON result (`outputs/demo_results/002_mixed_clean.json`, items and OCR lines shortened):

```json
{
  "receipt_id": "002_mixed_clean",
  "status": "ok",
  "language": "mixed",
  "fields": {
    "merchant": {"value": "Metro Market", "confidence": 0.954, "source": "dictionary", "needs_review": false},
    "date": {"value": "2025-08-17", "time": "15:32", "confidence": 0.974, "source": "text_dmy", "needs_review": false},
    "total": {"value": 528.08, "confidence": 0.95, "source": "keyword:total+crosscheck", "needs_review": false},
    "currency": {"value": "EGP", "confidence": 0.88, "source": "detected", "needs_review": false},
    "category": {"value": "Groceries", "value_ar": "بقالة وسوبر ماركت", "confidence": 0.9,
                 "matched_keywords": ["merchant:Metro Market"], "needs_review": false},
    "subtotal": {"value": 487.61, "confidence": 0.833},
    "tax": {"value": 64.85, "confidence": 0.834},
    "service": {"value": null, "confidence": 0.0},
    "discount": {"value": 24.38, "confidence": 0.836}
  },
  "items": [
    {"name": "youl سكن", "quantity": 1.0, "unit_price": 30.0, "line_total": 30.0, "confidence": 0.849,
     "raw_line": "30.00 1 x 30.00 youl سكن"}
  ],
  "consistency": {"status": "mismatch", "items_sum": 528.75, "expected_total": 528.08, "difference": 0.0,
                  "explanation": "Items add up to 528.75, subtotal is 487.61 (DIFFERENT). subtotal + tax + service - discount = 528.08, total is 528.08 (OK)."},
  "duplicate_check": {"is_possible_duplicate": false, "matches": []},
  "review_required": true,
  "review_reasons": [{"field": "items", "en": "Some item lines may be missing or misread; the items do not add up.",
                      "ar": "قد تكون بعض الأصناف ناقصة أو غير مقروءة بشكل صحيح، مجموع الأصناف غير مطابق."}],
  "ocr": {"engine": "tesseract", "engines_tried": [{"name": "tesseract", "available": true, "reason": "Tesseract 5.3.4, languages ara+eng"}],
          "variant": "gray_clahe", "mean_confidence": 0.878,
          "lines": [{"text": "Metro Market", "confidence": 0.96, "bbox": [292, 62, 707, 106]}]},
  "timings_ms": {"load": 12, "preprocess": 103, "ocr": 654, "parse": 115, "categorize": 0, "consistency": 0, "duplicates": 0, "total": 888},
  "warnings": ["Receipt edges not detected clearly; using the whole photo."],
  "errors": [],
  "pipeline_version": "1.0.0"
}
```

The header fields are right; the Arabic item names were misread by Tesseract ("سكر أبيض" became
"youl سكن"), the consistency check noticed that the items do not add up, and the app is told to review them.

### Measured accuracy on synthetic receipts (one run, not a promise)

`python evaluate.py --n 30 --compare-engines` on the same machine (30 synthetic receipts, 10 per language,
evenly split across clean / medium / heavy noise). These numbers come from **synthetic** receipts and a
small sample, so treat them as rough estimates; real photos will differ, in either direction. Measure your
own real receipts before quoting accuracy in the report.

| Tesseract 5.3.4 | Merchant | Date | Total | Field-correction rate | Review recall | Mean time |
|---|---|---|---|---|---|---|
| English (n=10) | 100% | 70% | 80% | 10% | 100% | 3.0 s |
| Mixed (n=10) | 80% | 80% | 90% | 14% | 100% | 2.8 s |
| Arabic (n=10) | 60% | 40% | 40% | 38% | 100% | 3.2 s |
| Clean photos (n=12) | 92% | 83% | 83% | 8% | 100% | |
| Heavy noise (n=9) | 44% | 22% | 44% | 49% | 100% | |

The sidecar engine scores 100% on the same receipts, which shows the remaining errors come from OCR, not
from parsing. The weakest case is Arabic receipts printed with **Arabic-Indic digits** (٠١٢٣…), which
Tesseract mostly cannot read in our fonts; Western digits on Arabic receipts are read much better.

## 8. Troubleshooting

| Error / symptom | Cause | Fix |
|---|---|---|
| `TesseractNotFoundError` or "Tesseract program not found" | The Tesseract program is not installed or not on PATH | Install it (section 3). On Windows set `TESSERACT_CMD` to the full path of `tesseract.exe` and open a new terminal |
| "Tesseract's Arabic data (ara) is missing" | Only English data installed | `apt-get install tesseract-ocr-ara` / `brew install tesseract-lang` / re-run the Windows installer and tick Arabic |
| Arabic shows as boxes (□□□) in generated images | No font with Arabic glyphs | `apt-get install fonts-noto-core fonts-dejavu-core`, or download Noto Naskh Arabic and set `RECEIPT_FONT_PATH=/path/font.ttf` |
| Arabic letters are disconnected or reversed in images | `arabic-reshaper` / `python-bidi` missing and Pillow has no libraqm | `pip install arabic-reshaper python-bidi` |
| Arabic looks reversed in the terminal | Many terminals (especially Windows cmd) do not support right-to-left text | The JSON is correct; open it in VS Code or a browser. Use Windows Terminal for better display |
| EasyOCR: "could not load its models" / URLError | First run needs internet to download models | Run once with internet (Colab is fine), or use Tesseract offline |
| EasyOCR first scan takes 30+ seconds | Model loading and CPU inference | Normal on the first scan; the reader is cached afterwards. Use a GPU or Tesseract for speed |
| `ImportError: libGL.so.1` | The GUI build `opencv-python` was installed on a server | `pip uninstall -y opencv-python && pip install opencv-python-headless` |
| Paddle install errors (no matching distribution, CPU instruction errors) | paddlepaddle has no wheel for your Python/OS | Use Python 3.10/3.11 in a separate venv, or skip PaddleOCR (it is optional) |
| "This looks like an iPhone HEIC photo" | HEIC is not supported by default | `pip install pillow-heif`, or set the iPhone camera to "Most Compatible" (JPG) |
| Windows: file not found with Arabic or spaces in the path | Unquoted paths in the terminal | Put the path in quotes: `python demo.py --image "C:\Users\me\Desktop\فاتورة 1.jpg"` |
| `sqlite3.OperationalError: database is locked` | Two programs writing `outputs/history.sqlite` at once (e.g. API + script) | Stop one of them, or set `RECEIPT_DUPLICATE_DB_PATH` to a separate file for experiments |
| Colab: files and installs gone | Colab sessions reset after inactivity | Re-run the setup cells; download results with `python make_zip.py --include-outputs` |
| Scans of good photos still need review | Ambiguous dates (e.g. 03/04/2026) and missing currency are flagged on purpose | Expected; the user confirms with one tap. Tune thresholds in `config.py` if needed |

## 9. Known limitations and what to expect

* **Arabic is harder than English** for Tesseract, especially Arabic-Indic digits, bold/double-size total
  lines on right-to-left receipts and long Arabic item names. EasyOCR is often better on Arabic; compare
  engines with `--compare-engines` on *real* receipts before choosing.
* **Very faded thermal paper, crumpled or strongly curved receipts and motion blur** lose digits. The
  arithmetic checks (subtotal + tax = total, cash − change = total) catch many of these and send them to
  review, but they cannot invent a missing digit.
* **Handwritten receipts** are not supported.
* **Multi-column layouts** (two columns of items) and **long receipts that need several photos** are not
  handled; the pipeline expects one photo of a single-column receipt.
* Item extraction is weaker than header extraction: OCR often damages item names.
* All accuracy numbers in this README come from synthetic receipts; they are estimates, not guarantees.

How the team can improve accuracy: a **capture guide** in the app (frame, light, hold still), an
**engine comparison** on 50+ real labelled receipts, adding **merchants and keywords** you meet in real
receipts, and later **fine-tuning** an OCR model on Egyptian receipts.

## 10. How to extend

* **Add a merchant:** append to `KNOWN_MERCHANTS` in `receipt_pipeline/parsing/merchant.py`:
  `KnownMerchant("Gad", ("Gad", "مطاعم جاد"), "Dining & Cafes")`.
* **Add a keyword** (for example a new way of writing "total"): add it to the right list in
  `receipt_pipeline/parsing/keywords.py`. Spelling variants of alef/hamza/taa marbuta are handled for you.
* **Add a category:** add it to `CATEGORIES` (English key + Arabic label) and `CATEGORY_KEYWORDS` in
  `receipt_pipeline/categorizer.py`.
* **Plug in a trained category model:** pass any object with `predict(text, items) -> (category, confidence)`
  as `ReceiptPipeline(category_model=...)`.
* **Add an OCR engine:** create `receipt_pipeline/ocr/my_engine.py`:

```python
from receipt_pipeline.ocr.base import OCRLine, OCRResult

class MyEngine:
    name = "myengine"

    def __init__(self, config=None):
        self.config = config

    def is_available(self) -> tuple[bool, str]:
        try:
            import my_ocr_library  # noqa: F401
            return True, "my_ocr_library installed"
        except ImportError:
            return False, "pip install my_ocr_library"

    def prepare(self) -> tuple[bool, str]:
        return self.is_available()          # load models here; return (False, reason) on failure

    def recognize(self, image_bgr, source_path=None) -> OCRResult:
        lines = [OCRLine(text="Total 25.00", confidence=0.9, bbox=(0, 0, 100, 20))]  # call your library here
        return OCRResult(lines=lines, engine_name=self.name)
```

  then register it in `ENGINE_CLASSES` in `receipt_pipeline/ocr/registry.py` and add its name to
  `engine_preference` in `config.py`.

All settings live in `receipt_pipeline/config.py` and can be overridden with `RECEIPT_<NAME>` environment
variables, e.g. `RECEIPT_ENGINE=tesseract`, `RECEIPT_VARIANT_TIME_BUDGET_MS=4000`,
`RECEIPT_DISABLED_ENGINES=tesseract` (to test the fallback chain), `RECEIPT_LOG_LEVEL=DEBUG`.

## 11. How to package

```
python make_zip.py                    # receipt_scanner_<YYYYMMDD_HHMM>.zip next to the project folder
python make_zip.py --include-outputs  # also include outputs/ (evaluation results for submission)
```

The script re-opens the zip, runs `testzip()` and checks that every required file is inside.

## Project layout

```
receipt_scanner/
├── demo.py, evaluate.py, check_setup.py, make_zip.py
├── receipt_pipeline/            the library (pipeline.py orchestrates everything)
│   ├── ocr/                     engines + registry (fallback chain)
│   └── parsing/                 keywords, amounts, dates, currency, merchant, items, language
├── synthetic/                   receipt generator + noise
├── samples/real/                where to put your own labelled receipts
└── tests/                       125 offline tests (pytest)
```
