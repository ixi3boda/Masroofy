"""No ML: rules first, then a longest-match lookup of generate_data.ITEMS (= adding them to categories.json)."""
import sys
from generate_data import ITEMS
sys.path.insert(0, '../..')
from voice_expense.normalize import normalize_text
from run_experiment import read_tsv, rules, HERE, RULE_CONF
strict = '--strict' in sys.argv
test_lower = (HERE / 'fresh_test.tsv').read_text(encoding='utf-8').lower()
lex = sorted(((normalize_text(i), c) for c, d in ITEMS.items() for v in d.values() for i in v
              if not (strict and i.lower() in test_lower)), key=lambda x: -len(x[0]))
tx, ty = read_tsv(HERE / 'fresh_test.tsv')
r = rules(tx)
def look(t):
    n = normalize_text(t)
    return next((c for i, c in lex if i and f' {i} ' in f' {n} '), None)
pred = [(look(t) or rc) if conf < RULE_CONF else rc for t, (rc, conf) in zip(tx, r)]
print(('strict' if strict else 'optimistic'), 'rules + item lookup:', round(sum(p == g for p, g in zip(pred, ty)) / len(ty), 3))
