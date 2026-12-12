"""Score income / expense detection and phrase splitting on eval/dataset/transaction_types.jsonl.

Each line lists the phrases one recording should be split into, with the type (income / expense),
the kind (gift_in, loan_out, ...) and the amount of each.

    python eval/evaluate_types.py              # summary + every wrong sentence
    python eval/evaluate_types.py --dataset X  # another file with the same format
"""
from __future__ import annotations

import argparse
import json
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from voice_expense.config import Settings  # noqa: E402
from voice_expense.pipeline import process_text  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dataset", default=str(ROOT / "eval" / "dataset" / "transaction_types.jsonl"))
    args = ap.parse_args()
    rows = [json.loads(line) for line in open(args.dataset, encoding="utf-8") if line.strip()]
    settings = Settings()
    n_items = count_ok = all_ok = type_ok = kind_ok = amount_ok = 0
    wrong: list[str] = []
    for row in rows:
        draft = process_text(row["text"], now=row["reference_time"], settings=settings)
        got = draft.items or [draft]
        exp = row["expected_items"]
        same_count = len(got) == len(exp)
        count_ok += same_count
        row_ok = same_count
        for k, e in enumerate(exp):
            n_items += 1
            g = got[k] if k < len(got) else None
            t = g is not None and g.transaction_type == e["transaction_type"]
            kd = g is not None and getattr(g, "transaction_kind", None) == e["transaction_kind"]
            a = g is not None and g.amount is not None and Decimal(str(g.amount)) == Decimal(str(e["amount"]))
            type_ok += t
            kind_ok += kd
            amount_ok += a
            row_ok = row_ok and t and kd and a
        all_ok += row_ok
        if not row_ok:
            shown = [(g.transaction_type, getattr(g, "transaction_kind", None), str(g.amount)) for g in got]
            wanted = [(e["transaction_type"], e["transaction_kind"], str(e["amount"])) for e in exp]
            wrong.append(f"  {row['id']}: {row['text']}\n      got    {shown}\n      wanted {wanted}")
    n = len(rows)
    pct = lambda x, d: f"{100 * x / d:.1f}%"  # noqa: E731
    print(f"sentences={n}  phrases={n_items}")
    print(f"right number of phrases: {pct(count_ok, n)}")
    print(f"phrase type (income/expense): {pct(type_ok, n_items)}   kind: {pct(kind_ok, n_items)}   "
          f"amount: {pct(amount_ok, n_items)}")
    print(f"sentences fully right (count + type + kind + amount): {pct(all_ok, n)}")
    if wrong:
        print("wrong:")
        print("\n".join(wrong))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
