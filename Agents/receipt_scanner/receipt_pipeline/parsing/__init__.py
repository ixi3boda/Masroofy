"""Rule-based parsers that turn OCR lines into receipt fields.

Each module handles one field and can be used on its own::

    from receipt_pipeline.parsing import extract_amounts, extract_date
    amounts = extract_amounts(["Subtotal 100.00", "VAT 14% 14.00", "Total 114.00"])
"""

from .amounts import AmountsResult, extract_amounts, find_money_tokens, parse_amount
from .currency import detect_currency
from .dates import extract_date, parse_time
from .items import extract_items, parse_item_line
from .language import detect_language
from .merchant import KNOWN_MERCHANTS, extract_merchant, match_known_merchant

__all__ = [
    "AmountsResult",
    "KNOWN_MERCHANTS",
    "detect_currency",
    "detect_language",
    "extract_amounts",
    "extract_date",
    "extract_items",
    "extract_merchant",
    "find_money_tokens",
    "match_known_merchant",
    "parse_amount",
    "parse_item_line",
    "parse_time",
]
