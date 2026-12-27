"""Public receipt datasets with labels, for benchmarking on many real photos.

Two datasets are supported (both downloaded from Hugging Face the first time,
then cached on your disk by the ``datasets`` package):

* **SROIE** (ICDAR 2019, CC BY 4.0): ~970 real scanned shop receipts from
  Malaysia, in English, labelled with company (merchant), date and total.
  Same fields as our app, so all three accuracies are measured.
  Hugging Face copy: ``jsdnrs/ICDAR2019-SROIE`` (splits: train 626, test 347).
* **CORD v2** (CC BY 4.0): Indonesian restaurant receipts, labelled with the
  total and the items only (no merchant or date).

Neither is Egyptian or Arabic: they show how the pipeline does on many real
photos (lighting, folds, fonts), not on Arabic text. For Arabic, keep adding
your own receipts to ``samples/real``.

Used by ``benchmark.py --sroie N --cord N`` and ``download_datasets.py``.
Needs ``pip install datasets`` and internet the first time.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from typing import Any, Iterator, Optional

from receipt_pipeline.parsing.amounts import parse_amount
from receipt_pipeline.parsing.dates import extract_date

SROIE_REPO = "jsdnrs/ICDAR2019-SROIE"
CORD_REPO = "naver-clova-ix/cord-v2"
_NUMBER_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")


class DatasetUnavailable(RuntimeError):
    """The dataset could not be loaded (package missing, no internet...)."""


def _load(repo: str, split: str) -> Any:
    try:
        from datasets import load_dataset  # type: ignore[import-not-found]
    except ImportError as exc:
        raise DatasetUnavailable("run `pip install datasets` (and have internet the first time)") from exc
    try:
        return load_dataset(repo, split=split)
    except Exception as exc:
        raise DatasetUnavailable(f"could not download {repo} ({type(exc).__name__}: {exc})") from exc


def sroie_date(text: Optional[str]) -> Optional[str]:
    """SROIE dates come in many shapes (25/12/2018, 25-12-18, 25 DEC 2018...): normalize to ISO."""
    text = (text or "").strip()
    if not text:
        return None
    field = extract_date([f"Date: {text}"], None, "DMY", dt.date.today()).field
    return field.value


def sroie_total(text: Optional[str]) -> Optional[float]:
    """'9.00', 'RM9.00' or '1,234.50' -> float."""
    match = _NUMBER_RE.search(text or "")
    return parse_amount(match.group(0)) if match else None


def sroie_truth(key: str, entities: dict[str, Any]) -> dict[str, Any]:
    """Our truth dict for one SROIE receipt. Currency (MYR, "RM") is not scored."""
    company = (entities.get("company") or "").strip() or None
    return {
        "id": f"sroie_{key}",
        "language": "en",
        "noise": "real",
        "merchant": company,
        "merchant_aliases": [],
        "date": sroie_date(entities.get("date")),
        "total": sroie_total(entities.get("total")),
        "currency": "MYR",
        "currency_unlabeled": True,
        "category": None,
        "items": None,
    }


def iter_sroie(limit: int, split: str = "test") -> Iterator[tuple[Any, dict[str, Any]]]:
    """Yield ``(PIL image, truth)`` for up to ``limit`` SROIE receipts."""
    if limit <= 0:
        return
    dataset = _load(SROIE_REPO, split)
    count = 0
    for row in dataset:
        if count >= limit:
            break
        truth = sroie_truth(str(row.get("key") or count), row.get("entities") or {})
        if truth["total"] is None and truth["date"] is None and truth["merchant"] is None:
            continue
        count += 1
        yield row["image"], truth


def cord_truth(index: int, ground_truth: str) -> Optional[dict[str, Any]]:
    """Our truth dict for one CORD receipt (total and items only)."""
    try:
        parse = json.loads(ground_truth).get("gt_parse", {})
    except (ValueError, TypeError, AttributeError):
        return None
    total = (parse.get("total") or {}).get("total_price") if isinstance(parse.get("total"), dict) else None
    menu = parse.get("menu") or []
    if isinstance(menu, dict):
        menu = [menu]
    items = []
    for entry in menu:
        if not isinstance(entry, dict) or not entry.get("nm") or entry.get("price") is None:
            continue
        price = parse_amount(str(entry["price"]))
        if price is None:
            continue
        quantity = parse_amount(str(entry.get("cnt", "1"))) or 1.0
        items.append({"name": str(entry["nm"]), "quantity": quantity, "unit_price": None, "line_total": price})
    return {
        "id": f"cord_{index:03d}", "language": "id", "noise": "real",
        "merchant": None, "merchant_aliases": [], "date": None, "currency_unlabeled": True, "currency": "IDR",
        # Parsed with the pipeline's own number rules, so "60.000"-style
        # Indonesian prices are compared like for like.
        "total": parse_amount(str(total)) if total else None,
        "category": None, "items": items or None,
    }


def iter_cord(limit: int, split: str = "test") -> Iterator[tuple[Any, dict[str, Any]]]:
    """Yield ``(PIL image, truth)`` for up to ``limit`` CORD receipts."""
    if limit <= 0:
        return
    dataset = _load(CORD_REPO, split)
    for index, row in enumerate(dataset):
        if index >= limit:
            break
        truth = cord_truth(index, row.get("ground_truth"))
        if truth is not None:
            yield row["image"], truth
