import sys, collections
sys.path.insert(0, '../..')
from voice_expense.pipeline import process_text
from voice_expense.config import get_settings
s = get_settings().with_overrides(multi_expense=False, category_model=False)  # the rules alone
rows = [l.rstrip('\n').split('\t') for l in open('fresh_test.tsv', encoding='utf-8') if l.strip()]
ok = 0; low = 0; low_ok = 0; per = collections.Counter(); perok = collections.Counter()
for cat, text in rows:
    d = process_text(text, now='2026-11-20T14:00:00+02:00', extractor='rules', settings=s)
    c = d.confidence.get('category', 0); per[cat] += 1
    if c < 0.6: low += 1
    if d.category == cat:
        ok += 1; perok[cat] += 1; low_ok += c < 0.6
    else:
        print(f"  {cat:16s} -> {d.category:16s} conf={c:.2f}  {text}")
print(f"rules accuracy {ok}/{len(rows)} = {ok/len(rows):.3f}; low-confidence (<0.6): {low}, of which correct {low_ok}")
print({k: f"{perok[k]}/{per[k]}" for k in per})
