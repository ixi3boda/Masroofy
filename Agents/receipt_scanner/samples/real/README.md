# Real receipts for evaluation

Put real receipt photos in this folder and describe each one in a `labels.csv`
file (copy `labels_template.csv` to start). Then run:

```
python evaluate.py --n 0 --real-dir samples/real --labels samples/real/labels.csv
python benchmark.py            # compares every available engine on these + synthetic receipts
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
| merchant_aliases (optional) | `Al Baraka\|Broasted Chicken` | other printed names of the shop, separated by `\|` |
| notes | `faded, tilted` | anything about photo quality (useful when explaining errors) |
| items (optional) | `[{"name": "بيبسي 2.43 لتر", "quantity": 2, "unit_price": 35.0, "line_total": 70.0}]` | JSON list; lets the benchmark measure item accuracy too |

`labels.csv` already contains four real receipts, including their items:

| File | What it is | Why it is useful |
|---|---|---|
| `kh_gomla_market_2026-03-19.jpg` | KH Gomla Market supermarket, 5 items | name line + price/barcode line layout |
| `kh_gomla_market_2026-03-19_b.jpg` | same shop, 8 items, cash and change | long Arabic item names, "عدد القطع" next to the total |
| `al_baraka_delivery_2026-10-31.png` | Al Baraka restaurant delivery printout | merchant only in the logo, delivery fee after the "total" |
| `konafa_w_basbosa_app_2026-11-22.jpg` | delivery-app order screenshot | English app layout, small-order/delivery/service fees |

Customer names, phone numbers and addresses on them are blurred. The optional `merchant_aliases`
column lists other names printed on the receipt, separated by `|`; a prediction matching any of them
counts as correct. Add your own rows below.

## Privacy (please read)

Receipts can contain personal data. Before adding a photo:

* crop out or blur card numbers (even the last 4 digits), loyalty-card numbers and phone numbers,
* blur customer names, addresses and any national ID,
* do not commit real receipts to a public repository.

A quick way to blur on a phone is the photo editor's "markup" tool; on a laptop use any image editor.
