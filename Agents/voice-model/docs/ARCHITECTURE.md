# Architecture

## Data flow

```
  phone: Android SpeechRecognizer (ar-EG)
  text + other guesses + confidence ──┐        typed text ──┐
                                      ▼                     │
                 ┌──────────────┐◄──────────────────────────┘
                 │ pipeline.py  │  process_text: best recognizer guess, timings per stage
                 └──────┬───────┘
                        ▼
                 ┌──────────────┐
                 │ extractor.py │  rules only; records field_sources
                 └──────┬───────┘
                        ▼
        ┌───────────────────────────────┐
        │ rule_extractor.py             │
        │  normalize.py  (text cleanup) │
        │  currency.py   (EGP, USD...)  │
        │  rules: payment method        │
        │  dates.py      (امبارح, 5/11) │
        │  merchants.py  (gazetteer)    │
        │  numbers.py    (amount)       │
        │  categories.py (keywords)     │
        │   └ category_model.py (model, │
        │     only if no keyword/shop)  │
        └───────────────┬───────────────┘
                        ▼
                 ExpenseDraft (schemas.py): values + confidence + needs_review + warnings + timings
                        ▼
        CLI (cli.py) · REST API (api.py)
                        ▼   user reviews / edits
                 POST /v1/expenses/confirm ──► storage.py (SQLite: transactions + corrections)
```

## Job of each module

| module | job | why it exists |
|---|---|---|
| `config.py` | settings from `.env` with safe defaults, Cairo timezone helper | one place to change behaviour; never crashes on missing keys |
| `schemas.py` | pydantic models: `ExpenseDraft`, `ConfirmRequest`, `ConfirmedTransaction` | the JSON contract with the mobile app, auto-documented in Swagger |
| `normalize.py` | digits → 0-9, remove diacritics, unify alef, split glued tokens, tokenize, language detection | one canonical spelling, so dictionaries stay small |
| `fuzzy.py` | string similarity (rapidfuzz, or identical pure-Python formula) | typo-tolerant merchant matching without a hard dependency |
| `numbers.py` | digits, English/Arabic number words, fractions, choosing the money amount | amounts are said in many ways and sentences have other numbers |
| `currency.py` | currency words → ISO code + token spans | strongest clue for which number is money |
| `dates.py` | relative/absolute dates and times with explicit `now` | deterministic tests; Egyptian conventions (d/m, weekdays) |
| `merchants.py` | gazetteer (100 merchants, 3 scripts), ambiguity rules, fuzzy, pattern | canonical names for reports and budgets |
| `categories.py` | keyword classifier with documented precedence | explicit words beat merchant defaults |
| `category_model.py` | trained TF-IDF + logistic regression category model, run in pure Python from JSON | a category when no keyword or merchant gives one, instead of "other" |
| `rule_extractor.py` | runs the modules in order, builds confidence + review flags | the free, offline, deterministic baseline |
| `extractor.py` | runs the rules on one sentence, records where each field came from | one small entry point for the pipeline |
| `pipeline.py` | `process_text` with timings; picks among the recognizer's guesses | every interface calls the same code |
| `storage.py` | SQLite save/list, correction statistics | "how often users correct a field" from real use |
| `api.py`, `cli.py` | interfaces | mobile app, teammates |

## Order inside the rule extractor (and why)

1. **currency** first — its token positions tell `numbers.py` which number is money.
2. **payment method** — so "فودافون كاش" is not taken as the merchant Vodafone, and "كارت شحن" (top-up card) is not taken as paying by card.
3. **date/time** — so "5" in "5 نوفمبر" or "3" in "الساعة 3" is never the amount.
4. **merchant (gazetteer)** — so digits inside names ("19011", "Route 66") are not amounts.
5. **amount** — scores all remaining numbers.
6. **merchant pattern/fuzzy** — only if the gazetteer found nothing.
7. **category** (keyword → merchant default → trained model, see `categories.classify`), **transaction type**, **note** (left-over words).

## Fallback matrix

| situation | what happens | where |
|---|---|---|
| recognizer guesses disagree (e.g. "١٥٠" vs "١٥") | the guess the rules understand best is used, warning added | `pipeline._pick_hypothesis` |
| recognizer unsure (`speech_confidence` < 0.5) | `amount` added to `needs_review`, warning added | `pipeline._flag_low_speech_confidence` |
| no `tzdata` on Windows | fixed UTC+02:00 with a warning | `config.get_timezone` |
| no `rapidfuzz` | pure-Python version of the same formula | `fuzzy.py` |
| no keyword and no merchant for the category | the trained model guesses; below probability 0.3 → "other"; below 0.8 → `needs_review` | `categories.classify`, `category_model.py` |
| category model file missing or broken | one warning, categories from keywords and merchants only | `category_model.load_model` |
| `CATEGORY_MODEL=0` | the model is not used | `extractor.extract` |
