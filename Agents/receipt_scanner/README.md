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

### Final setup (version 1.1)

**PaddleOCR's Arabic model reads the receipt; Tesseract, then PaddleOCR's general model, fill in only
what is still missing or unverified** (on English-only receipts the general model goes first), and
rule-based parsers with arithmetic checks pick the fields. Everything runs offline on your own server. To plug it into the rest of the
Masroofy backend (REST API, Python import, Docker, JSON contract, Flutter example) read
**[INTEGRATION.md](INTEGRATION.md)**.

```
sudo apt-get install -y tesseract-ocr tesseract-ocr-ara          # Colab: !apt-get -qq install ...
pip install -r requirements-core.txt -r requirements-ocr.txt -r requirements-api.txt
python check_setup.py                                            # both engines must say "available"
uvicorn receipt_pipeline.api:app --host 0.0.0.0 --port 8000      # or: python demo.py --image receipt.jpg
```

What changed in 1.1 (from the last benchmark and the new real receipts):

* **4 real receipts** in `samples/real/` with full labels (items too): two KH Gomla Market supermarket
  receipts, an Al Baraka restaurant delivery printout and a Konafa w Basbosa delivery-app screenshot.
  Personal data (names, phone numbers, addresses) is blurred.
* **Delivery receipts and app screenshots**: delivery / small-order / packaging fees are understood
  (subtotal + fees = total), app words such as "Order Details" or "وقت الوصول" are no longer taken as the
  shop name, and a "total before fees" line no longer wins over the amount actually paid.
* **Arabic keywords match whole words only** ("مميزة" no longer looks like the Meeza card "ميزة", which
  used to cut item lists short), plus common Tesseract misreads of "اجمالي" and "التوصيل".
* **Faster PaddleOCR**: oneDNN is switched on automatically for paddlepaddle < 3.3 (and switched off by
  itself if it crashes), all CPU cores and batched recognition are used, the mobile detection model is
  the default, and unknown options are dropped one by one instead of all at once.
* **Runs on a GPU**: PaddleOCR now asks Paddle itself whether it can use the GPU (it used to ask PyTorch,
  which could make PaddleOCR fail on GPU machines with the CPU build). PaddleOCR on a GPU: ~0.5 s per receipt.
* **Safer review flags** (from a benchmark where 14 wrong fields were not flagged): sums must match to
  0.10 instead of 1%, a total without piastres on a receipt that has them is flagged, a value only the
  second engine found is flagged unless it is a known shop or adds up, and a lone "$" no longer makes an
  Egyptian receipt USD without review. A second round of fixes catches a total that is really the amount
  before VAT (a "14%" line the OCR did not label: the real total is used when it is printed, otherwise the
  total is flagged), a total with one decimal digit ("3,244.4"), and a second engine's total or currency that
  its own checks did not trust. See `tests/test_review_safety.py`.
* **Faster (1.2)**: Tesseract reads its 3 image variants at the same time instead of one after another
  (same results, measured 43% less OCR time on a 2-core machine, more on a PC with many cores), and the
  Tesseract check is skipped when PaddleOCR already found a known Arabic shop, the date and a total that
  adds up. For the fastest scans set `RECEIPT_SECOND_OPINION_ENGINE=none` (PaddleOCR alone, ~0.5 s on a GPU,
  less accurate).
* **Hundreds of real receipts for testing (1.2)**: `python download_datasets.py --sroie 200` saves real public
  receipts (SROIE, ICDAR 2019: Malaysian shop receipts in English, labelled merchant/date/total) with a
  labels.csv in our format; `python benchmark.py --sroie 200` uses them directly.
* **Combined PaddleOCR models (1.4)**: measured on your receipts, the Arabic model gets 90.9% of totals right
  (general model 59.1%; Arabic totals 83% vs 17%), while the general model is better on English-only receipts
  (SROIE: 87% vs 82%) and found some dates the Arabic model missed. The default now uses both: Arabic first,
  then Tesseract, then the general model, each only while something is still missing
  (`RECEIPT_PADDLE_GENERAL_FALLBACK=0` turns the general model off). Benchmark name: `paddleocr_combined`.
* **PaddleOCR really uses its Arabic model again (1.3.1)**: from version 1.0 on, naming the fast detection
  model made PaddleOCR 3.x silently ignore `lang="ar"` and load its general (English/Chinese) model, which
  cannot read Arabic. The Arabic recognition model (`arabic_PP-OCRv5_mobile_rec`) is now named explicitly
  (`RECEIPT_PADDLE_REC_MODEL`). `benchmark.py --engines paddleocr+tesseract paddleocr_general+tesseract`
  compares the two.
* **Lessons from 200 real public receipts (1.3)**: "Total (excluding tax)" / "الإجمالي قبل الضريبة" is now the
  subtotal and "Total incl. tax" / "شامل الضريبة" the total; "Total GST/VAT" lines and tax-summary tables are no
  longer taken as the total; cash minus change picks between several "total" lines; address lines and
  registration numbers are not shop names; short known names (Panda, Shell...) need an exact match; expiry
  dates ("points expire", "صالح حتى") are not the purchase date. See `tests/test_public_receipts.py`.
* **Server-ready**: models load at API start-up (`/health` shows when), one scan at a time per model set
  (thread lock), engine names validated, `pyproject.toml` (`pip install -e ".[ocr,api]"`), `Dockerfile`.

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

### Tesseract with Arabic (second opinion and fallback)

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

### PaddleOCR (main engine of the final setup)

`pip install "paddlepaddle>=3.0,<3.3" "paddleocr>=3.0"` (already in `requirements-ocr.txt`). The first
scan downloads the models (~100 MB) once. The adapter supports the 3.x API (`lang="ar"`, falling back
to the `arabic_PP-OCRv5_mobile_rec` model by name) and the old 2.x API.

**Speed:** PaddlePaddle 3.3 has a CPU bug in its oneDNN accelerator ("ConvertPirAttribute2RuntimeAttribute
not support"), so on 3.3 the slow path must be used, which is why the last benchmark measured ~51 s per
receipt. With paddlepaddle 3.0–3.2 the adapter turns oneDNN on (`RECEIPT_PADDLE_ENABLE_MKLDNN=auto`), which
is typically several times faster on CPU. If you already have 3.3: `pip install "paddlepaddle<3.3"`.
A GPU is faster still: see "Run on a GPU" below.

### Run on a GPU

Only **PaddleOCR** (the main engine) and EasyOCR can use a GPU; Tesseract always runs on the CPU but is
fast anyway. You need an NVIDIA GPU and the **GPU build** of PaddlePaddle instead of the CPU one:

```
pip uninstall -y paddlepaddle
pip install paddlepaddle-gpu==3.2.0 -i https://www.paddlepaddle.org.cn/packages/stable/cu126/
python check_setup.py      # must show "PaddleOCR on GPU: yes"
```

`cu126` needs an NVIDIA driver 550 or newer (`nvidia-smi` shows it); for older drivers use `cu118`
instead (driver 450+). Use one GPU wheel for the CPU/GPU you have, and never install both
`paddlepaddle` and `paddlepaddle-gpu` at the same time. Nothing else changes: `use_gpu=auto` (the
default) asks Paddle itself whether it can use the GPU, so the same code runs on a laptop and a GPU
server. Force CPU with `RECEIPT_USE_GPU=false`. Windows with an RTX 50-series card needs a special
wheel (see the PaddleOCR install page).

On **Colab**: Runtime → Change runtime type → T4 GPU, then run the two `pip` lines above in a cell
(with `!` in front) and restart the session.

### Google engines: Gemini and Cloud Vision (optional, cloud)

Google Lens and the camera mode of Google Translate have no public API. The two Google services you can
call from code are:

| Engine | What it is | What it returns | Setup |
|---|---|---|---|
| `gemini` | Gemini, a vision-language model (default model `gemini-3.8-flash`, change with `RECEIPT_GEMINI_MODEL`) | The text lines **and** the merchant, date, total and items as JSON, in one call | Free key from <https://aistudio.google.com> → `GEMINI_API_KEY` |
| `google_vision` | Cloud Vision `DOCUMENT_TEXT_DETECTION`, Google's OCR service | Words with boxes and confidences; our parsers then find the fields | Google Cloud project with billing and the Vision API enabled, an API key → `GOOGLE_VISION_API_KEY` |

Set the key in the terminal you run the project from:

```
# Windows PowerShell
$env:GEMINI_API_KEY="your-key"
$env:GOOGLE_VISION_API_KEY="your-key"
# Linux / macOS / Colab
export GEMINI_API_KEY=your-key
```

How Gemini is combined with the rules: Gemini's fields are compared with what the rule-based parsers
read from Gemini's text. When both agree, confidence goes up; when only one has a value, it is used; when
they disagree, a value verified by arithmetic (subtotal + tax = total) or by the merchant dictionary wins,
otherwise Gemini's value is used with low confidence so the app asks the user. Everything Gemini returns
is validated (real dates, positive amounts, known currencies). See `receipt_pipeline/llm_fields.py`.

Things to know before using them for real users:

* **Privacy:** the receipt photo is sent to Google. Read Google's terms for the plan you use (free-tier
  data may be used to improve Google's products) and mention it in your app's privacy policy.
* **Cost and limits:** both are paid beyond their free allowance and have rate limits. The benchmark
  prints how many receipts it scanned so you can estimate cost with Google's current price list.
* **Internet:** needed for every scan. In `auto` mode, if a cloud engine fails (no internet, bad key,
  quota), the pipeline automatically falls back to the next engine (Tesseract), so a scan never fails
  just because Google is unreachable.
* **Untested live here:** these adapters were built from Google's documentation and tested offline with
  recorded-style responses. Run `python benchmark.py --engines gemini google_vision tesseract` once with
  your keys to confirm they work with the live API.

### Which engine is used (the final setup)

We compared every local engine with `benchmark.py` on 30 synthetic receipts (10 Arabic, 10 English,
10 mixed) and one real receipt, on a Windows laptop CPU (your latest run: Tesseract 71/58/55% in 3.2 s,
PaddleOCR 100/61/90% in 51 s with paddlepaddle 3.3, oneDNN off):

| Engine | Merchant | Date | Total | Item prices | Time per receipt |
|---|---|---|---|---|---|
| Tesseract | 71% | 58% | 55% | 54% | 2.2 s |
| EasyOCR | 77% | 55% | 35% | 23% | 12 s |
| **PaddleOCR** (server detection model) | **100%** | 61% | **90%** | **82%** | 31 s |
| Tesseract + EasyOCR | 84% | 58% | 65% | 54% | 23 s |
| Tesseract + PaddleOCR | 97% | **74%** | 81% | 66% | 19 s |

These are synthetic receipts and one real photo, so treat them as estimates; label more real receipts
and run the benchmark again before quoting them.

From these numbers the default (`auto`) setup is now:

1. **PaddleOCR** reads the receipt (the most accurate engine, Arabic and English). It uses the
   *mobile* text-detection model and oneDNN where it is safe, which should be much faster than the times
   measured above (`RECEIPT_PADDLE_DET_MODEL=PP-OCRv5_server_det` brings back the slower detector).
   Re-run `python benchmark.py --engines paddleocr+tesseract paddleocr tesseract` to measure it on your machine.
2. **Tesseract** gives a second opinion only when it can help: the receipt is Arabic, the total does not
   add up, or the merchant or date is missing. It fills missing fields (PaddleOCR was weaker on dates);
   when the two disagree, PaddleOCR's value is kept but flagged for review.
3. If PaddleOCR is not installed, Tesseract is used with EasyOCR (or PaddleOCR) as the second opinion.
4. Gemini / Cloud Vision are used first only if you set their API keys (see above).

The engine order is `engine_preference` in `config.py`; the second-opinion rules are
`SECOND_OPINION_CHOICES` and `SECOND_OPINION_PREFERENCE` in `pipeline.py`. Force one engine with
`--engine` or `RECEIPT_ENGINE=tesseract`; turn the second opinion off with
`RECEIPT_SECOND_OPINION_ENGINE=none`. The result's `ocr.engine` shows e.g. `paddleocr+tesseract`
when both were used.

## Compare engines and models (find the best one)

```
python benchmark.py                                              # every available engine
python benchmark.py --engines paddleocr+tesseract --sroie 200 --synthetic 0   # 200 real public receipts
python benchmark.py --engines paddleocr paddleocr_server paddleocr+tesseract tesseract   # only these
python benchmark.py --gemini-models gemini-3.8-flash gemini-3.5-flash-lite
python benchmark.py --synthetic 30 --cord 50                     # add 50 CORD receipts
python benchmark.py --ocr-lines-dir data/CORU_OCR_test           # Arabic-English OCR lines (CER)
```

It runs each engine on the same data and writes `outputs/benchmark/report.md` with accuracy per dataset
and language, item accuracy, speed, and a recommendation (most accurate, best offline, fastest).

| Dataset | Labels | How to get it |
|---|---|---|
| synthetic | everything | generated automatically (`--synthetic N`) |
| real | merchant, date, total, currency, category, optional items and merchant aliases | your photos + `samples/real/labels.csv` (four real receipts are included) |
| sroie | merchant, date, total (currency not scored) | `--sroie N`: real scanned shop receipts from Malaysia (English, ICDAR 2019, CC BY 4.0), downloaded from Hugging Face; needs `pip install datasets` |
| CORD-v2 | total, items (Indonesian receipts) | `pip install datasets`, then `--cord 50` (downloads from Hugging Face) |
| CORU / ReceiptSense OCR | text lines (Arabic + English receipts) | download `OCR/test.zip` from <https://huggingface.co/datasets/abdoelsayed/CORU>, unzip, pass `--ocr-lines-dir` |

The **real** dataset decides the recommendation once it has at least 10 labelled receipts; below that,
the report warns that the ranking leans on synthetic data. The CORU loader accepts `<image>.txt` files or
a labels file with filename and text columns; its exact format was not visible from here, so check the
"Dataset notes" in the report and adapt `load_ocr_lines()` in `benchmark.py` if it finds nothing.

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

Full integration guide (contract, Flutter example, Docker, configuration): **[INTEGRATION.md](INTEGRATION.md)**.

```
pip install -r requirements-api.txt
uvicorn receipt_pipeline.api:app --host 0.0.0.0 --port 8000 --workers 1
```

```
curl http://localhost:8000/health
curl -F "file=@receipt.jpg" "http://localhost:8000/scan?engine=auto&check_duplicates=true"
curl -X POST http://localhost:8000/confirm -H "Content-Type: application/json" \
     -d '{"receipt_id": "3f9a1c2b7d4e", "merchant": "Carrefour", "total": 250.5, "date": "2026-03-14"}'
curl http://localhost:8000/history
```

How the app should use it:

1. Upload the photo to `POST /scan` and show a progress indicator (scans take a few seconds on a CPU
   server; the first one after start-up waits for the models unless `/health` says warm-up is done).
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
000_en_clean.png   en    tesseract Misr Petroleum       2025-11-07 2332.16 EGP    Transport & Fuel 3     match     yes    1428
001_ar_clean.png   ar    tesseract Raya                 2025-07-17 927.96 EGP     Shopping & Elec… 2     match     no     1601
002_mixed_clean.p… mixed tesseract Metro Market         2025-08-17 528.08 EGP     Groceries        6     match     no     862
003_en_heavy.png   en    tesseract 1: 0-6 YAL-Nour. Ma… -          259.92 EGP     Groceries        1     mismatch  yes    7062
004_ar_heavy.png   mixed tesseract Po Og                -          61.00 EGP      Groceries        2     mismatch  yes    6664
005_mixed_heavy.p… mixed tesseract Metro Market         2020-03-17 574.82 EGP     Groceries        1     mismatch  yes    9142

  Totals matching ground truth: 5/6

== 3. Duplicate detection demo ==
  The user confirmed 000_en_clean.png -> saved as transaction #1.
  Re-scanning the same photo -> POSSIBLE DUPLICATE of transaction #1 (strong, reasons: same_image (hash distance 0), same_total, same_date, similar_merchant (1.00)).
```

Notice that every receipt with a wrong field has `review = yes`: the app would ask the user to check it.
Without Tesseract the same command shows `sidecar` in the engine column and 6/6 totals (parsing only).

A real JSON result (`outputs/demo_results/002_mixed_clean.json`, items, OCR lines and engines shortened):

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
    "category": {"value": "Groceries", "value_ar": "بقالة وسوبر ماركت", "confidence": 0.9, "matched_keywords": ["merchant:Metro Market"], "needs_review": false},
    "subtotal": {"value": 487.61, "confidence": 0.833},
    "tax": {"value": 64.85, "confidence": 0.834},
    "service": {"value": null, "confidence": 0.0},
    "discount": {"value": 24.38, "confidence": 0.836}
  },
  "items": [
    {"name": "youl سكن", "quantity": 1.0, "unit_price": 30.0, "line_total": 30.0, "confidence": 0.849, "raw_line": "30.00 1 x 30.00 youl سكن"}
  ],
  "consistency": {"status": "match", "items_sum": 487.61, "expected_total": 528.08, "difference": 0.0, "explanation": "Items add up to 487.61, subtotal is 487.61 (OK). subtotal + tax + service - discount = 528.08, total is 528.08 (OK)."},
  "duplicate_check": {"is_possible_duplicate": false, "matches": []},
  "review_required": false,
  "review_reasons": [],
  "ocr": {"engine": "tesseract", "engines_tried": [{"name": "gemini", "available": false, "reason": "no API key: set GEMINI_API_KEY to use Gemini (cloud)"}, "...", {"name": "tesseract", "available": true, "reason": "Tesseract 5.3.4, languages ara+eng"}],
          "variant": "gray_clahe", "mean_confidence": 0.878,
          "lines": [{"text": "Metro Market", "confidence": 0.96, "bbox": [292, 62, 707, 106]}]},
  "timings_ms": {"load": 13, "preprocess": 121, "ocr": 653, "parse": 69, "categorize": 0, "consistency": 0, "duplicates": 0, "total": 862},
  "warnings": ["Receipt edges not detected clearly; using the whole photo."],
  "errors": [],
  "pipeline_version": "1.4.0"
}
```

All header fields and item prices are right and the arithmetic checks pass, so no review is needed. The
Arabic item names are still misread by Tesseract (for example "سكر أبيض" became "youl سكن"): use Gemini
or another engine if readable item names matter (compare them with `benchmark.py`).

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
| Paddle install errors (no matching distribution, CPU instruction errors) | paddlepaddle has no wheel for your Python/OS | Use Python 3.10/3.11 in a separate venv, or skip PaddleOCR (Tesseract is used instead) |
| PaddleOCR takes 30–60 s per receipt | paddlepaddle 3.3 forces oneDNN off (CPU bug) | `pip install "paddlepaddle<3.3"`; `python check_setup.py` then shows `oneDNN=on`. Or use a GPU |
| PaddleOCR: "ConvertPirAttribute2RuntimeAttribute not support" | oneDNN forced on with paddlepaddle 3.3 | Remove `RECEIPT_PADDLE_ENABLE_MKLDNN=true`; `auto` avoids it and recovers by itself |
| "This looks like an iPhone HEIC photo" | HEIC is not supported by default | `pip install pillow-heif`, or set the iPhone camera to "Most Compatible" (JPG) |
| Windows: file not found with Arabic or spaces in the path | Unquoted paths in the terminal | Put the path in quotes: `python demo.py --image "C:\Users\me\Desktop\فاتورة 1.jpg"` |
| `sqlite3.OperationalError: database is locked` | Two programs writing `outputs/history.sqlite` at once (e.g. API + script) | Stop one of them, or set `RECEIPT_DUPLICATE_DB_PATH` to a separate file for experiments |
| Colab: files and installs gone | Colab sessions reset after inactivity | Re-run the setup cells; download results with `python make_zip.py --include-outputs` |
| "Gemini rejected the API key (HTTP 403)" / "Google Cloud Vision rejected the API key" | Wrong key, or the API is not enabled / billing is off (Vision) | Create a new key; for Vision enable "Cloud Vision API" and billing in the Google Cloud console |
| "Gemini endpoint or model not found (HTTP 404)" | The model name changed or was retired | Set `RECEIPT_GEMINI_MODEL` to a current model from <https://ai.google.dev/gemini-api/docs/models> |
| "quota or rate limit reached (HTTP 429)" | Too many requests on the free tier | Wait a minute, run the benchmark with fewer receipts, or use a paid key |
| Results say `engine: tesseract` although a key is set | The cloud call failed and auto mode fell back | Read the `warnings` in the JSON: they contain the cloud error |
| Scans of good photos still need review | Ambiguous dates (e.g. 03/04/2026) and missing currency are flagged on purpose | Expected; the user confirms with one tap. Tune thresholds in `config.py` if needed |

## 9. Known limitations and what to expect

* **Arabic-Indic digits (٠١٢٣…)**: PaddleOCR's Arabic model reads them as look-alike Latin letters
  ("٧٫٥٧" → "Y,oY"), so synthetic Arabic receipts printed with them score low on totals (~17%). Most
  Egyptian printed receipts, including all four real ones here, use Western digits (265.18) and are not
  affected. Wrong totals on such receipts are flagged for review, not saved silently.
* **Arabic is harder than English** for Tesseract, especially bold/double-size total lines on
  right-to-left receipts and long Arabic item names.
* **Very faded thermal paper, crumpled or strongly curved receipts and motion blur** lose digits. The
  arithmetic checks (subtotal + tax = total, cash − change = total) catch many of these and send them to
  review, but they cannot invent a missing digit.
* **Handwritten receipts** are not supported.
* **Multi-column layouts** (two columns of items) and **long receipts that need several photos** are not
  handled; the pipeline expects one photo of a single-column receipt.
* Item extraction is weaker than header extraction. Two layouts are supported: one line per item, and
  the Egyptian-supermarket layout where the name is on one line and the prices and barcode on the next.
  With Tesseract the prices are usually right but Arabic item names are often garbled.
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
├── demo.py, evaluate.py, benchmark.py, check_setup.py, make_zip.py
├── download_datasets.py         saves public labelled receipts (SROIE, CORD) to samples/public/
├── receipt_pipeline/            the library (pipeline.py orchestrates everything)
│   ├── ocr/                     engines (Tesseract, EasyOCR, PaddleOCR, Gemini, Cloud Vision) + registry
│   ├── llm_fields.py            merges Gemini's fields with the rule-based results
│   └── parsing/                 keywords, amounts, dates, currency, merchant, items, language
├── synthetic/                   receipt generator + noise
├── samples/real/                4 real labelled receipts (+ where to put yours)
├── INTEGRATION.md               how the rest of the app calls this module
├── pyproject.toml, Dockerfile   install as a package / run as a container
└── tests/                       222 offline tests (pytest; tests/fixtures = typed text of the real receipts)
```
