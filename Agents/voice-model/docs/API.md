# REST API

Start: `uvicorn voice_expense.api:app --reload` → Swagger UI with try-it-out at http://127.0.0.1:8000/docs

The service takes text only. Speech-to-text runs on the phone (Android `SpeechRecognizer`); the app sends
the recognizer's text to `parse-text`.

All times use Africa/Cairo. Send `reference_time` when you want relative words ("امبارح") resolved against a specific moment (tests, demos); otherwise the server's current time is used.

`GET /` redirects to the Swagger page (`/docs`).

## GET /health
```json
{
  "status": "ok", "version": "2.1.0", "extractor": "rules", "timezone": "Africa/Cairo"
}
```

## POST /v1/expenses/parse-text
Request:
```json
{"text": "صرفت 250 على groceries امبارح", "reference_time": "2026-11-20T14:00:00+02:00", "extractor": "rules"}
```
`reference_time` and `extractor` are optional. `extractor` can only be `rules` (kept so clients that send it
still work); `llm` and `hybrid` were removed in 2.1.0 and now give 422.

**Text from the phone's speech recognizer** (voice entry: Android `SpeechRecognizer` runs on the phone and
the app sends its text here):
```json
{"text": "دفعت ١٥٠ جنيه في اوبر امبارح", "source": "speech",
 "alternatives": ["دفعت ١٥ جنيه في اوبر امبارح"], "speech_confidence": 0.87}
```
| field | default | meaning |
|---|---|---|
| `source` | `typed` | `speech` when the recognizer wrote `text`; the draft's `input_source` repeats it |
| `alternatives` | `[]` | up to 5 other recognizer guesses, best first. The rules try each one (about 1 ms each) and the guess that gives the most complete expense is used; `text` wins ties. A warning says when another guess was used |
| `speech_confidence` | none | the recognizer's confidence in `text` (0–1). Below `SPEECH_REVIEW_CONFIDENCE` (0.5) `amount` goes to `needs_review`. Ignored when another guess was used. Leave it out when the recognizer gives none (Android often reports 0 or -1: send nothing then) |

`alternatives` and `speech_confidence` with `source: typed` → 422 `speech_fields_without_speech`.

Response 200 (`ExpenseDraft`):
```json
{
  "transaction_type": "expense",
  "transaction_kind": "purchase",
  "type_words": ["صرفت"],
  "amount": 250.0,
  "currency": "EGP",
  "merchant": null,
  "category": "groceries",
  "date": "2026-11-19",
  "time": null,
  "payment_method": "unknown",
  "note": "groceries",
  "confidence": {"transaction_type": 0.9, "amount": 0.75, "currency": 0.7, "merchant": 0.6, "category": 0.85,
                 "date": 0.95, "time": 0.0, "payment_method": 0.6, "note": 0.6},
  "needs_review": [],
  "language": "mixed",
  "transcript": "صرفت 250 على groceries امبارح",
  "normalized_text": "صرفت 250 علي groceries امبارح",
  "extraction_method": "rules",
  "input_source": "typed",
  "warnings": [],
  "timings_ms": {"normalize": 0.1, "extract": 1.2, "total": 1.4},
  "reference_time": "2026-11-20T14:00:00+02:00",
  "category_candidates": [{"category": "groceries", "score": 1.0, "source": "keyword"}],
  "field_sources": {"amount": "rules", "category": "rules", "...": "rules"}
}
```

`transaction_kind` says why the money moved; the app stores only `transaction_type`.
Income: `salary`, `gift_in` ("اداني"), `transfer_in` ("بعتلي", "حولولي"), `refund`, `sale` ("بعت العربية"),
`loan_in` ("اتسلفت"), `debt_back` ("رجعلي"), `other_income`. Expense: `purchase`, `gift_out` ("اديت"),
`transfer_out` ("بعتله", "حولت"), `loan_out` ("سلفت"), `debt_repay` ("سددت", "رجعتله"), `saving` (always in
`needs_review`). `type_words` are the words that decided it (empty when nothing said it: expense by default).
A recording with several phrases ("ابويا اداني 500 واشتريت جزمة ب 300") gives one item per phrase, each with
its own type.

How the app should use it:
- Show every field in an editable form; **highlight the names in `needs_review`**.
- Show `transcript` so the user can see what was heard.
- `warnings` are for logs / a small info icon.
- `category_candidates` can feed a "did you mean" chip.

## POST /v1/expenses/confirm
Send the draft exactly as received plus only the fields the user changed:
```json
{
  "draft": { "...the ExpenseDraft from parse-text...": "" },
  "corrections": {"amount": 160, "payment_method": "card"}
}
```
Allowed correction keys: `transaction_type, amount, currency, merchant, category, date, time, payment_method, note`.

Response 201 (`ConfirmedTransaction` = the final draft + storage info):
```json
{
  "id": 12, "created_at": "2026-11-20T14:03:11+02:00",
  "user_edited_fields": ["amount", "payment_method"],
  "amount": 160.0, "payment_method": "card", "currency": "EGP", "merchant": "Uber", "category": "transport",
  "date": "2026-11-20", "...": "all other ExpenseDraft fields"
}
```
`user_edited_fields` only lists fields whose value really changed. This feeds the correction-rate metric.

## GET /v1/expenses?limit=50
List of `ConfirmedTransaction`, newest first.

## GET /v1/expenses/stats
Correction rate from real usage:
```json
{"transactions": 40, "with_at_least_one_correction": 9, "pct_with_correction": 22.5,
 "avg_fields_corrected": 0.275, "per_field": {"amount": 3, "merchant": 5, "category": 3}}
```

## Errors
Every error has the same shape:
```json
{"error_code": "empty_text", "message": "text is empty"}
```

| HTTP | error_code | when |
|---|---|---|
| 400 | `empty_text` | text is only spaces |
| 422 | `validation_error` | missing/invalid JSON fields (message lists them) |
| 422 | `speech_fields_without_speech` | `alternatives` or `speech_confidence` sent with `source: typed` |
| 422 | `invalid_reference_time`, `invalid_limit` | bad parameter |
| 422 | `amount_required` | confirm without an amount |
| 422 | `invalid_correction` | a corrected value is invalid (e.g. currency "XX") |
| 404 | `not_found` | unknown URL |
| 500 | `internal_error` | unexpected bug (please report with the message) |
