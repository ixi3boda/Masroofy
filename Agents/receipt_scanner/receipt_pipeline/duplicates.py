"""Duplicate detection with a small SQLite history.

The proposal requires that uploading the same receipt twice triggers a
*review*, never a silent second transaction. So:

* ``scan`` only *checks* for duplicates (and remembers the scan as "pending").
* ``confirm_transaction`` is the only function that saves a transaction, and
  the app calls it after the user has reviewed and corrected the fields.

Two kinds of evidence are used:
* the same photo, via a 64-bit difference hash (dHash) of the image, and
* the same total + a nearby date + a similar merchant name.
"""

from __future__ import annotations

import datetime as dt
import json
import sqlite3
from contextlib import contextmanager
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Iterator, Optional, Union

import cv2
import numpy as np

from .config import PipelineConfig
from .schemas import DuplicateCheck, DuplicateMatch, ScanResult
from .text_normalize import normalize_for_matching

SCHEMA = """
CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    receipt_id TEXT,
    merchant TEXT,
    merchant_normalized TEXT,
    date TEXT,
    total REAL,
    currency TEXT,
    category TEXT,
    image_hash TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS pending_scans (
    receipt_id TEXT PRIMARY KEY,
    image_hash TEXT,
    result_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


# ---------------------------------------------------------------------------
# Perceptual image hash
# ---------------------------------------------------------------------------
def dhash(image: np.ndarray, hash_size: int = 8) -> str:
    """64-bit difference hash, returned as 16 hex characters.

    How it works: shrink the image to 9x8 gray pixels and record, for each
    pixel, whether it is brighter than its right neighbour. Re-saving,
    resizing or slightly recompressing a photo barely changes these bits,
    while a different receipt changes many of them.
    """
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    small = cv2.resize(gray, (hash_size + 1, hash_size), interpolation=cv2.INTER_AREA)
    bits = small[:, 1:] > small[:, :-1]
    value = 0
    for bit in bits.flatten():
        value = (value << 1) | int(bit)
    return f"{value:0{hash_size * hash_size // 4}x}"


def hamming_distance(hash_a: str, hash_b: str) -> int:
    """Number of differing bits between two hex hashes."""
    return bin(int(hash_a, 16) ^ int(hash_b, 16)).count("1")


def merchant_similarity(a: Optional[str], b: Optional[str]) -> float:
    """Similarity of two merchant names after normalization (0-1)."""
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, normalize_for_matching(a), normalize_for_matching(b)).ratio()


def _parse_iso(value: Optional[str]) -> Optional[dt.date]:
    try:
        return dt.date.fromisoformat(value) if value else None
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Store
# ---------------------------------------------------------------------------
class DuplicateStore:
    """SQLite-backed history of confirmed transactions."""

    def __init__(self, db_path: Union[str, Path], config: Optional[PipelineConfig] = None) -> None:
        self.db_path = Path(db_path)
        self.config = config or PipelineConfig()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.executescript(SCHEMA)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """Open a short-lived connection.

        A connection per operation (with a 10 s busy timeout) avoids "database
        is locked" errors when the API and a script use the file at once.
        """
        connection = sqlite3.connect(str(self.db_path), timeout=10)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    # -- pending scans ---------------------------------------------------------
    def remember_scan(self, result: ScanResult) -> None:
        """Keep a scan so ``/confirm`` can later look it up by ``receipt_id``.

        This is NOT a transaction and is never counted as a duplicate.
        """
        with self._connect() as connection:
            connection.execute(
                "INSERT OR REPLACE INTO pending_scans (receipt_id, image_hash, result_json, created_at) VALUES (?, ?, ?, ?)",
                (result.receipt_id, result.image_hash, result.to_json(indent=0), dt.datetime.now().isoformat(timespec="seconds")),
            )

    def get_pending(self, receipt_id: str) -> Optional[dict[str, Any]]:
        """Return a remembered scan (its JSON dict plus ``image_hash``), or None."""
        with self._connect() as connection:
            row = connection.execute(
                "SELECT image_hash, result_json FROM pending_scans WHERE receipt_id = ?", (receipt_id,)
            ).fetchone()
        if row is None:
            return None
        data = json.loads(row["result_json"])
        data["image_hash"] = row["image_hash"]
        return data

    # -- duplicates ---------------------------------------------------------------
    def check_duplicate(self, result: ScanResult) -> DuplicateCheck:
        """Compare a scan with confirmed transactions. Never saves anything."""
        fields = result.fields
        return self.find_matches(
            merchant=fields.merchant.value,
            date=fields.date.value,
            total=fields.total.value,
            image_hash=result.image_hash,
        )

    def find_matches(
        self,
        merchant: Optional[str],
        date: Optional[str],
        total: Optional[float],
        image_hash: Optional[str],
        exclude_id: Optional[int] = None,
    ) -> DuplicateCheck:
        """Core matching logic (also usable with corrected values)."""
        config = self.config
        check = DuplicateCheck()
        scan_date = _parse_iso(date)
        with self._connect() as connection:
            rows = connection.execute("SELECT * FROM transactions").fetchall()
        for row in rows:
            if exclude_id is not None and row["id"] == exclude_id:
                continue
            reasons: list[str] = []
            strength: Optional[str] = None
            score = 0.0

            if image_hash and row["image_hash"]:
                distance = hamming_distance(image_hash, row["image_hash"])
                if distance <= config.image_hash_max_distance:
                    reasons.append(f"same_image (hash distance {distance})")
                    strength = "strong"
                    score = max(score, 1.0 - distance / 64.0)

            same_total = (
                total is not None and row["total"] is not None
                and abs(float(total) - float(row["total"])) <= config.duplicate_amount_tolerance
            )
            row_date = _parse_iso(row["date"])
            day_gap = abs((scan_date - row_date).days) if scan_date and row_date else None
            similarity = merchant_similarity(merchant, row["merchant"])
            if same_total:
                if day_gap is not None and day_gap <= config.duplicate_date_window_days and similarity >= config.merchant_similarity_threshold:
                    reasons.append("same_total")
                    reasons.append(f"date_within_{config.duplicate_date_window_days}_day" if day_gap else "same_date")
                    reasons.append(f"similar_merchant ({similarity:.2f})")
                    strength = "strong"
                    score = max(score, 0.9)
                elif day_gap == 0:
                    reasons.append("same_total")
                    reasons.append("same_date")
                    reasons.append("different_or_unknown_merchant")
                    if strength is None:
                        strength = "weak"
                    score = max(score, 0.5)
            if strength is not None:
                check.matches.append(DuplicateMatch(transaction_id=int(row["id"]), score=score, strength=strength, reasons=reasons))
        check.matches.sort(key=lambda match: match.score, reverse=True)
        check.is_possible_duplicate = bool(check.matches)
        return check

    # -- confirmed transactions -----------------------------------------------
    def confirm_transaction(
        self,
        result: Union[ScanResult, dict[str, Any], str],
        corrections: Optional[dict[str, Any]] = None,
    ) -> int:
        """Save a user-reviewed transaction and return its id.

        Args:
            result: A ``ScanResult``, its JSON dict, or a ``receipt_id`` of a
                remembered scan.
            corrections: Fields the user edited, e.g.
                ``{"merchant": "Carrefour", "total": 250.5, "date": "2026-03-14"}``.
                Values here override the scanned ones.
        """
        corrections = corrections or {}
        image_hash: Optional[str] = None
        if isinstance(result, ScanResult):
            data = result.to_dict()
            image_hash = result.image_hash
        elif isinstance(result, str):
            pending = self.get_pending(result)
            if pending is None:
                raise KeyError(f"No scan found with receipt_id {result!r}")
            data = pending
            image_hash = pending.get("image_hash")
        else:
            data = dict(result)
            image_hash = data.get("image_hash")

        fields = data.get("fields", {})

        def pick(name: str) -> Any:
            if name in corrections and corrections[name] not in (None, ""):
                return corrections[name]
            return (fields.get(name) or {}).get("value")

        merchant = pick("merchant")
        total = pick("total")
        record = (
            data.get("receipt_id"),
            merchant,
            normalize_for_matching(merchant) if merchant else None,
            pick("date"),
            float(total) if total is not None else None,
            pick("currency") or "EGP",
            pick("category"),
            image_hash,
            dt.datetime.now().isoformat(timespec="seconds"),
        )
        with self._connect() as connection:
            cursor = connection.execute(
                "INSERT INTO transactions (receipt_id, merchant, merchant_normalized, date, total, currency, category, image_hash, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                record,
            )
            return int(cursor.lastrowid)

    def list_transactions(self, limit: int = 100) -> list[dict[str, Any]]:
        """Most recent confirmed transactions first."""
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id, receipt_id, merchant, date, total, currency, category, created_at FROM transactions ORDER BY id DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
        return [dict(row) for row in rows]

    def clear(self) -> None:
        """Delete all history (used by ``demo.py --reset-history``)."""
        with self._connect() as connection:
            connection.execute("DELETE FROM transactions")
            connection.execute("DELETE FROM pending_scans")
            # Restart transaction ids at 1 (AUTOINCREMENT keeps its counter here).
            connection.execute("DELETE FROM sqlite_sequence WHERE name = 'transactions'")


# ---------------------------------------------------------------------------
# Module-level helpers (use the default database from the config)
# ---------------------------------------------------------------------------
def get_store(config: Optional[PipelineConfig] = None) -> DuplicateStore:
    """Open the history database configured in ``config.duplicate_db_path``."""
    config = config or PipelineConfig.from_env()
    return DuplicateStore(config.resolved_db_path(), config)


def check_duplicate(result: ScanResult, config: Optional[PipelineConfig] = None) -> DuplicateCheck:
    """Check a scan against the default history database."""
    return get_store(config).check_duplicate(result)


def confirm_transaction(
    result: Union[ScanResult, dict[str, Any], str],
    corrections: Optional[dict[str, Any]] = None,
    config: Optional[PipelineConfig] = None,
) -> int:
    """Save a reviewed transaction to the default history database."""
    return get_store(config).confirm_transaction(result, corrections)
