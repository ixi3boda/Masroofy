# Real receipts for evaluation

Put real receipt photos in this folder and describe each one in a `labels.csv`
file (copy `labels_template.csv` to start). Then run:

```
python evaluate.py --n 0 --real-dir samples/real --labels samples/real/labels.csv
```

Use `--n 30` instead of `--n 0` to evaluate synthetic and real receipts together.

## Label format

| column | example | notes |
|---|---|---|
| filename | `carrefour_2026_03_14.jpg` | file in this folder |
| language | `ar`, `en` or `mixed` | the main language printed on the receipt |
| merchant | `Carrefour` | the shop name as you want it to appear in the app |
| date | `2026-03-14` | ISO format: year-month-day |
| total | `250.50` | the amount actually paid, dot as decimal separator |
| currency | `EGP` | |
| category | `Groceries` | one of: Groceries, Dining & Cafes, Transport & Fuel, Health & Pharmacy, Utilities & Telecom, Shopping & Electronics, Clothing, Entertainment, Education, Other |
| notes | `faded, tilted` | anything about photo quality (useful when explaining errors) |

## Privacy (please read)

Receipts can contain personal data. Before adding a photo:

* crop out or blur card numbers (even the last 4 digits), loyalty-card numbers and phone numbers,
* blur customer names, addresses and any national ID,
* do not commit real receipts to a public repository.

A quick way to blur on a phone is the photo editor's "markup" tool; on a laptop use any image editor.
