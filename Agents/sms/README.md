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

The app does not call this service directly: it calls the backend's `POST /api/v1/sms/parse`.

## Library versions

`scikit-learn==1.7.2` is pinned because the model was saved with it; other versions may fail to load it or predict
differently. After retraining with another version, update `requirements.txt` to match.

## Tests

```bash
docker run --rm -v "$PWD":/app -w /app python:3.12-slim \
  sh -c "pip install -q -r requirements-dev.txt && python -m pytest -q"
```
