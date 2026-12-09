# Using the voice service from the Backend

How the Spring Boot backend (`Backend/`) uses this service, how to run the two together, and what the app sends
and gets back. The service's own API is in [docs/API.md](docs/API.md).

## Who does what

```
phone                              Backend (Spring Boot)                       voice service (this folder)
─────                              ─────────────────────                       ───────────────────────────
speech recognizer (ar-EG)
  → text, other guesses,  ──POST /api/v1/voice-expenses/parse-text──→  POST /v1/expenses/parse-text
    confidence                     (checks the request, passes it on)          text → draft (nothing saved)
                          ←──────── draft, passed through unchanged ─────────
user reviews the draft
  → draft + corrections   ──POST /api/v1/voice-expenses/confirm─────→  POST /v1/expenses/confirm
    + account                      saves the transaction in PostgreSQL ←──      final values (+ a copy in
                                   (same rules as Add Expense)                  its SQLite, for accuracy
                                                                                reports and retraining)
```

- **The phone** turns speech into text. This service has no speech model.
- **The voice service** turns text into a draft: amount, currency, merchant, category, date, time, payment
  method, note, and which fields the user must check (`needs_review`). It never decides what is saved.
- **The backend** is the only thing the app talks to. It checks the user, the account and the request, calls the
  voice service, and saves the transaction in PostgreSQL. The voice service is never exposed to the internet.

Backend code: `controller/VoiceExpenseController.java`, `service/VoiceServiceClient.java` (HTTP calls),
`service/VoiceExpenseService.java` (draft → transaction), `config/VoiceServiceProperties.java`.

## 1. Run the voice service

**Locally** (from `Agents/voice-model`):

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn voice_expense.api:app --port 8000               # Swagger UI: http://localhost:8000/docs
```

**With Docker:**

```bash
docker build -t masroofy-voice .
docker run -p 8000:8000 -v voice-data:/data masroofy-voice
```

Keep the `/data` volume: it holds `expenses.db`, every confirmed expense with its sentence and the user's
corrections. That file is what `eval/confirmed_report.py` measures and what the category model is retrained on
(`training/category_classifier/README.md`). It contains users' own sentences: treat it as personal data.

Check it: `curl http://localhost:8000/health` →
`{"status":"ok","extractor_mode":"hybrid","llm_provider":"none","llm_available":false,...}`.

## 2. Point the backend at it

One setting, in `Backend/src/main/resources/application.yml`:

```yaml
app:
  voice:
    url: ${VOICE_SERVICE_URL:http://localhost:8000}
    connect-timeout: 5s
    read-timeout: 40s     # the rules answer in milliseconds; the optional LLM may take two tries of 15 s
```

| where the backend runs | `VOICE_SERVICE_URL` |
|---|---|
| on your machine, service on your machine | nothing (default `http://localhost:8000`) |
| docker compose (below) | `http://voice-model:8000` |
| Render / Railway private service | its internal address; a bare `host:port` works, `http://` is added |

**Docker compose:** `Backend/docker-compose.yml` does not start the voice service yet. Add it next to
`sms-model`:

```yaml
  # The voice service (Agents/voice-model): text → draft expense. Rules only unless an LLM is configured.
  voice-model:
    build:
      context: ../Agents/voice-model
    image: masroofy-voice-model:local
    restart: unless-stopped
    environment:
      LOG_LEVEL: ${VOICE_MODEL_LOG_LEVEL:-INFO}
      CORS_ALLOWED_ORIGINS: ""          # only the backend calls it
    volumes:
      - voice-data:/data                # confirmed expenses (expenses.db): keep it
    ports:
      - "127.0.0.1:${VOICE_MODEL_PORT:-8002}:8000"   # Swagger UI on this machine only
```

then, in the `backend` service, add `VOICE_SERVICE_URL: http://voice-model:8000` under `environment`, and
`voice-data:` under the top-level `volumes`. Like the SMS model, the backend starts without it; only the voice
endpoints answer 503.

## 3. The endpoints the app calls

All need the user's token (`Authorization: Bearer …`). Swagger: `/swagger-ui.html`, tag "Voice entry".

### `GET /api/v1/voice-expenses/health`
The voice service's `/health`, passed through. Use it to show "voice entry unavailable" early.

### `POST /api/v1/voice-expenses/parse-text`

Backend request (camelCase); the backend renames the fields for the voice service (snake_case):

```json
{
  "text": "دفعت ١٥٠ جنيه في اوبر امبارح",
  "source": "speech",
  "alternatives": ["دفعت ١٥ جنيه في اوبر امبارح"],
  "speechConfidence": 0.87,
  "referenceTime": "2026-12-10T14:00:00+02:00"
}
```

| field | required | rules (checked by the backend) | meaning |
|---|---|---|---|
| `text` | yes | not blank, ≤ 2000 characters | the recognizer's best guess, or what the user typed |
| `source` | no | `typed` (default) or `speech` | `speech` → the transaction is saved with source `voice` |
| `alternatives` | no | ≤ 5, none blank; speech only | the recognizer's other guesses, best first: the service uses the one it understands best |
| `speechConfidence` | no | 0–1; speech only | the recognizer's confidence in `text`; below 0.5 the amount is flagged. Leave it out when the phone gives 0 or -1 |
| `referenceTime` | no | ISO time with offset | when the user spoke; "امبارح" is counted from it. Default: now (Africa/Cairo) |
| `extractor` | no | `rules`, `llm`, `hybrid` | override the service's mode (testing) |

The voice service itself accepts at most 1000 characters of `text`: a longer one comes back as
`VOICE_INPUT_REJECTED`.

Response: the voice service's draft, unchanged (snake_case). The fields the app uses:

```json
{
  "transaction_type": "expense", "amount": 150.0, "currency": "EGP", "merchant": "Uber",
  "category": "transport", "date": "2026-12-09", "time": null, "payment_method": "unknown", "note": null,
  "needs_review": [], "confidence": {"amount": 0.95, "category": 0.75, "...": 0.0},
  "input_source": "speech", "transcript": "دفعت ١٥٠ جنيه في اوبر امبارح",
  "expense_count": 1, "items": [ { "...the same draft...": "" } ], "warnings": [],
  "category_candidates": [ ... ], "field_sources": { ... }
}
```

- **`needs_review`**: highlight these fields; the user must check them.
- **Several expenses in one sentence** ("دفعت 200 في كارفور و 50 في اوبر"): `expense_count` is 2 and `items` holds
  one full draft per expense (200 Carrefour, 50 Uber). The top-level fields are only the first one. Show every
  item and confirm each one separately, each with its own `clientRequestId`.
- Nothing is saved by parse-text.

### `POST /api/v1/voice-expenses/confirm`

```json
{
  "clientRequestId": "6f1c0b9e-3d1a-4a57-9d55-0d3c2c8f4a10",
  "accountId": "0d9a…",
  "draft": { "...the draft (or one item of it) exactly as parse-text returned it...": "" },
  "corrections": {"amount": 160},
  "categoryKey": "dining"
}
```

| field | required | meaning |
|---|---|---|
| `clientRequestId` | yes | made by the app once per draft and sent again on Retry: a retry never saves twice (200 with the first transaction) |
| `accountId` | yes | the account the expense is paid from; its currency must match the draft's |
| `draft` | yes | the draft, unchanged. Don't edit it: put changes in `corrections` |
| `corrections` | no | only the fields the user changed, in the draft's names (`amount`, `merchant`, `date`, `payment_method`, `category`…). The voice service checks them and records which fields were corrected |
| `categoryKey` | no | the app's own category key, when the user picked one. Default: the voice service's category mapped below |

Answer: **201** with the saved transaction (`Location: /api/v1/transactions/{id}`), or **200** when this
`clientRequestId` was already saved. It is saved through the same code and rules as Add Expense / Add Income, with
source `voice` (spoken) or `text` (typed).

**Category mapping** (voice service → app key, `VoiceExpenseService.EXPENSE_CATEGORY_KEYS`); income is always
`otherIncome`:

| voice service | app key |
|---|---|
| food_dining | dining |
| groceries | groceries |
| transport, fuel, travel | transport |
| shopping, electronics, personal_care | shopping |
| bills_utilities, mobile_internet, subscriptions | bills |
| housing | rent |
| health | health |
| education, entertainment, gifts_donations, other | other |

## 4. Errors

Every error is the backend's usual `ErrorResponse`.

| HTTP | `code` | when | what the app does |
|---|---|---|---|
| 400 | `VALIDATION_FAILED` | a request rule above is broken, the amount/date is invalid after corrections, or the spoken currency is not the account's (`details` names the field) | show the field error |
| 422 | `VOICE_INPUT_REJECTED` | the voice service refused the input; its own code is in `details.voiceErrorCode` (below) and its message is kept | show the message; let the user edit or retype |
| 409 | `IDEMPOTENCY_KEY_REUSED` | the `clientRequestId` was already used for a different transaction | make a new id for each draft |
| 503 | `VOICE_SERVICE_UNAVAILABLE` | the voice service is down, too slow (over the read timeout) or answered 5xx | offer "Type manually" |

Common `voiceErrorCode` values: `empty_text`, `speech_fields_without_speech` (alternatives or confidence without
`source: speech`), `validation_error` (e.g. 6 alternatives, text over 1000 characters), `amount_required` (confirm
without an amount), `invalid_correction` (e.g. currency "XX"). The full list is in [docs/API.md](docs/API.md).

## 5. Settings of the voice service

Set as environment variables (template: [.env.example](.env.example)). The defaults suit the backend.

| setting | default | for the backend |
|---|---|---|
| `EXTRACTOR_MODE` | `hybrid` | rules first; an LLM only for weak fields, and only if one is configured |
| `LLM_PROVIDER` | `none` | rules only: free, about 1 ms per sentence. With `anthropic` or `openai_compatible` (plus its key), slow answers stay under the backend's 40 s timeout |
| `REVIEW_CONFIDENCE_THRESHOLD` | `0.6` | fields below it go to `needs_review` |
| `SPEECH_REVIEW_CONFIDENCE` | `0.5` | a recognizer confidence below it flags the amount |
| `MULTI_EXPENSE` | `1` | split "200 at Carrefour and 50 on Uber" into `items` |
| `CATEGORY_MODEL` | `1` | the small trained category model (fallback and second opinion) |
| `DB_PATH` | `expenses.db` (`/data/expenses.db` in Docker) | where confirmed expenses are kept |
| `TIMEZONE` | `Africa/Cairo` | "today" / "امبارح" |
| `CORS_ALLOWED_ORIGINS` | `*` | set it empty when only the backend calls the service |

## 6. Check that it works

```bash
# voice service (Agents/voice-model)
pytest -q                                                       # all pass
curl -s -X POST http://localhost:8000/v1/expenses/parse-text \
  -H 'Content-Type: application/json' \
  -d '{"text":"دفعت ١٥٠ جنيه في اوبر امبارح","source":"speech"}'   # amount 150, Uber, transport

# backend (Backend/): the voice controller, service and client tests (no voice service needed)
mvn test -Dtest='Voice*Test'
```

Through the backend, with the stack running and a user's token in `$TOKEN`:

```bash
curl -s -X POST http://localhost:8080/api/v1/voice-expenses/parse-text \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"text":"دفعت ١٥٠ جنيه في اوبر امبارح","source":"speech","speechConfidence":0.87}'
```
