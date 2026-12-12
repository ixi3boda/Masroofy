# Decisions and assumptions

Every place where the brief left a choice open, what we chose and why.

## Numbers and money
- **"1,500" and "1.500" both mean 1500.** A comma or dot followed by exactly three digits (and 1–3 digits before it) is a thousands separator; with one or two digits after it it is a decimal ("12.50", "12,50"). Egyptian prices almost never have three decimals, while "1.500" for 1500 is common in Egyptian writing.
- **"k" = thousand** ("2.5k" = 2500) and **"m"/"million"** after a number = million.
- **Fractions** apply to the last scale word: "ألف ونص" = 1500, "مية ونص" = 150. After the currency word they mean half a pound: "عشرة جنيه ونص" = 10.50. "و خمسين قرش" after the currency adds 0.50. Piasters on their own are never the amount.
- **"تمن"** is only a number before a scale word ("تمن تلاف" = 8000); alone it means "the price of".
- **Choosing the amount** — every number is scored: next to a currency word +0.6, after ب/for +0.3, within four words after a pay verb +0.15; small word-numbers (≤ 10) without currency −0.25 ("واحد صاحبي"); year-like numbers −0.3. Numbers followed by quantity/duration units (كيلو, kg, days, pm...), after الساعة/at, next to a month name, inside a merchant name or followed by قرش are excluded. If the two best scores are within 0.15, confidence drops to 0.45 and `amount` goes to `needs_review`.
- **Amount in JSON** is a number with two decimals (e.g. `150.0`), stored internally as `Decimal`. Mobile developers find numbers easier than strings; inside Python we never use float maths on money.

## Currency
- Default **EGP** (confidence 0.7) when no currency is said.
- **GBP** only with استرليني / sterling / british / gbp; this check runs before the generic "pound(s)" → EGP rule.
- **£ and "lbs" are EGP.** Nobody says "£": speech-to-text writes it (and "lbs") when an Egyptian says "pounds", so in a
  voice app for Egypt it means Egyptian pounds. (It used to mean GBP; synthetic-audio tests showed every English
  "pounds" sentence turning into GBP.)
- "bucks" → USD, "quid" → GBP.
- The single letters "ج" and "LE" count as currency only right after a number.

## Dates and times (Africa/Cairo, explicit `now`)
- **Weekday names** mean the most recent occurrence that is not in the future; today counts ("يوم الجمعة" on a Friday = today). With "اللي فات / الماضي / last" the same weekday as today means 7 days ago. "last Thursday" on a Friday = yesterday (most recent), not the Thursday of the previous week. This is ambiguous in real speech, so weekday confidence is 0.8.
- **"5/11" is 5 November** (day/month, Egyptian convention). Four-digit first ("2026-11-05") is ISO.
- **Day + month without year** that would be in the future (e.g. "3 ديسمبر" said in November) → previous year, because expenses are in the past.
- **"الأسبوع اللي فات" / "last week"** = now − 7 days, confidence 0.4, flagged. "last month" = now − 30 days, flagged.
- **بكرة / tomorrow** are parsed (+1 day) but flagged in `needs_review` (an expense in the future is suspicious).
- **Default times** for time-of-day words: الصبح/morning 09:00, الضهر/noon 13:00, العصر/afternoon 16:00, المغرب 18:00, المسا/evening 19:00, بالليل/night 21:00. These are conventions, so the evaluation accepts ±60 minutes for them.
- **"الساعة 3"** with no qualifier stays 03:00 and `time` is flagged. With بالليل/العصر/المغرب/مساء/pm it becomes PM; with الضهر hours 1–5 become PM; "الساعة 12 بالليل" = 00:00.
- No date mentioned → the reference date, confidence 0.7 (not flagged: most people log expenses the same day).

## Merchants
- **Gazetteer of 100 merchants** with Latin, Arabic-script and Franco aliases. Matching uses normalized, folded tokens; the first word may carry an attached prefix (فأوبر, بالفيزا, لوي).
- **Ambiguous aliases** (words that are also normal words: we/وي, total, orange, noon/نون, طلبات, كريم, سعودي, شاهد, فوري, مترو...) need a preposition right before them or a context word nearby. "Strict" ones (we, total, orange, noon, mobil, booking) need the context word right next to them or a specific preposition; "Total"/"Mobil" also match when capitalised mid-sentence after a preposition.
- **"مترو" = Metro Market, "المترو" = Cairo Metro** (as the brief says). English "metro" = Cairo Metro.
- **Fuzzy matching** (similarity ≥ 88) only for words of 3+ letters in the same script, never for stop words, category words, date words or pay verbs. Confidence 0.7.
- **Pattern** (unknown shop after في/من/عند/at/from/in/on) only when the gazetteer found nothing. Arabic-only spans need من/عند (after "في" Arabic words are usually places like "في البيت"). Confidence 0.5 and always flagged.

## Categories
- Precedence: explicit keyword (0.85, or 0.92 when it agrees with the merchant) > merchant default (0.75) > trained model guess (0.75 when its probability is ≥ 0.8, else at most 0.55 and reviewed) > "other" (0.3). Ties between keywords are broken by a per-category `priority` in categories.json (specific categories like health and fuel beat generic ones like bills or shopping) and lower the confidence to 0.65.
- "other" keywords (حاجات, stuff...) never beat a merchant default.
- **The trained model can question a keyword** (`categories.DISAGREE_PROB`, 2026-12-10). One word can point the wrong way ("كنبة للصالون" is a sofa, "gas meter" is a bill). When the model disagrees with probability ≥ 0.5 and no merchant backs the keyword, the keyword's category stays but goes to review with the model's as the second candidate. On the hard 166-sentence set, wrong-and-unflagged categories went from 13 to 3 (with new furniture, fiber-internet and grocery words); no right category on the eval datasets became flagged. A disagreeing merchant alone is not enough: at Carrefour or Amazon the spoken word is right ("هدوم", "laptop").
- **Trained model as a fallback, not a replacement** (`category_model.py`). Without a keyword or a merchant the rules can only say "other". A TF-IDF + logistic regression model (trained on synthetic sentences from `training/category_classifier/generate_data.py`) guesses from the whole sentence instead. It never overrides a keyword or a merchant: on the existing test sets the model alone scores 73–83% against the rules' 97–100%, while the fallback leaves every field unchanged there. On a hard 166-sentence set the rules wrote no keyword for, category accuracy went from 31% to 85%, with no new confident mistakes. With items it never saw in training, expect about 55%. Guesses below probability 0.3 are dropped (about 1 in 5 were right); 0.3–0.8 are pre-filled but stay in `needs_review`; ≥ 0.8 are trusted (11/11 right on unseen items). It never chooses "income" (the transaction type does) or "other". See `training/category_classifier/RESULTS.md`.
- **The model runs in pure Python** from an exported JSON file (`data/category_model.json.gz`, 0.45 MB), not from a scikit-learn pickle: the service needs no numpy/scikit-learn, there is no library version to pin (unlike the SMS model), and loading can never execute code. `train.py` checks that the export reproduces scikit-learn's probabilities. `CATEGORY_MODEL=0` turns it off.
- **Income** is decided by the transaction type, not by a keyword: strong verbs (قبضت, اتحولي, received, got paid) → income; salary nouns (المرتب, salary) → income only if there is no pay verb ("دفعت مرتب البواب" is an expense).
- **Direction words** (12-12, `type_words.py`): about 160 verbs say who got the money, mostly from the verb's ending in Egyptian Arabic ("اداني" gave me → income, "اديت" I gave → expense; "بعتلي" / "بعتله"; "رجعلي" / "رجعتله") and from "me" in English ("gave me", "paid me", "sent me", "lent me"). Each gives a kind (gift_in, loan_out, refund, ...) besides income / expense. The first verb of a phrase decides; verbs after "اللي" / "that" are ignored; both directions in one phrase put the type in `needs_review`. "بعت" is "sent" before money or "ل..." and "sold" otherwise; "خدت" and "got" are income only with an amount right after and "من" / "from" (and, for "got", no known shop). Every one of these verbs also starts a new phrase in `multi.py`, and a subject said just before it ("وماما ادتني") moves with it, so "اديت البواب 50 وماما ادتني 200" is an expense and an income. Kept to income / expense because the backend stores only those; loans and saving add a warning.

## Payment method
- كاش/cash/نقدي → cash; فيزا/visa/mastercard/ميزة/credit/debit/apple pay → card; instapay/vodafone cash/etisalat cash/orange cash/we pay → wallet.
- Generic words "card/كارت/wallet/محفظة" need a hint before them (ب/by/with/my/paid...) because "اشتريت محفظة" means buying a wallet. "كارت شحن" and "كارت الكهربا" are not payment methods.

## Language field
- Word-level script check: only Arabic-script words → "ar", only Latin → "en", both → "mixed". Franco-Arabic is reported as "en" because the schema has only three values; the dataset keeps a separate "franco" group for evaluation.

## Speech-to-text
- **Only the phone's speech recognizer (2026-12-06).** The app runs Android's `SpeechRecognizer` (`ar-EG`) and sends its text to `parse-text` with `source: speech`. The server has no speech model: Whisper, `parse-audio` and the audio evaluation tools were removed. Why: on our 100 synthetic clips Whisper `tiny` / `base` had 64% / 52% WER (74% / 55% on Arabic), and published tests put even Whisper large-v3 at 36–50% on Egyptian Arabic, while the phone recognizer costs nothing, adds 0 MB to the app, shows text while the user talks, and keeps the server small (no ~500 MB model, no slow first request). The rules already read its style: Arabic-Indic digits (١٥٠), number words (مية وخمسين) and brands in Arabic letters (اوبر, كارفور) — see `tests/test_speech_input.py`.
- **Trade-off: no server fallback.** Online the recognizer works on any phone with Google's speech service. Offline is not guaranteed: it needs Google's offline Arabic pack, we found no official confirmation that an Egyptian Arabic (`ar-EG`) offline pack exists, phones without Google services (e.g. some Huawei) have no recognizer at all, and on iPhone Apple decides which languages run on the device. When the phone cannot recognize speech, the app offers typing instead.
- **Recognizer guesses** (`alternatives`) are ranked with the rules only: every expense has an amount, then fewer `needs_review` fields, then higher total confidence; the recognizer's first guess wins ties.
- **Recognizer confidence** below 0.5 flags `amount` only: a wrong amount is the costliest mistake, and flagging every field would make the review screen useless. The confidence is dropped when another guess is used, because it was given for the first guess.
- **Recognizer-style check without a phone** (`eval/recognizer_style.py`): every dataset sentence is rewritten as an ar-EG recognizer writes it (Latin brands → Arabic letters, Arabic-Indic digits, no punctuation; Franco left out because nobody speaks it in Latin letters) and must still give the expected fields (`tests/test_speech_input.py`). It found one gap: "بوكينج" always meant Booking.com, but the recognizer also writes the plain word "booking" that way ("على hotel بوكينج"). The Arabic spelling is now ambiguous like the Latin one and needs a cue (من/عبر, ابلكيشن/تطبيق/موقع); "بوكينج دوت كوم" still always means the site.
- **`input_source`** (`typed` | `speech`) is in every draft, so the backend saves recognizer text as a voice transaction.

## No LLM (removed 2026-12-11, version 2.1.0)
- There was an optional LLM step (Claude or any OpenAI-compatible model, `EXTRACTOR_MODE=hybrid`): it was asked only when a rule field was missing or unsure, and its answer was merged field by field.
- It was never switched on: the default provider was `none`, no API key was set, and the backend always asked for `rules`. With no provider, hybrid gave exactly the rules result.
- Removed because it was dead code: it cost money and needed the internet when on, could invent values, would not fit the backend's 10 s timeout, and made the service harder to explain. On all 244 sentences of the eval datasets every field is the same before and after the removal; only `extraction_method` changed from `hybrid:rules` to `rules`.
- Removed with it: `llm_extractor.py`, `requirements-llm.txt`, the settings `EXTRACTOR_MODE`, `HYBRID_CONFIDENCE_THRESHOLD`, `LLM_*`, `ANTHROPIC_API_KEY`, `OPENAI_*` (now ignored if set), the `llm_*` fields of `/health`, and the `llm`/`hybrid` values of the request's `extractor` field (422 now).

## Confidence and needs_review
- A field goes to `needs_review` when its confidence is below `REVIEW_CONFIDENCE_THRESHOLD` (0.6), when the amount is missing or ambiguous, when the merchant came from the pattern rule and is not in the gazetteer, when the date is vague or in the future, or when an explicit time had no AM/PM hint. A missing merchant is NOT flagged (many expenses have no shop).
- Confidence values are hand-set per rule (documented in the code), not learned. They are useful for ranking, not calibrated probabilities.

## Storage and API
- SQLite file `expenses.db` (configurable). `transactions` keeps the final values and the original draft JSON; `corrections` keeps one row per corrected field.
- `ConfirmRequest` = the draft exactly as returned + only the changed fields in `corrections`. A correction that does not really change the value (e.g. "150" vs 150.00) is not counted.
- A transaction cannot be saved without an amount (`422 amount_required`).
- CORS allows all origins for local development; restrict it before deployment.

## Evaluation
- Field rules: amount ±0.01; currency/category/type/payment exact; merchant canonical-name equality or token_set_ratio ≥ 85 for non-gazetteer names; date exact; time exact or ±60 min for time-of-day words.
- "Full record exact match" uses amount, currency, merchant, category, date.
- **Precision/recall/F1** use slot-filling scoring: TP = filled and correct; FP = filled but wrong, or filled when nothing was expected; FN = expected but empty or wrong (a wrong value is both FP and FN); TN = correctly empty. "unknown" payment method counts as empty. Category, transaction type and payment method also get a scikit-learn-style classification report (per class, macro, weighted) and the category confusion matrix.
- "Estimated correction rate" assumes the user fixes every wrong field among the 8 evaluated fields.
- The first item of every run is a warm-up and is not counted in latency statistics.
- The reference time for every dataset item is Friday 2026-11-20 14:00 (+02:00).
- **Honesty note:** `phrases.jsonl` was written while building the rules, so its text-mode accuracy is an upper bound. `challenge_unseen.jsonl` (30 phrases written afterwards, never used to tune the rules) is the more honest text-only check. Transactions confirmed by real users (`eval/confirmed_report.py`) are the honest end-to-end check.

## Environment
- Python 3.10–3.12 (code avoids newer syntax; also tested on 3.13). Minimum versions are pinned, not exact versions.
- `tzdata` is in requirements.txt because Windows has no system timezone database.
- Fuzzy matching falls back to a pure-Python implementation of the same formula if rapidfuzz is missing.
