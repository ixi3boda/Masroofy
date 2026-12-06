# voice-service (Python)

Speak (or type) an expense in **Egyptian Arabic, English or a mix of both** and get a structured
**draft transaction** that the user reviews and confirms in the app.

```
"دفعت 150 جنيه في Uber امبارح"  →  {amount: 150.00, currency: EGP, merchant: Uber,
                                     category: transport, date: 2026-11-19, needs_review: []}
```

Graduation project — Personal Finance and Investment Mobile App, Computer and Communications Engineering,
Alexandria University, 2026–2027. This repository is the voice-entry feature: speech-to-text, field
extraction, the review/confirm flow, a REST API for the mobile app, a web demo and the evaluation tooling.

## Quick start (5 commands)

```bash
python -m venv .venv && source .venv/bin/activate        # Windows: python -m venv .venv  then  .venv\Scripts\activate
pip install -r requirements.txt
python scripts/smoke_test.py                             # → all PASS (offline, no models)
pytest -q                                                # → all pass
python -m voice_expense.cli text "صرفت 250 على groceries امبارح" --now 2026-11-20T14:00
```
The last command prints amount 250, EGP, category groceries, date 2026-11-19.
(Or run `bash setup.sh` / `setup.bat`, which does the first three for you.)

## All commands

| # | command | what you get |
|---|---|---|
| 1 | `python -m venv .venv && source .venv/bin/activate` (Windows: `python -m venv .venv` then `.venv\Scripts\activate`) | isolated Python environment |
| 2 | `pip install -r requirements.txt` | core packages (no torch, no models) |
| 3 | `python scripts/smoke_test.py` | 8 PASS lines, offline |
| 4 | `pytest -q` | all tests pass |
| 5 | `python -m voice_expense.cli text "صرفت 250 على groceries امبارح" --now 2026-11-20T14:00` | draft JSON + bilingual summary |
| 6 | `python eval/evaluate.py --mode text --extractor rules` | `results/<time>/report.md` |
| 7 | `pip install -r requirements-asr.txt` then `python -m voice_expense.cli audio <file>` | real Whisper transcription + draft |
| 8 | `pip install -r requirements-audio-gen.txt && python eval/generate_audio.py --limit 20` then `python eval/evaluate.py --mode audio --manifest eval/audio/synthetic/manifest.csv` | end-to-end audio evaluation (WER/CER, latency) |
| 8a | `python eval/make_label_sheet.py` → label in Excel → `python eval/import_labels.py` → `python eval/evaluate.py --mode audio --dataset eval/dataset/real.jsonl --manifest eval/dataset/real_manifest.csv` | **real dataset** numbers: WER/CER, accuracy with 95% CI, precision/recall/F1 (see docs/REAL_DATASET.md) |
| 8b | `python eval/confirmed_report.py` | accuracy / F1 / correction rate on transactions users confirmed (draft vs final) |
| 8c | `python eval/recognizer_style.py` then `python eval/evaluate.py --mode text --extractor rules --dataset eval/dataset/recognizer_style/phrases.jsonl` | the datasets rewritten as the phone's speech recognizer writes them (Arabic letters for brands, ١٥٠ digits), to check the rules on that style |
| 8d | `python eval/google_stt.py` (needs `GOOGLE_API_KEY` in `.env`) then `python eval/evaluate.py --mode audio --asr-backend mock --manifest eval/audio/google/manifest.csv` | Google Cloud Speech-to-Text (ar-EG) on the clips, scored like Whisper: the closest computer stand-in for the phone recognizer |
| 9 | `uvicorn voice_expense.api:app --reload` → http://127.0.0.1:8000/docs | REST API with Swagger |
| 10 | `pip install -r requirements-demo.txt && python -m voice_expense.gradio_app` | microphone web demo (`--share` for a public link) |

Windows note: commands are the same except activation (`.venv\Scripts\activate`) and, if `python` is not found, use `py`.
If Arabic looks broken in the console, run `chcp 65001` or use Windows Terminal.

Google Colab (GPU, `large-v3`, public demo link): see **docs/COLAB.md**.

## What each part does

| part | files | in one sentence |
|---|---|---|
| Speech-to-text | `voice_expense/asr.py` | faster-whisper (CPU int8 / GPU float16) by default; OpenAI API or a **mock** backend that reads `clip.txt` next to `clip.wav` so everything works without a model |
| Normalization | `normalize.py` | ١٥٠→150, أ/إ/آ→ا, removes diacritics, splits "150ج"/"بـ150", keeps Franco words like "dafa3t" intact |
| Field extraction (rules) | `numbers.py`, `currency.py`, `dates.py`, `merchants.py`, `categories.py`, `rule_extractor.py` | offline, deterministic, ~1 ms per sentence |
| Field extraction (LLM, optional) | `llm_extractor.py`, `extractor.py` | Claude or any OpenAI-compatible model (incl. free local **Ollama**) for hard sentences, validated JSON, falls back to rules on any problem |
| Draft → review → confirm | `schemas.py`, `storage.py` | per-field confidence + `needs_review`; only confirmed items go to SQLite, with the fields the user corrected |
| Interfaces | `cli.py`, `api.py`, `gradio_app.py` | terminal, REST API for the mobile app, browser demo with microphone |
| Phone speech recognizer | `pipeline.process_text(source="speech")` | the main voice path: the app sends Android's recognizer text, its other guesses and its confidence to `parse-text`; Whisper (`parse-audio`) is the fallback (docs/API.md, docs/DECISIONS.md) |
| Evaluation | `eval/` | 100 labeled phrases (30 Arabic, 30 English, 30 mixed, 10 Franco) + 30 unseen ones, TTS audio generator, recorder, metrics + Markdown report |
| Tests | `tests/`, `scripts/smoke_test.py` | 320+ offline tests and a 10-second smoke test |

Data you can edit without code: `voice_expense/data/merchants.json` (100 merchants with Latin/Arabic/Franco
aliases) and `voice_expense/data/categories.json` (18 categories with keywords).

## Using it from Python

```python
from voice_expense import process_text, process_audio
d = process_text("اشتريت شاحن من B.Tech بألف وخمسمية جنيه", now="2026-11-20T14:00")
print(d.amount, d.merchant, d.category, d.needs_review)     # 1500.00 B.Tech electronics []
d = process_audio("my_expense.m4a")                         # uses ASR_BACKEND from .env
```

## Settings (.env)

Copy `.env.example` to `.env`. Everything has a safe default; the most useful settings:

| setting | default | meaning |
|---|---|---|
| `ASR_BACKEND` | `auto` | `auto`, `faster_whisper`, `openai_api`, `mock` |
| `WHISPER_MODEL` | `small` | `base` (fast), `small` (CPU default), `medium`/`large-v3` (GPU) |
| `WHISPER_DEVICE` | `cpu` | `cpu` always works; `cuda`/`auto` only with NVIDIA CUDA 12 + cuDNN installed (e.g. Colab) |
| `ASR_LANGUAGE` | `ar_en` | detect Arabic vs English only (`ar`, `en`, `auto` also accepted); see docs/DECISIONS.md |
| `EXTRACTOR_MODE` | `hybrid` | `rules`, `llm`, `hybrid` (rules first, LLM only when unsure) |
| `LLM_PROVIDER` | `none` | `anthropic` or `openai_compatible` |
| `SPEECH_REVIEW_CONFIDENCE` | `0.5` | phone speech recognizer confidence below this flags the amount (parse-text with `source: speech`) |
| `MULTI_EXPENSE` | `1` | split one recording with several expenses into one draft each (see below) |
| `ASR_PRELOAD` | `1` | load Whisper when the API/demo starts, so the first recording is not ~8 s slower |
| `WHISPER_BEAM_SIZE` / `WHISPER_CPU_THREADS` | `5` / `0` | decoding speed knobs; the defaults were fastest on a 4-core laptop |

### Several expenses in one recording

"دفعت 200 جنيه في كارفور و 50 جنيه في أوبر امبارح" gives **two** drafts. Every parse response has
`expense_count` and `items` (each item is a full draft that can be sent to `POST /v1/expenses/confirm`
on its own). The top-level fields are still the first expense, so older clients keep working.
Things said once (a date like "امبارح", a currency, "كاش") are copied to the expenses that did not say
them. A connector inside one number ("ألف و خمسمية", "two hundred and fifty") or between items with one
price ("عيش وجبنة بـ 45") does not split.

### Speed on a laptop CPU (i7-8550U, 3–5 s clips)

| model | seconds per clip |
|---|---|
| `small` (default) | ~3 |
| `large-v3-turbo` | ~16–18, with no visible accuracy gain on our synthetic clips |

Use bigger models on a GPU (see docs/COLAB.md) or the `openai_api` backend.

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
`python eval/evaluate.py --mode text --extractor rules`.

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
Audio numbers (WER/CER, end-to-end accuracy, Whisper latency) have not been measured yet: run
step 8 and record real voices (docs/TESTING_GUIDE.md). See docs/LIMITATIONS.md.

## Troubleshooting

| problem | fix |
|---|---|
| `ModuleNotFoundError` | activate the venv and run commands from this folder |
| smoke test says fastapi not installed | `pip install -r requirements.txt` did not finish — rerun it |
| Arabic printed as `????` (Windows) | `chcp 65001`, or Windows Terminal |
| timezone warning on Windows | `pip install tzdata` |
| Whisper download fails | needs internet once; meanwhile use `ASR_BACKEND=mock` |
| faster-whisper cannot read a file | it decodes wav/mp3/m4a/ogg/webm itself (PyAV) and normally needs **no system ffmpeg**; if one file still fails, convert it: `ffmpeg -i in.m4a -ar 16000 -ac 1 out.wav` |
| CUDA / cuDNN error | `WHISPER_DEVICE=cpu` |
| slow on CPU | `WHISPER_MODEL=base`, shorter clips, or Colab GPU |
| microphone blocked in browser | open http://127.0.0.1:7860 (not a LAN IP) or use `--share` |

Spring Boot backend (saves transactions in PostgreSQL): `../backend`. How to run everything on a laptop: `../README.md`.

More: docs/REAL_DATASET.md · docs/TESTING_GUIDE.md · docs/ARCHITECTURE.md · docs/API.md · docs/DECISIONS.md · docs/LIMITATIONS.md

## Share with the team

From the top-level folder (one level up): `python make_zip.py` → `voice-expense-pipeline.zip`
(no virtualenvs, node_modules, build output, databases, `.env` files or generated audio).
