"""Turn the expenses users confirmed into training sentences for the category model.

    python training/category_classifier/export_confirmed.py                    # DB_PATH (default expenses.db)
    python training/category_classifier/export_confirmed.py --db expenses.db --since 2026-12-01

Writes confirmed_train.tsv and confirmed_test.tsv next to this file (`category<TAB>sentence`, like train.tsv).
They hold users' own sentences, so they are git-ignored: keep them off shared drives.

Which confirmations become examples:
    * expenses only (income is decided by the transaction type, not by the model), and not `other`;
    * a transcript of one expense: a sentence with several (expense_count > 1) has one category per piece, and
      each piece is confirmed as its own item, so the whole sentence is skipped;
    * the same sentence confirmed with different categories: the most frequent wins, a tie is dropped.
The label is the category the user saved. A category the user did not check is counted as right (see
eval/confirmed_report.py), so ask testers to fix every wrong category before confirming.

About 1 sentence in 5 goes to confirmed_test.tsv, chosen by a hash of the sentence, so a sentence stays on the same
side every time and train.py can report accuracy on real sentences the model never saw.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT))
from voice_expense.category_model import NOT_PREDICTED, prepare  # noqa: E402
from voice_expense.config import get_settings  # noqa: E402

TEST_SHARE = 5  # 1 in 5


def is_test(text: str) -> bool:
    return int(hashlib.sha1(prepare(text).encode()).hexdigest(), 16) % TEST_SHARE == 0


def load_examples(db_path: str, since: str | None = None) -> list[tuple[str, str]]:
    """(category, sentence) for every usable confirmation, one per distinct sentence."""
    if not Path(db_path).is_file():
        sys.exit(f"no database at {db_path}")
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        query = "SELECT created_at, transaction_type, category, transcript, draft_json FROM transactions"
        rows = conn.execute(query + (" WHERE created_at >= ?" if since else ""), (since,) if since else ()).fetchall()
    finally:
        conn.close()

    labels: dict[str, Counter] = defaultdict(Counter)
    sentence: dict[str, str] = {}
    for row in rows:
        text = " ".join((row["transcript"] or "").split())
        if not text or row["transaction_type"] != "expense" or row["category"] in NOT_PREDICTED:
            continue
        if json.loads(row["draft_json"]).get("expense_count", 1) > 1:
            continue
        key = prepare(text)
        labels[key][row["category"]] += 1
        sentence.setdefault(key, text)

    examples = []
    for key, counts in labels.items():
        (best, n), *rest = counts.most_common()
        if rest and rest[0][1] == n:
            continue
        examples.append((best, sentence[key]))
    return examples


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--db", default=get_settings().db_path)
    parser.add_argument("--since", help="only confirmations from this date (YYYY-MM-DD)")
    args = parser.parse_args()

    examples = load_examples(args.db, args.since)
    split = {"confirmed_train.tsv": [e for e in examples if not is_test(e[1])],
             "confirmed_test.tsv": [e for e in examples if is_test(e[1])]}
    for name, rows in split.items():
        (HERE / name).write_text("".join(f"{c}\t{t}\n" for c, t in rows), encoding="utf-8")
        print(f"{name}: {len(rows)} sentences")
    print("per category:", dict(Counter(c for c, _ in examples).most_common()))


if __name__ == "__main__":
    main()
