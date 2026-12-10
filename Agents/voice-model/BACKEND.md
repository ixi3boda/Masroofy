# Using the voice service from the Backend

How the Spring Boot backend (`Backend/`) uses this service, how to run the two together, and what the app sends
and gets back. The service's own API is in [docs/API.md](docs/API.md); the backend's contract is the "Voice entry"
section of [Backend/README.md](../../Backend/README.md) and Swagger (tag **Voice**).

## Who does what

```
phone                              Backend (Spring Boot, :8080)                voice service (this folder)
─────                              ────────────────────────────                ───────────────────────────
speech recognizer (ar-EG)
  → text, other guesses,  ──POST /api/v1/voice/parse──────────→  POST /v1/expenses/parse-text
    confidence (or typed text)      checks the request, adds the user's        text → draft (nothing saved)
                                    "now", forces the rules extractor
                          ←──────── cleaned draft (camelCase, the app's  ←──── draft (snake_case,
                                    category keys). Nothing stored             the service's categories)
user reviews the draft
  → the final values      ──POST /api/v1/voice/confirm────────→  (not called)
    + account                       saves the transaction in PostgreSQL,
                                    same code and rules as Add Expense,
                                    source "voice"
```

- **The phone** turns speech into text. This service has no speech model.
- **The voice service** turns text into a draft: amount, currency, merchant, category, date, time, payment method,
  note, and which fields the user must check (`needs_review`). It never decides what is saved.
- **The backend** is the only thing the app talks to. It checks the user and the request, calls the voice service,
  cleans and maps the draft, and saves the confirmed transaction in PostgreSQL. The voice service is never exposed
  to the internet.

The backend calls **only** `POST /v1/expenses/parse-text`, always with `extractor: "rules"` (no LLM, the same answer
every time, about 1 ms). It never calls this service's `confirm`, `GET /v1/expenses` or `stats`, so this service's
SQLite (`expenses.db`) stays empty when it runs behind the backend. See [§7](#7-what-the-backend-does-not-use).

Backend code (`Backend/src/main/java/com/masroofy/backend/`):

| file | role |
|---|---|
| `controller/VoiceController.java` | `POST /api/v1/voice/parse` and `/confirm` (HTTP only) |
| `service/VoiceService.java` | checks the speech fields, calls the client, cleans the draft, maps the categories; confirm saves through `TransactionService` |
| `voicemodel/VoiceModelHttpClient.java` | the HTTP call: snake_case body, error mapping, one retry on a broken connection |
| `voicemodel/VoiceText.java`, `VoicePrediction.java` | what is sent to / read from `parse-text` |
| `dto/request/VoiceParseRequest.java`, `dto/response/VoiceParseResponse.java` | the app-facing request and draft |
| `config/VoiceModelProperties.java`, `VoiceModelConfig.java` | URL and timeouts (`app.voice-model.*`) |

## 1. Run the voice service

**With the rest of the stack (normal case):** `Backend/docker-compose.yml` already has a `voice-model` service built
from this folder. From `Backend/`:

```bash
docker compose up -d --build        # PostgreSQL, SMS model, voice model, backend
curl http://localhost:8002/health   # the voice service, from your machine only
```

It runs with `EXTRACTOR_MODE=rules`, `LLM_PROVIDER=none` and `CORS_ALLOWED_ORIGINS=""` (only the backend calls it).
Compose mounts no named volume: `/data` gets the image's anonymous volume, which stays empty because the backend
never writes to the SQLite. Its Swagger UI is at
http://localhost:8002/docs (port from `VOICE_MODEL_PORT` in `Backend/.env`, default 8002).

**On its own** (from `Agents/voice-model`):

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn voice_expense.api:app --port 8002               # the backend's default URL; Swagger UI: http://localhost:8002/docs
```

Check it: `curl http://localhost:8002/health` →
`{"status":"ok","version":"2.0.0","extractor_mode":"hybrid","llm_provider":"none","llm_available":false,...}`.

## 2. Point the backend at it

`Backend/src/main/resources/application.yml`:

```yaml
app:
  voice-model:
    base-url: ${VOICE_MODEL_URL:http://localhost:8002}
    connect-timeout: 2s
    read-timeout: 10s     # the rules answer in milliseconds; the backend never asks for the LLM
```

| where the backend runs | `VOICE_MODEL_URL` |
|---|---|
| docker compose | `http://voice-model:8000` (already set in `docker-compose.yml`) |
| on your machine (`./mvnw spring-boot:run`), service from compose or uvicorn on 8002 | nothing (default `http://localhost:8002`) |
| on your machine, service on another port | e.g. `http://localhost:8000` |

The backend starts without the voice service (`required: false` in compose): then only `POST /api/v1/voice/parse`
answers `503 VOICE_MODEL_UNAVAILABLE`, and confirm still works.

## 3. The endpoints the app calls

Both need the user's token (`Authorization: Bearer …`, verified email). Swagger: http://localhost:8080/swagger-ui.html,
tag "Voice".

### `POST /api/v1/voice/parse`

Backend request (camelCase). The backend renames the fields for this service (snake_case) and adds
`reference_time` (now, in the user's time zone, so "امبارح" is the user's yesterday) and `extractor: "rules"`.

```json
{
  "text": "دفعت ١٥٠ جنيه في اوبر امبارح",
  "source": "speech",
  "alternatives": ["دفعت ١٥ جنيه في اوبر امبارح"],
  "speechConfidence": 0.87
}
```

| field | required | rules (checked by the backend) | sent to this service as |
|---|---|---|---|
| `text` | yes | not blank, ≤ 1000 characters (this service's limit) | `text` (trimmed) |
| `source` | no | `typed` (default) or `speech` | `source` |
| `alternatives` | no | **speech only**; ≤ 5, none blank, each ≤ 1000 characters | `alternatives` (trimmed) |
| `speechConfidence` | no | **speech only**; 0–1. Leave it out when the phone gives none (Android: 0 or -1) | `speech_confidence` |

`alternatives` or `speechConfidence` with typed text is refused by the backend (400 on that field) before this
service is called. The app cannot choose `reference_time` or the extractor.

Response: the draft, **cleaned by the backend** (`VoiceService`), in camelCase. Fields the sentence does not contain
are absent.

```json
{
  "type": "EXPENSE", "amount": "150.00", "currency": "EGP", "merchant": "Uber", "categoryKey": "transport",
  "date": "2026-12-09", "transcript": "دفعت ١٥٠ جنيه في اوبر امبارح", "needsReview": [], "confidence": 0.95,
  "expenseCount": 1
}
```

| backend field | from this service's draft | what the backend does |
|---|---|---|
| `type` | `transaction_type` | `EXPENSE` or `INCOME` (also `INCOME` when the category is `income`) |
| `amount` | `amount` | string with two decimals; dropped (→ `needsReview` has `amount`) when missing, not positive or too large |
| `currency` | `currency` | upper-case 3-letter code, else dropped |
| `merchant` | `merchant` | trimmed, at most 120 characters (the transaction title limit) |
| `categoryKey` | `category` | mapped to the app's key (table below) |
| `date` | `date` | dropped (→ `needsReview` has `date`) when unreadable or in the future |
| `time` | `time` | `HH:mm` |
| `note` | `note` | trimmed, at most 1000 characters |
| `transcript` | `transcript` | top level only. For speech with alternatives: **the guess this service used**, which may differ from `text` |
| `needsReview` | `needs_review` | renamed to this API's names (`transaction_type` → `type`, `category` → `categoryKey`); `payment_method` is dropped (not a transaction field) |
| `confidence` | `confidence.amount` | one number, 0–1: the confidence in the amount |
| `expenseCount`, `items` | `expense_count`, `items` | `items` only when there are several expenses; each item is cleaned the same way |

Not passed on: `payment_method`, `language`, `normalized_text`, `extraction_method`, `input_source`, `warnings`,
`timings_ms`, `category_candidates`, `field_sources`.

- **`needsReview`**: highlight these fields; the user must check them. With `speechConfidence` below 0.5 it contains
  `amount` (in every item too); this service ignores the confidence when it used another guess.
- **Several expenses in one sentence** ("دفعت 200 في كارفور و 50 في اوبر"): `expenseCount` is 2 and `items` holds one
  draft per expense (200 Carrefour, 50 Uber). The top-level fields are the first one. Show every item and confirm each
  one separately, each with its own `clientRequestId`.
- Nothing is saved by parse.

### `POST /api/v1/voice/confirm`

The **same body and rules as `POST /api/v1/transactions`** (Add Expense / Add Income): the app sends the final values
the user reviewed, not the draft. This service is **not** called.

```json
{
  "clientRequestId": "6f1c0b9e-3d1a-4a57-9d55-0d3c2c8f4a10",
  "type": "EXPENSE",
  "amount": "150.00",
  "title": "Uber",
  "categoryKey": "transport",
  "date": "2026-12-09",
  "accountId": "0d9a…"
}
```

| field | required | meaning |
|---|---|---|
| `clientRequestId` | yes | made by the app once per draft (once per item) and sent again on Retry: a retry never saves twice |
| `type` | yes | `EXPENSE` or `INCOME` |
| `amount` | yes | positive, at most 2 decimals |
| `title` | yes | at most 120 characters; the draft's `merchant`, or what the user typed when there is none |
| `categoryKey` / `categoryId` | no | one of them, not both (the draft's `categoryKey`, or the user's pick) |
| `date` | yes | not in the future; `time` (`HH:mm`) is optional |
| `accountId` | yes | the account it is paid from / paid into |
| `note` | no | at most 1000 characters |

Answer: **201** with the saved transaction (`Location: /api/v1/transactions/{id}`, `source: "voice"`), or **200** with
the first transaction when this `clientRequestId` was already saved. The transaction is in the **account's
currency**; the backend does not compare it with the draft's `currency`, so the app should pick an account in the
spoken currency or let the user fix the amount.

**Category mapping** (this service → app key, `VoiceService.EXPENSE_CATEGORY_KEYS`); income is always `otherIncome`:

| voice service | app key |
|---|---|
| food_dining | dining |
| groceries | groceries |
| transport, fuel, travel | transport |
| shopping, electronics, personal_care | shopping |
| bills_utilities, mobile_internet, subscriptions | bills |
| housing | rent |
| health | health |
| education, entertainment, gifts_donations, other (and any new id) | other |

A new category id in [`voice_expense/data/categories.json`](voice_expense/data/categories.json) maps to `other` until
it is added to that map.

## 4. Errors

Every error is the backend's usual `ErrorResponse` (`code`, `message`, `fieldErrors`).

| HTTP | `code` | when | what the app does |
|---|---|---|---|
| 400 | `VALIDATION_FAILED` | a request rule above is broken; `fieldErrors[].field` names it (`text`, `source`, `alternatives`, `alternatives[1]`, `speechConfidence`, or a confirm field) | show the field error |
| 401 | `UNAUTHORIZED` | missing, invalid, expired or revoked token | refresh the token or log in again |
| 409 | `IDEMPOTENCY_KEY_REUSED` | confirm: the `clientRequestId` was already used for a different transaction | make a new id for each draft |
| 422 | `FX_RATE_UNAVAILABLE` | confirm: no exchange rate for the account's currency | show the message |
| 503 | `VOICE_MODEL_UNAVAILABLE` | parse: this service is down, too slow (over 10 s) or answered 5xx / something unreadable | offer "Type manually" / Add Expense |

When this service itself refuses a request (it should not: the backend checks the same rules first), the backend
answers `400 VALIDATION_FAILED` on the field this service named: `alternatives…` → `alternatives`,
`speech_confidence…` → `speechConfidence`, `speech_fields_without_speech` → `source`, anything else → `text`.

## 5. Settings of the voice service

Set as environment variables (template: [.env.example](.env.example)). Under the backend:

| setting | default | under the backend |
|---|---|---|
| `EXTRACTOR_MODE` | `hybrid` | `rules` in compose. The backend also sends `extractor: "rules"` on every call, so an LLM is never used |
| `LLM_PROVIDER` | `none` | `none` in compose; an LLM would not fit the backend's 10 s timeout anyway |
| `REVIEW_CONFIDENCE_THRESHOLD` | `0.6` | fields below it go to `needs_review` → `needsReview` |
| `SPEECH_REVIEW_CONFIDENCE` | `0.5` | a recognizer confidence below it flags the amount |
| `MULTI_EXPENSE` | `1` | split "200 at Carrefour and 50 on Uber" into `items` |
| `CATEGORY_MODEL` | `1` | the small trained category model (fallback when no keyword or merchant gives the category) |
| `TIMEZONE` | `Africa/Cairo` | only for calls without `reference_time`; the backend always sends one in the user's time zone |
| `CORS_ALLOWED_ORIGINS` | `*` | empty in compose: only the backend calls the service |
| `DB_PATH` | `expenses.db` (`/data/expenses.db` in Docker) | unused: the backend never calls confirm |

## 6. Check that it works

```bash
# voice service (Agents/voice-model)
pytest -q                                                       # all pass
curl -s -X POST http://localhost:8002/v1/expenses/parse-text \
  -H 'Content-Type: application/json' \
  -d '{"text":"دفعت ١٥٠ جنيه في اوبر امبارح","source":"speech"}'   # amount 150, Uber, transport

# backend (Backend/): voice controller, service and client tests (no voice service needed), plus
# VoiceModelIntegrationTest, which builds this folder's Dockerfile.test and calls it for real (Docker required)
./mvnw test -Dtest='Voice*Test'
```

Through the backend, with the stack running and a user's token in `$TOKEN`:

```bash
curl -s -X POST http://localhost:8080/api/v1/voice/parse \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"text":"دفعت ١٥٠ جنيه في اوبر امبارح","source":"speech","speechConfidence":0.87}'
```

On Windows, send Arabic from a file (`-d @body.json`, saved as UTF-8) or from Swagger: Git Bash and PowerShell can
garble Arabic typed on the command line.

## 7. What the backend does not use

- **`POST /v1/expenses/confirm`, `GET /v1/expenses`, `GET /v1/expenses/stats`.** Transactions are saved in PostgreSQL
  only, so this service's `expenses.db` stays empty under the backend.
- Consequence: `eval/confirmed_report.py` (accuracy on confirmed expenses) and retraining the category model on
  confirmed expenses (`training/category_classifier/export_confirmed.py`) get **no data from the app**. Feeding them
  would need the backend to send this service the draft and the user's corrections when it confirms. That is a team
  decision; it is not built.
- **The LLM** (`llm`/`hybrid` extractor): the backend always asks for `rules`.
- **`/data` and `requirements-llm.txt`**: compose builds the main `Dockerfile` (which installs the LLM packages) but
  mounts no named volume on `/data`; the backend's integration test uses the lighter `Dockerfile.test`
  (`requirements.txt` only).
