# Integrating the receipt scanner into Masroofy

This module turns a receipt photo into a draft transaction. It never saves
anything by itself: the app shows the draft, the user fixes what is flagged,
and only then is the transaction saved (`/confirm`).

```
Mobile app ──photo──► POST /scan ──► JSON draft ──► review screen ──► POST /confirm ──► saved transaction
```

There are two ways to plug it in. Pick one.

| Option | When to use it |
|---|---|
| **A. REST service** (`receipt_pipeline/api.py`) | The backend is not Python, or you want OCR on its own server. Recommended. |
| **B. Python import** (`from receipt_pipeline import ReceiptPipeline`) | The backend is already Python (Django, Flask, FastAPI). |

---

## A. REST service

### Run it

```bash
# 1. System program (Ubuntu / Colab). macOS: brew install tesseract tesseract-lang
sudo apt-get install -y tesseract-ocr tesseract-ocr-ara

# 2. Python packages
pip install -r requirements-core.txt -r requirements-ocr.txt -r requirements-api.txt
#    or, as a package:  pip install -e ".[ocr,api]"

# 3. Start (one worker: each worker loads its own OCR models, ~1 GB RAM)
uvicorn receipt_pipeline.api:app --host 0.0.0.0 --port 8000 --workers 1
```

Or with Docker: `docker build -t masroofy-receipts . && docker run -p 8000:8000 masroofy-receipts`
(the Dockerfile was written for this but not built in our test environment).

At startup the server loads PaddleOCR and Tesseract in the background
(15-60 s the first time, because PaddleOCR downloads its models once).
`GET /health` shows `"warmup": {"state": "done", ...}` when it is ready.
Scans sent before that still work; they just wait for the models.

### Endpoints

| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/health` | – | version, warm-up state, which OCR engines are installed |
| POST | `/scan?engine=auto&check_duplicates=true` | multipart `file` (JPG/PNG/WEBP, max 15 MB) | the JSON draft below |
| POST | `/confirm` | JSON `{receipt_id, merchant?, date?, total?, currency?, category?}` | `{transaction_id, receipt_id}` |
| GET | `/history?limit=50` | – | recently confirmed transactions |

Errors always come back as `{"error": {"en": "...", "ar": "..."}}` (400 bad image or
engine name, 404 unknown `receipt_id`, 500 unexpected). No stack traces are sent.

### Examples

```bash
curl -F "file=@samples/real/konafa_w_basbosa_app_2026-11-22.jpg" http://localhost:8000/scan
curl -X POST http://localhost:8000/confirm -H "Content-Type: application/json" \
     -d '{"receipt_id": "a1b2c3d4e5f6", "total": 119.99, "category": "Dining & Cafes"}'
```

Flutter / Dart (package `http`):

```dart
final request = http.MultipartRequest('POST', Uri.parse('$baseUrl/scan'))
  ..files.add(await http.MultipartFile.fromPath('file', imagePath));
final response = await http.Response.fromStream(await request.send());
final draft = jsonDecode(utf8.decode(response.bodyBytes));   // utf8: keeps Arabic readable
final total = draft['fields']['total']['value'];             // may be null
final mustReview = draft['review_required'] as bool;
```

Scanning takes about 3-15 s on a CPU server (PaddleOCR + Tesseract). Show a
progress indicator and set the HTTP timeout to at least 60 s.

---

## B. Python import

```python
from receipt_pipeline import PipelineConfig, ReceiptPipeline
from receipt_pipeline.duplicates import get_store

pipeline = ReceiptPipeline(PipelineConfig.from_env())   # create ONCE, reuse (models stay loaded)
pipeline.warm_up()                                       # optional: load models at startup

result = pipeline.scan(image_bytes_or_path)              # never raises
draft = result.to_dict()                                 # the JSON contract below

# after the user reviewed the draft:
transaction_id = get_store().confirm_transaction(result.receipt_id, {"total": 119.99})
```

`scan()` accepts a file path, raw bytes, a PIL image or a numpy array. One
`ReceiptPipeline` scans one image at a time (it has an internal lock), so it
is safe to share between request threads.

---

## The JSON draft (contract)

Real output for `samples/real/konafa_w_basbosa_app_2026-11-22.jpg` (OCR lines shortened):

```json
{
  "receipt_id": "a1b2c3d4e5f6",
  "status": "ok",
  "language": "en",
  "fields": {
    "merchant": {"value": "Konafa w basbosa", "confidence": 0.726, "source": "header_line", "needs_review": false},
    "date":     {"value": "2026-11-22", "time": "02:07", "confidence": 0.895, "source": "numeric_dmy", "needs_review": false},
    "total":    {"value": 119.99, "confidence": 0.95, "source": "keyword:total egp+crosscheck", "needs_review": false},
    "currency": {"value": "EGP", "confidence": 0.95, "source": "detected", "needs_review": false},
    "category": {"value": "Dining & Cafes", "value_ar": "مطاعم وكافيهات", "confidence": 0.75,
                 "matched_keywords": ["merchant_type:konafa"], "needs_review": false},
    "subtotal": {"value": 80.0, "confidence": 0.834},
    "tax":      {"value": null, "confidence": 0.0},
    "service":  {"value": 8.0, "confidence": 0.836},
    "discount": {"value": null, "confidence": 0.0}
  },
  "items": [
    {"name": "konafa creamy Promotion", "quantity": 2.0, "unit_price": 40.0, "line_total": 80.0,
     "confidence": 0.697, "raw_line": "2x konafa creamy Promotion EGP 80.00"}
  ],
  "consistency": {
    "status": "match", "items_sum": 80.0, "expected_total": 119.99, "difference": 0.0,
    "explanation": "Items add up to 80.00, subtotal is 80.00 (OK). subtotal + tax + service + fees - discount = 119.99, total is 119.99 (OK)."
  },
  "duplicate_check": {"is_possible_duplicate": false, "matches": []},
  "review_required": false,
  "review_reasons": [],
  "ocr": {"engine": "tesseract", "engines_tried": [...], "variant": "gray_clahe", "mean_confidence": 0.883, "lines": [...]},
  "timings_ms": {"load": 34, "preprocess": 185, "ocr": 531, "parse": 199, "categorize": 21, "consistency": 0, "duplicates": 0, "total": 1234},
  "warnings": [],
  "errors": [],
  "pipeline_version": "1.4.0"
}
```

### How the app should use it

* **Pre-fill the form** with `fields.*.value`. Any value can be `null` (not found).
* **Highlight** every field whose `needs_review` is `true`.
* If `review_required` is `true`, show `review_reasons` (each has `en` and `ar` text) and
  do not allow a one-tap save.
* If `duplicate_check.is_possible_duplicate` is `true`, ask "Did you already add this receipt?".
* `status`: `ok` (fields found), `partial` (some missing), `failed` (nothing readable or no OCR
  engine; let the user type the transaction by hand). These all come back as HTTP 200 with the
  same JSON shape. Only a file that is not an image at all (or is too big) gets HTTP 400.
* `items` are optional extras for a "details" view; the transaction itself needs only
  merchant, date, total, currency, category.
* Delivery and small-order fees are included in the arithmetic check but are not separate
  fields; the total is always the amount actually paid.
* `ocr.lines[].bbox` is `[x1, y1, x2, y2]` in the uploaded image's pixels (for drawing boxes).

### Categories

`category.value` is always one of these keys (`value_ar` is the Arabic label):

| Key | Arabic |
|---|---|
| Groceries | بقالة وسوبر ماركت |
| Dining & Cafes | مطاعم وكافيهات |
| Transport & Fuel | مواصلات ووقود |
| Health & Pharmacy | صحة وصيدلية |
| Utilities & Telecom | فواتير واتصالات |
| Shopping & Electronics | تسوق وإلكترونيات |
| Clothing | ملابس |
| Entertainment | ترفيه |
| Education | تعليم |
| Other | أخرى |

If the app uses different category ids, map these keys once in the backend.

---

## Configuration (environment variables)

Every option in `receipt_pipeline/config.py` can be set as `RECEIPT_<NAME>`:

| Variable | Default | Meaning |
|---|---|---|
| `RECEIPT_ENGINE` | `auto` | `auto` = PaddleOCR, then Tesseract, then EasyOCR |
| `RECEIPT_SECOND_OPINION_ENGINE` | `auto` | PaddleOCR is checked by Tesseract; `none` = faster, less accurate |
| `RECEIPT_PADDLE_ENABLE_MKLDNN` | `auto` | oneDNN speed-up; auto-off on paddlepaddle 3.3 (crash bug) |
| `RECEIPT_PADDLE_CPU_THREADS` | `0` | 0 = all cores (max 8) |
| `RECEIPT_PADDLE_GENERAL_FALLBACK` | `1` | let PaddleOCR's general model fill fields still missing after the Arabic model and Tesseract |
| `RECEIPT_PADDLE_REC_MODEL` | `arabic_PP-OCRv5_mobile_rec` | recognition model; `general` = PaddleOCR's English/Chinese model (cannot read Arabic) |
| `RECEIPT_PADDLE_DET_MODEL` | `PP-OCRv5_mobile_det` | `PP-OCRv5_server_det` = slower, sometimes more accurate |
| `RECEIPT_USE_GPU` | `auto` | PaddleOCR uses the GPU when `paddlepaddle-gpu` is installed and sees one (README "Run on a GPU") |
| `RECEIPT_DUPLICATE_DB_PATH` | `outputs/history.sqlite` | where scans and confirmed transactions are stored |
| `RECEIPT_MAX_FILE_MB` | `15` | upload size limit |
| `RECEIPT_API_WARMUP` | `1` | `0` = do not preload models at server start |

The built-in SQLite history is enough for the demo. In the full app, keep the
transactions in the main database: call `/scan`, save what the user confirms in
your own tables, and pass `check_duplicates=false` if your backend does its own
duplicate check.

## Privacy

Receipts stay on your server: the final setup (PaddleOCR + Tesseract) runs fully
offline after the first model download. The Google engines in the code are off
unless an API key is set.
