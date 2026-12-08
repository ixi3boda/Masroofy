# voice-service (Python)

Speak (or type) an expense in **Egyptian Arabic, English or a mix of both** and get a structured
**draft transaction** that the user reviews and confirms in the app.

The phone does the speech-to-text with its own speech recognizer (Android, `ar-EG`). The app sends
that text to this service, which turns it into fields. There is no speech model here.

**Backend developers:** [BACKEND.md](BACKEND.md) shows how the Spring Boot backend runs and calls this service.

```
"دفعت 150 جنيه في Uber امبارح"  →  {amount: 150.00, currency: EGP, merchant: Uber,
                                     category: transport, date: 2026-11-19, needs_review: []}
```

Graduation project — Personal Finance and Investment Mobile App, Computer and Communications Engineering,
Alexandria University, 2026–2027. This repository is the voice-entry feature: field
extraction, the review/confirm flow, a REST API for the mobile app and the evaluation tooling.

## Quick start (5 commands)

```bash
python -m venv .venv && source .venv/bin/activate        # Windows: python -m venv .venv  then  .venv\Scripts\activate
pip install -r requirements.txt
python scripts/smoke_test.py                             # → all PASS (offline, no model, no key)
pytest -q                                                # → all pass
python -m voice_expense.cli text "صرفت 250 على groceries امبارح" --now 2026-11-20T14:00
```
The last command prints amount 250, EGP, category groceries, date 2026-11-19.

## All commands

| # | command | what you get |
|---|---|---|
| 1 | `python -m venv .venv && source .venv/bin/activate` (Windows: `python -m venv .venv` then `.venv\Scripts\activate`) | isolated Python environment |
| 2 | `pip install -r requirements.txt` | everything the service needs (no model) |
| 3 | `python scripts/smoke_test.py` | 8 PASS lines, offline |
| 4 | `pytest -q` | all tests pass |
| 5 | `python -m voice_expense.cli text "صرفت 250 على groceries امبارح" --now 2026-11-20T14:00` | draft JSON + bilingual summary |
| 6 | `python eval/evaluate.py --extractor rules` | `results/<time>/report.md` |
| 7 | `python eval/recognizer_style.py` then `python eval/evaluate.py --dataset eval/dataset/recognizer_style/phrases.jsonl` (the files are generated, not kept in git) | the datasets rewritten as the phone's speech recognizer writes them (Arabic letters for brands, ١٥٠ digits), to check the rules on that style |
| 8 | `python eval/evaluate_multi.py` | several expenses per sentence |
| 9 | `python eval/confirmed_report.py` | **real usage**: accuracy / F1 / correction rate on transactions users confirmed (draft vs final) |
| 10 | `uvicorn voice_expense.api:app --reload` → http://127.0.0.1:8000/docs | REST API with Swagger |

Windows note: commands are the same except activation (`.venv\Scripts\activate`) and, if `python` is not found, use `py`.
If Arabic looks broken in the console, run `chcp 65001` or use Windows Terminal.

## What each part does

| part | files | in one sentence |
|---|---|---|
| Speech-to-text | the phone | Android's speech recognizer; the app sends its text, its other guesses and its confidence to `parse-text` |
| Normalization | `normalize.py` | ١٥٠→150, أ/إ/آ→ا, removes diacritics, splits "150ج"/"بـ150", keeps Franco words like "dafa3t" intact |
| Field extraction (rules) | `numbers.py`, `currency.py`, `dates.py`, `merchants.py`, `categories.py`, `rule_extractor.py` | offline, deterministic, ~1 ms per sentence |
| Category fallback (small model) | `category_model.py`, `data/category_model.json.gz`, `training/category_classifier/` | when no keyword or merchant gives the category, a small trained model guesses it (pure Python, no ML libraries at run time); retrain with `requirements-train.txt` |
| Field extraction (LLM, optional) | `llm_extractor.py`, `extractor.py` | Claude or any OpenAI-compatible model (incl. free local **Ollama**) for hard sentences, validated JSON, falls back to rules on any problem |
| Draft → review → confirm | `schemas.py`, `storage.py` | per-field confidence + `needs_review`; only confirmed items go to SQLite, with the fields the user corrected |
| Interfaces | `cli.py`, `api.py` | terminal, REST API for the mobile app |
| Recognizer text | `pipeline.process_text(source="speech")` | picks the recognizer guess the rules understand best, flags the amount when the recognizer was unsure (docs/API.md, docs/DECISIONS.md) |
| Evaluation | `eval/` | 100 labeled phrases (30 Arabic, 30 English, 30 mixed, 10 Franco) + 30 unseen ones + held-out and multi-expense sets, recognizer-style rewrite, metrics + Markdown report |
| Tests | `tests/`, `scripts/smoke_test.py` | 500+ offline tests and a 10-second smoke test |

Data you can edit without code: `voice_expense/data/merchants.json` (100 merchants with Latin/Arabic/Franco
aliases) and `voice_expense/data/categories.json` (18 categories with keywords).

## Using it from Python

```python
from voice_expense import process_text
d = process_text("اشتريت شاحن من B.Tech بألف وخمسمية جنيه", now="2026-11-20T14:00")
print(d.amount, d.merchant, d.category, d.needs_review)     # 1500.00 B.Tech electronics []
d = process_text("دفعت ١٥٠ جنيه في اوبر امبارح", source="speech",          # text from the phone's recognizer
                 alternatives=["دفعت ١٥ جنيه في اوبر امبارح"], speech_confidence=0.87)
```

## Settings (.env)

Copy `.env.example` to `.env`. Everything has a safe default; the most useful settings:

| setting | default | meaning |
|---|---|---|
| `EXTRACTOR_MODE` | `hybrid` | `rules`, `llm`, `hybrid` (rules first, LLM only when unsure) |
| `LLM_PROVIDER` | `none` | `anthropic` or `openai_compatible` |
| `SPEECH_REVIEW_CONFIDENCE` | `0.5` | phone speech recognizer confidence below this flags the amount (parse-text with `source: speech`) |
| `MULTI_EXPENSE` | `1` | split one sentence with several expenses into one draft each (see below) |

### Several expenses in one sentence

"دفعت 200 جنيه في كارفور و 50 جنيه في أوبر امبارح" gives **two** drafts. Every parse response has
`expense_count` and `items` (each item is a full draft that can be sent to `POST /v1/expenses/confirm`
on its own). The top-level fields are still the first expense, so older clients keep working.
Things said once (a date like "امبارح", a currency, "كاش") are copied to the expenses that did not say
them. A connector inside one number ("ألف و خمسمية", "two hundred and fifty") or between items with one
price ("عيش وجبنة بـ 45") does not split.

### Optional LLM

* **Claude**: `pip install -r requirements-llm.txt`, then in `.env`: `LLM_PROVIDER=anthropic`, `ANTHROPIC_API_KEY=...` (model defaults to `claude-haiku-5-5`, change with `LLM_MODEL`).
* **OpenAI**: `LLM_PROVIDER=openai_compatible`, `OPENAI_API_KEY=...`, `LLM_MODEL=gpt-4o-mini`.
* **Free and offline with Ollama**: install https://ollama.com, run `ollama pull qwen2.5:7b`, then
  `LLM_PROVIDER=openai_compatible`, `OPENAI_BASE_URL=http://localhost:11434/v1`, `OPENAI_API_KEY=ollama` (any text), `LLM_MODEL=qwen2.5:7b`.

Answers are cached in `.cache/llm/` so repeated evaluations are free (`LLM_CACHE=0` to disable).
If the key is missing, the package is missing, the call times out or the JSON is invalid, you get a
warning in the draft and the rule-based result — never a crash.

## Measured results (text mode, rules only)

Measured on 2026-11-30 (Python 3.14, 8-core CPU, no GPU). Reproduce with
`python eval/evaluate.py --extractor rules`.

| dataset | n | amount | merchant | category | date | full-record exact match | avg fields to fix | mean / p95 latency |
|---|---|---|---|---|---|---|---|---|
| `phrases.jsonl` (main) | 100 | 100% | 100% | 100% | 100% | 100% | 0.00 | 0.6 / 0.9 ms |
| `challenge_unseen.jsonl` | 30 | 100% | 100% | 100% | 100% | 100% (was 90% on 2026-11-23) | 0.00 | 0.7 / 1.2 ms |

**Read these numbers carefully.** The main dataset was written together with the rules, so 100% shows
that the rules cover the designed cases — it is an upper bound, not real-world accuracy. The 30
challenge phrases were written afterwards; the first run gave 90% (misses: an unknown restaurant, a
mall not in the gazetteer, "electricity card top-up"). Those misses led to general fixes on 2026-11-30
(venue-word merchant pattern, malls, more keywords), so **the challenge set is no longer unseen
either** and its 100% is also an upper bound. A new held-out set (ideally real user sentences) is
needed for an honest number.
Real-world numbers come from people using the app: `python eval/confirmed_report.py` compares each
draft with what the user confirmed. See docs/LIMITATIONS.md.

## Troubleshooting

| problem | fix |
|---|---|
| `ModuleNotFoundError` | activate the venv and run commands from this folder |
| smoke test says fastapi not installed | `pip install -r requirements.txt` did not finish — rerun it |
| Arabic printed as `????` (Windows) | `chcp 65001`, or Windows Terminal |
| timezone warning on Windows | `pip install tzdata` |

Spring Boot backend (saves transactions in PostgreSQL): `../backend`. How to run everything on a laptop: `../README.md`.

More: docs/TESTING_GUIDE.md · docs/ARCHITECTURE.md · docs/API.md · docs/DECISIONS.md · docs/LIMITATIONS.md

## Share with the team

From the top-level folder (one level up): `python make_zip.py` → `voice-expense-pipeline.zip`
(no virtualenvs, node_modules, build output, databases or `.env` files).
