# SMS model service

Detects transaction SMS from Egyptian banks and wallets (Arabic, English, mixed) and extracts their fields.
The model (`sms_model.py`, trained file `sms_txn_model.joblib`, evaluation in `eval_report.txt`) is served over
HTTP by `sms_service/` so the backend can call it.

**The model is loaded once**, when the service starts, and stays in memory for every request
(`sms_service/model_store.py`; the container runs a single worker). The Docker build also loads it once as a check,
so an image is only produced if the model works with the pinned library versions.

## Run

With the whole stack (from `Backend/`): `docker compose up -d --build`, which starts it as `sms-model`.

Alone:

```bash
docker build -t masroofy-sms-model .
docker run -p 8001:8000 masroofy-sms-model        # Swagger UI: http://localhost:8001/docs
```

## API

`GET /health`: `{"status": "ok", "model_loaded": true, "model_loads": 1, "loaded_at": "...", ...}`.
`model_loads` stays `1` for the life of the process.

`POST /v1/sms/parse` with `{"sms": "<text, 1-2000 characters>"}`:

```json
{"is_transaction": true, "type": "debit", "amount": 38.32, "currency": "EGP", "fee": null,
 "balance_after": null, "merchant": "NADA JUICE BAR OBOUR", "channel": "card",
 "datetime": "2026-09-25T07:58:00", "account_last4": "9507", "confidence": 0.987, "reason": null}
```

`type`: debit, credit, transfer_out, transfer_in, atm_withdrawal, bill_payment, other.
`channel`: card, instapay, wallet, bank_transfer, atm, other, unknown. Invalid input → `422`.

The app does not call this service directly: it calls the backend's `POST /api/v1/sms/parse`. How the backend uses it,
the app's calls, updating the model, and reading SMS automatically on Android (Kotlin module): [BACKEND.md](BACKEND.md).

## Library versions

`scikit-learn==1.7.2` is pinned because the model was saved with it; other versions may fail to load it or predict
differently. After retraining with another version, update `requirements.txt` to match.

## Tests

```bash
docker run --rm -v "$PWD":/app -w /app python:3.12-slim \
  sh -c "pip install -q -r requirements-dev.txt && python -m pytest -q"
```

## Dataset, training and evaluation

`sms_dataset.jsonl` (one message and its expected fields per line) and `manifest.csv` (sender, category,
template, provenance per message). **Every message is AI-written**, none is a real customer's SMS:

- `fictional`: made-up senders (Pharos Pay, NileBank, ...), used to train in the `real_formats` test;
- `verified`: imitations of the formats of NBE, Banque Misr, CIB, HSBC, Vodafone Cash and Orange Cash;
- `approximate`: other Egyptian banks, wallets, lenders and apps whose wording is not public, so it is guessed:
  each sender has one consistent format.

`augment_dataset.py` made the current version from the 2,200-message one (run once; it refuses to run twice):
it removed 67 duplicate promotions, added fictional messages for the cases the model got wrong (money requests,
transfers waiting for a PIN, money that *will* be credited, card and account notices, wallet transfers to a phone
number, recharges, cashback, one-line statements), and added 103 Egyptian senders: every licensed bank, the bank
and fintech wallets, buy-now-pay-later and microfinance lenders, and shop, delivery and telecom apps (their order
messages are not transactions: the bank or wallet reports the payment). Real SMS from these senders are the best
way to replace the guessed formats.

```bash
python sms_model.py train sms_dataset.jsonl sms_txn_model.joblib       # in the Docker image above
python evaluate.py sms_dataset.jsonl manifest.csv --jobs 8              # writes eval_results.json; see eval_report.txt
```

## Results (v3)

The current model is **v3** (the v3 model plus the leading-zero rule), retrained on the rebuilt dataset of 3,707
messages from 122 senders (`sms_txn_model.joblib`). Scores from `eval_report.txt`. Four tests, from easiest to
hardest:

- **random**: 5-fold random split. Optimistic: the same templates are in training and test.
- **unseen wording**: 5-fold grouped by template, so the test wordings are never seen in training.
- **unseen sender**: leave one sender out, so the test sender's whole format is never seen in training.
- **real formats**: train on the fictional senders only, test on the 2,462 messages in real (`verified` and
  `approximate`) formats. The closest to real use.

| Metric | random | unseen wording | unseen sender | real formats |
|---|---|---|---|---|
| Transaction precision | 0.999 | 0.983 | 0.976 | 0.953 |
| Transaction recall | 1.000 | 0.985 | 0.959 | 0.924 |
| Transaction F1 | 0.999 | 0.984 | 0.968 | 0.938 |
| Non-transactions rejected | 0.998 | 0.973 | 0.962 | 0.930 |
| **Full record correct** | 0.961 | 0.763 | 0.644 | **0.394** |
| Type | 0.995 | 0.943 | 0.935 | 0.867 |
| Amount | 1.000 | 0.993 | 1.000 | 0.999 |
| Currency | 1.000 | 0.993 | 1.000 | 0.999 |
| Fee | 0.993 | 0.991 | 0.989 | 0.988 |
| Balance after | 0.997 | 0.947 | 0.930 | 0.858 |
| Merchant | 0.976 | 0.902 | 0.867 | 0.691 |
| Channel | 0.998 | 0.945 | 0.931 | 0.883 |
| Date/time | 0.999 | 0.999 | 0.999 | 0.999 |
| Card last 4 | 1.000 | 0.979 | 0.920 | 0.877 |

Full record correct by provenance:

| Provenance | random | unseen wording | unseen sender | real formats |
|---|---|---|---|---|
| `verified` (NBE, Banque Misr, CIB, HSBC, Vodafone Cash, Orange Cash) | 0.95 | 0.52 | 0.22 | 0.18 |
| `approximate` (guessed formats) | 0.98 | 0.94 | 0.94 | 0.58 |
| `fictional` | 0.95 | 0.80 | 0.72 | (training only) |

Compared with v3 on the old 2,200-message dataset, real-formats test: transaction F1 0.912 → 0.938,
non-transactions rejected 79% → 93%, merchant 50.5% → 69.1%, full record 25.5% → 39.4%.

How to read these: amount, currency and date are reliable on every test. Detecting transactions is good (F1 0.94
on formats never trained on). Merchant, type and balance are the weak fields on new formats, so the app should
let the user check them. **All messages are AI-written**, and the `approximate` senders' wording is guessed, so
these numbers are optimistic; real SMS are needed for a true measure. Per-sender scores are in `eval_report.txt`.

## Phone export (offline)

`mobile/` holds the same model for running on the phone without the server, written by
`python export_mobile.py sms_txn_model.joblib sms_dataset.jsonl mobile/`:

| File | What | Size |
|---|---|---|
| `sms_model.bin` | weights as float16, idf and intercepts as float32, column lists as int32 (little-endian) | 2.9 MB (2.2 MB gzipped) |
| `sms_model.json` | where each array is in the `.bin` (dtype, shape, byte offset), vocabularies, feature names, classes, settings | 1.6 MB (0.4 MB gzipped) |
| `parity.jsonl` | the Python model's answer for each of the 3,707 dataset messages | 1.5 MB, for tests only |

float16 halves the size and changes no answers: the export script rebuilds the model from the exported values and
stops if any of the 3,707 answers differ (largest confidence change 0.001). The rules (numbers, dates, currency,
"no fee", leading zeros, merchant spans) are code in `sms_model.py`, so a port carries them over; it is correct
when it gives every answer in `parity.jsonl` (confidence within 0.01). `tests/test_mobile_export.py` reads the
export with numpy only, as a port would, and fails if `mobile/` is older than the trained model.

After retraining: `train` → `export_mobile.py` → tests.
