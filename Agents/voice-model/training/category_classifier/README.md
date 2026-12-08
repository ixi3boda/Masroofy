# Category model: training

The service uses `voice_expense/data/category_model.json.gz` only when no keyword or merchant gives the category
(see `voice_expense/category_model.py`). This folder makes that file and holds the experiment behind it
(`RESULTS.md`).

| file | what |
|---|---|
| `generate_data.py` | synthetic training sentences from item lists + templates (`--strict` drops items in the test set) |
| `train.py` | trains TF-IDF + logistic regression, exports the JSON, checks it matches scikit-learn |
| `fresh_test.tsv` | 166 hard hand-written test sentences, written before the training data (hash in `fresh_test.sha256`) |
| `export_confirmed.py` | users' confirmed expenses → `confirmed_train.tsv` / `confirmed_test.tsv` (git-ignored: personal data) |
| `run_experiment.py`, `lookup_baseline.py`, `rules_on_fresh.py` | rules vs model vs fallback (`RESULTS.md`, `results_*.txt`) |

Retrain (from `Agents/voice-model`):

```bash
pip install -r requirements.txt -r requirements-train.txt
python training/category_classifier/generate_data.py > training/category_classifier/train.tsv
python training/category_classifier/train.py          # writes the model, fails if the export does not match
python -m pytest -q
```

To teach it new words, add items to `ITEMS` in `generate_data.py` and retrain. Words that always mean one category
are better added to `voice_expense/data/categories.json`: keywords run first and are easier to explain.

Retrain on what users confirmed (`/v1/expenses/confirm` stores each final category with its sentence):

```bash
python training/category_classifier/export_confirmed.py --db expenses.db   # the voice service's DB_PATH
python training/category_classifier/train.py train.tsv confirmed_train.tsv --out /tmp/candidate.json.gz
```

`train.py` prints the accuracy of the model it replaces and of the new one on `confirmed_test.tsv` (about 1 in 5
confirmed sentences, never trained on). Rerun without `--out` to ship the new model only when it is better, then run
the tests and `eval/evaluate.py`. Wait for about 100 sentences per category: 120 sentences in all added 2–3 points
(RESULTS.md).
