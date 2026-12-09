# Experiment: a category classifier for the voice model

**Question:** Would a classifier trained on synthetic data categorise expenses better than the current rules?

**Setup**
- `fresh_test.tsv`: 166 hand-written sentences across 18 categories, written *and hashed* (`fresh_test.sha256`) before
  any training data. It is **hard on purpose**: most items are missing from `categories.json`, and some contain
  a keyword that points to the wrong category ("نضارة نظر" is health, "كنبة للصالون" is housing). The rules
  were never tuned on it.
- `generate_data.py`: 2,988 synthetic sentences (Arabic, English, Franco-Arabic, mixed), built from item lists and
  templates, with recognizer-style letter noise.
  - `train.tsv` (**optimistic**): items may also appear in the test set.
  - `train_strict.tsv` (**strict**): 161 items that appear in the test set were removed, so every test item is unseen.
- Model: TF-IDF (character 2–5-grams + word 1–2-grams) → logistic regression, the same kind as the SMS model.
- **Hybrid** = the current rules first. Only when their category confidence is below 0.6 is the classifier used, and
  only if its top probability is at least τ.

Run: `python generate_data.py > train.tsv`, `python generate_data.py --strict > train_strict.tsv`,
`python run_experiment.py train.tsv`, `python run_experiment.py train_strict.tsv`, `python lookup_baseline.py [--strict]`
(needs scikit-learn plus the voice model's requirements).

## Results: fresh test set (n=166)

| | optimistic | strict |
|---|---|---|
| Rules (today) | 0.313 | 0.313 |
| Rules + plain item lookup (no ML) | 0.765 | 0.325 |
| Classifier alone | 0.934 | 0.494 |
| **Hybrid, τ=0** | **0.880** | **0.554** |
| Hybrid, τ=0.5 | 0.819 | 0.458 |

On the 105 sentences where the rules fell back to `other`, the classifier got 98 right (optimistic) or 44 right (strict).
The strict hits were mostly low-probability guesses (p ≈ 0.1–0.5).

## Results: old test sets (the rules were tuned on these)

| set | rules | classifier alone | hybrid τ=0.5 |
|---|---|---|---|
| phrases (100) | 1.000 | 0.81 | 1.000 |
| holdout_v2 (90) | 0.967 | 0.76–0.79 | 0.967–0.978 |
| challenge_unseen (30) | 1.000 | 0.77–0.83 | 1.000 |
| recognizer_style (same three sets) | 0.978–1.000 | 0.73–0.83 | 0.978–1.000 |

The hybrid never made the old sets worse: it only acts where the rules are unsure.

## What it means

1. **Don't replace the rules.** On realistic sentences the classifier alone scores 73–83%, against the rules'
   97–100%.
2. **As a fallback it's safe and helps.** The hybrid can't hurt cases the rules already handle, and it turns
   many `other` results into a usable category.
3. **Most of the gain comes from the item lists, not from learning.** With unseen items (strict), accuracy is
   only 55%, and the classifier's guesses have low confidence. On truly new wording, expect the strict number,
   not the optimistic one.
4. **The classifier still beats a plain word list:** 0.880 vs 0.765 optimistic, 0.554 vs 0.325 strict. Character
   n-grams catch spelling variants, prefixes and context words ("ركبت" → transport, "للبيت" → groceries).
5. **Caveats:** one person wrote both the test set and the generator, the test is small (≈10 per category),
   and it's hard by design. These numbers show direction, not real-world accuracy.

## Recommendation

- Use the classifier as a **fallback** between "merchant" and "LLM", with its probability as the category
  confidence, so a low-probability guess still lands in `needs_review`.
- Add the most common items to `categories.json` anyway: it's free and you can see why each one matches.
- Retrain on **real confirmed transactions** from `/confirm` once they exist, and re-measure on real sentences
  before trusting it.

## Added to the pipeline (2026-12-06)

It is in `voice_expense/category_model.py`, trained on `train.tsv` (the optimistic setting). It runs in pure Python
from `data/category_model.json.gz` (0.45 MB), loads in about 70 ms once per process, and adds no measurable time per
sentence (about 1.4 ms either way). Thresholds come from the strict run: below 0.3 the guess is dropped, 0.3–0.8 it
is reviewed, at 0.8 or above it is trusted.

| fresh test set, real pipeline (`process_text`, rules mode) | model off | model on |
|---|---|---|
| category right | 52/166 (31%) | 141/166 (85%) |
| category flagged for review | 105 | 47 |
| wrong **and** not flagged | 13 | 13 (all keyword conflicts in the rules; none from the model) |

The project's evaluation (`eval/evaluate.py`, all six datasets) gives identical numbers for every field with the
model on and off.

## Keyword conflicts and retraining on confirmed sentences (2026-12-10)

**Keyword conflicts.** The 13 wrong-and-unflagged categories above were all one keyword pointing the wrong way
("كنبة للصالون" → personal care, "gas meter" → fuel). Two changes:
1. When the model disagrees with the keyword at probability ≥ 0.5, the keyword still wins but the category goes to
   review, with the model's category as the second candidate (`categories.DISAGREE_PROB`). Not asked when the
   merchant backs the keyword. A disagreeing merchant alone does not flag: at department stores the spoken word is
   right ("هدوم من كارفور"), and flagging those cost 7 false alarms on the eval datasets for 1 catch.
   Threshold measured with the strict model (never saw these items): 0.5 caught 6 with no right category flagged;
   0.3 flagged right ones, 0.7 caught fewer.
2. Missing words in `categories.json`: furniture (كنبة, انتريه, سفرة, دولاب, sofa, couch, wardrobe) → housing,
   fiber internet (فايبر, اشتراك النت/الفايبر, fiber) → mobile & internet, "weekly/grocery shopping" → groceries.

| fresh test set, real pipeline | before | after |
|---|---|---|
| category right | 141/166 | 143/166 |
| wrong **and** not flagged | 13 | 3 |
| right but flagged | 35 | 35 |
| eval datasets: right but flagged / exact match | — | unchanged |

**The fresh test set is no longer blind for the keywords:** the words in step 2 were chosen by looking at its
mistakes. Step 1 is a general rule and its numbers stand; for new keyword work, write a new hidden test set.
The 3 left: "فاتورة WE" (a bill word against an internet company: arguably either), and two sales/rent incomes
("بعت التليفون", "الإيجار ... جالي") whose verbs are ambiguous ("بعت" also means "sent").

**Retraining on confirmed sentences** (`export_confirmed.py`, then `train.py train.tsv confirmed_train.tsv`).
No real users yet, so the 166 fresh sentences were sent through the real API (`parse-text`, then `confirm` with
the right category, 23 fixed by the "user"); 154 became examples (income and `other` are left out). 5-fold, model
alone, on sentences it did not train on:

| synthetic data | synthetic only | + real sentences (weight 1) | weight 5 | weight 10 |
|---|---|---|---|---|
| strict (never saw these items) | 47.4% | 50.6% | 50.6% | 51.3% |
| optimistic (`train.tsv`, shipped) | 93.5% | 95.5% | 94.8% | 94.8% |

About 120 real sentences (≈8 per category) add 2–3 points; weighting them more does not help, so `train.py` uses
them as they are. Expect the gain to grow with data; retrain at about 100 sentences per category and keep the new
model only when `train.py` reports it beats the one it replaces on `confirmed_test.tsv`.
