"""The receipt pipeline: image -> preprocess -> OCR -> parse -> checks -> JSON.

``ReceiptPipeline.scan`` NEVER raises. Each stage runs inside its own
try/except; a failing stage adds a readable message to ``errors`` and the
pipeline keeps going with whatever it has. For example, if item parsing
breaks, the merchant, date and total are still returned.
"""

from __future__ import annotations

import datetime as dt
import uuid
from pathlib import Path
from typing import Any, Callable, Optional

import numpy as np

from .categorizer import CategoryModel, categorize
from .config import PipelineConfig
from .consistency import check_consistency
from .duplicates import DuplicateStore, dhash
from .image_io import ImageSource, load_image
from .logging_utils import Timer, get_logger
from .ocr.base import OCREngine, OCRResult
from .ocr.registry import get_engine
from .parsing.amounts import extract_amounts, find_money_tokens
from .parsing.currency import detect_currency
from .parsing.dates import extract_date, line_has_date
from .parsing.items import extract_items
from .parsing.keywords import classify_line
from .parsing.language import detect_language
from .parsing.merchant import extract_merchant
from .preprocessing import preprocess
from .review import apply_review
from .schemas import STATUS_FAILED, STATUS_OK, STATUS_PARTIAL, TIMING_STAGES, ScanResult
from .text_normalize import clean_ocr_text

logger = get_logger(__name__)

ProgressCallback = Callable[[str, int], None]


def score_ocr_result(ocr: OCRResult) -> tuple[float, bool]:
    """Score an OCR attempt so the best preprocessing variant can be chosen.

    Score = mean line confidence x fraction of lines that contain something
    we recognize (an amount, a date or a receipt keyword). Multiplying by the
    "useful" fraction stops a variant that is confidently reading garbage
    from winning. If the amounts also cross-check (subtotal + tax + service
    - discount = total), the score gets a 25% bonus: arithmetic that adds up
    is the strongest sign that the digits were read correctly.

    Returns:
        ``(score, amounts_cross_check)``
    """
    if not ocr.lines:
        return 0.0, False
    useful = 0
    for line in ocr.lines:
        if find_money_tokens(line.text) or line_has_date(line.text) or classify_line(line.text).kind is not None:
            useful += 1
    score = ocr.mean_confidence * (useful / len(ocr.lines)) + 0.01 * ocr.mean_confidence
    try:
        amounts = extract_amounts([line.text for line in ocr.lines], [line.confidence for line in ocr.lines])
        cross_checked = "crosscheck" in amounts.total.source
    except Exception:
        cross_checked = False
    if cross_checked:
        score *= 1.25
    return score, cross_checked


class ReceiptPipeline:
    """Scan receipt images into structured ``ScanResult`` objects.

    Example::

        pipeline = ReceiptPipeline()
        result = pipeline.scan("receipt.jpg")
        print(result.to_json())
    """

    def __init__(
        self,
        config: Optional[PipelineConfig] = None,
        duplicate_store: Optional[DuplicateStore] = None,
        category_model: Optional[CategoryModel] = None,
    ) -> None:
        self.config = config or PipelineConfig.from_env()
        self._engine_cache: dict[str, OCREngine] = {}
        self._store = duplicate_store
        self.category_model = category_model

    # ------------------------------------------------------------------
    @property
    def store(self) -> Optional[DuplicateStore]:
        """The duplicate-history store (created on first use)."""
        if self._store is None and self.config.check_duplicates:
            self._store = DuplicateStore(self.config.resolved_db_path(), self.config)
        return self._store

    def _today(self) -> dt.date:
        if self.config.today:
            return dt.date.fromisoformat(self.config.today)
        return dt.date.today()

    @staticmethod
    def _progress(callback: Optional[ProgressCallback], stage: str, percent: int) -> None:
        """Report progress without letting a broken callback break the scan."""
        if callback is None:
            return
        try:
            callback(stage, percent)
        except Exception as exc:
            logger.debug("progress callback failed: %s", exc)

    # ------------------------------------------------------------------
    def scan(
        self,
        image: ImageSource,
        image_id: Optional[str] = None,
        progress_callback: Optional[ProgressCallback] = None,
    ) -> ScanResult:
        """Scan one receipt image.

        Args:
            image: File path, raw bytes, PIL image or numpy array.
            image_id: Optional id to use as ``receipt_id`` (random if omitted).
            progress_callback: Optional ``f(stage_name, percent)`` for UI progress.

        Returns:
            A ``ScanResult``; call ``.to_dict()`` / ``.to_json()`` for the JSON contract.
        """
        result = ScanResult(receipt_id=image_id or uuid.uuid4().hex[:12])
        timings = {stage: 0.0 for stage in TIMING_STAGES}
        total_timer = Timer().__enter__()
        try:
            self._run(image, result, timings, progress_callback)
        except Exception as exc:  # The stages catch their own errors; this is the last safety net.
            logger.exception("Unexpected pipeline error")
            result.errors.append(f"Unexpected error: {type(exc).__name__}: {exc}")
            result.status = STATUS_FAILED
            try:
                apply_review(result, self.config, self._today())
            except Exception:
                result.review_required = True
        timings["total"] = total_timer.elapsed_ms()
        result.timings_ms = {stage: int(round(value)) for stage, value in timings.items()}
        result.warnings = list(dict.fromkeys(result.warnings))  # de-duplicate, keep order
        self._progress(progress_callback, "done", 100)
        return result

    # ------------------------------------------------------------------
    def _run(
        self,
        image: ImageSource,
        result: ScanResult,
        timings: dict[str, float],
        progress: Optional[ProgressCallback],
    ) -> None:
        config = self.config
        today = self._today()

        # ---- 1. Load -----------------------------------------------------
        self._progress(progress, "load", 5)
        with Timer() as timer:
            loaded = load_image(image, config.max_file_mb)
        timings["load"] = timer.ms
        result.warnings.extend(loaded.warnings)
        if not loaded.ok:
            result.errors.append(loaded.error or "The image could not be loaded.")
            result.status = STATUS_FAILED
            apply_review(result, config, today)
            return
        assert loaded.image is not None
        original: np.ndarray = loaded.image
        source_path: Optional[Path] = loaded.source_path
        result.source_path = str(source_path) if source_path else None
        try:
            result.image_hash = dhash(original)
        except Exception as exc:
            result.warnings.append(f"Could not compute image hash: {exc}")

        # ---- 2. Choose engine, 3. Preprocess -----------------------------------
        self._progress(progress, "preprocess", 15)
        selection = get_engine(config, source_path, self._engine_cache)
        result.ocr.engines_tried = selection.engines_tried
        variants: dict[str, np.ndarray] = {}
        with Timer() as timer:
            try:
                prepared = preprocess(original, config)
                variants = prepared.variants
                result.warnings.extend(prepared.warnings)
            except Exception as exc:
                result.errors.append(f"Preprocessing failed ({type(exc).__name__}: {exc}); using the original image.")
                variants = {"original": original}
        timings["preprocess"] = timer.ms

        if selection.engine is None:
            result.errors.append(selection.error or "No OCR engine is available.")
            result.status = STATUS_FAILED
            apply_review(result, config, today)
            return
        engine = selection.engine
        result.ocr.engine = engine.name

        # ---- 4. OCR (one or more variants) -----------------------------------
        self._progress(progress, "ocr", 30)
        best: Optional[OCRResult] = None
        attempts: list[tuple[str, OCRResult]] = []
        best_name = "none"
        best_score = -1.0
        ocr_errors: list[str] = []
        with Timer() as timer:
            if engine.name == "sidecar":
                names = [next(iter(variants))]  # the sidecar ignores pixels
            elif config.try_multiple_variants:
                names = [name for name in config.variants if name in variants][: max(1, config.max_variants)]
            else:
                names = [name for name in config.variants if name in variants][:1]
            if not names:
                names = list(variants)[:1]
            for position, name in enumerate(names):
                if position > 0 and timer.elapsed_ms() > config.variant_time_budget_ms:
                    result.warnings.append(
                        f"Time budget reached after {position} preprocessing variant(s); skipped the rest."
                    )
                    break
                self._progress(progress, f"ocr:{name}", 30 + int(40 * position / max(1, len(names))))
                try:
                    attempt = engine.recognize(variants[name], source_path)
                except Exception as exc:  # engines should not raise, but be safe
                    attempt = OCRResult(engine_name=engine.name, error=f"{type(exc).__name__}: {exc}")
                if attempt.error:
                    ocr_errors.append(f"{name}: {attempt.error}")
                    continue
                attempts.append((name, attempt))
                score, cross_checked = score_ocr_result(attempt)
                if score > best_score:
                    best, best_name, best_score = attempt, name, score
                if cross_checked and score >= config.variant_early_stop_score:
                    break  # good enough: skip the remaining variants to save time
        timings["ocr"] = timer.ms

        if best is None:
            result.errors.append("OCR failed: " + " | ".join(ocr_errors or ["no result"]))
            result.status = STATUS_FAILED
            apply_review(result, config, today)
            return
        for line in best.lines:
            line.text = clean_ocr_text(line.text)  # drop invisible RTL/LTR marks
        best.lines = [line for line in best.lines if line.text]
        result.warnings.extend(best.warnings)
        result.ocr.variant = best_name
        result.ocr.mean_confidence = best.mean_confidence
        result.ocr.lines = [line.to_dict() for line in best.lines]
        result.debug_image = variants.get(best_name, original)
        if not best.lines:
            result.errors.append("No text was found on the image. Is it a receipt, and is it in focus?")
            result.status = STATUS_FAILED
            apply_review(result, config, today)
            return

        # ---- 5. Parse ---------------------------------------------------------
        self._progress(progress, "parse", 75)
        texts = [line.text for line in best.lines]
        confidences = [line.confidence for line in best.lines]
        fields = result.fields
        with Timer() as timer:
            self._safe(result, "language", lambda: setattr(result, "language", detect_language(texts)))

            def _amounts() -> None:
                amounts = extract_amounts(texts, confidences)
                fields.total, fields.subtotal = amounts.total, amounts.subtotal
                fields.tax, fields.service, fields.discount = amounts.tax, amounts.service, amounts.discount
                result.warnings.extend(amounts.warnings)

            def _date() -> None:
                extraction = extract_date(texts, confidences, config.date_order, today)
                fields.date = extraction.field
                result.warnings.extend(extraction.warnings)

            self._safe(result, "amounts", _amounts)
            self._safe(result, "date", _date)
            self._safe(result, "currency", lambda: setattr(fields, "currency", detect_currency(texts, config.default_currency)))
            self._safe(result, "merchant", lambda: setattr(fields, "merchant", extract_merchant(texts, confidences, config.merchant_fuzzy_threshold)))
            self._safe(result, "items", lambda: setattr(result, "items", extract_items(texts, confidences)))
            if len(attempts) > 1:
                self._safe(result, "variant_fill", lambda: self._fill_from_other_variants(result, best, attempts, today))
        timings["parse"] = timer.ms

        # ---- 6. Categorize -------------------------------------------------------
        self._progress(progress, "categorize", 82)
        with Timer() as timer:
            self._safe(result, "category", lambda: setattr(fields, "category", categorize(
                fields.merchant.value, fields.merchant.category_hint,
                [item.name for item in result.items], "\n".join(texts), self.category_model,
            )))
        timings["categorize"] = timer.ms

        # ---- 7. Consistency ----------------------------------------------------------
        with Timer() as timer:
            self._safe(result, "consistency", lambda: setattr(result, "consistency", check_consistency(
                result.items, fields.total, fields.subtotal, fields.tax, fields.service, fields.discount,
            )))
        timings["consistency"] = timer.ms

        # ---- 8. Duplicates ---------------------------------------------------------------
        self._progress(progress, "duplicates", 90)
        with Timer() as timer:
            if config.check_duplicates:
                def _duplicates() -> None:
                    store = self.store
                    if store is not None:
                        result.duplicate_check = store.check_duplicate(result)

                self._safe(result, "duplicates", _duplicates)
        timings["duplicates"] = timer.ms

        # ---- 9. Status and review -------------------------------------------------------
        found = sum(value is not None for value in (fields.merchant.value, fields.date.value, fields.total.value))
        result.status = STATUS_OK if found == 3 else STATUS_PARTIAL if found > 0 else STATUS_FAILED
        if result.status == STATUS_FAILED:
            result.errors.append("No merchant, date or total could be read from the text.")
        apply_review(result, config, today)

        if config.check_duplicates and self.store is not None:
            # Remember the scan so /confirm can find it by receipt_id. This is
            # NOT a saved transaction.
            self._safe(result, "history", lambda: self.store.remember_scan(result))  # type: ignore[union-attr]

    def _fill_from_other_variants(
        self,
        result: ScanResult,
        best: OCRResult,
        attempts: list[tuple[str, OCRResult]],
        today: dt.date,
    ) -> None:
        """Fill fields the winning variant missed using the other OCR attempts.

        Different preprocessing variants fail on different lines (one blurs a
        date, another loses the merchant). If the best variant has no date,
        merchant or keyword total, we look for it in the other variants that
        were already OCR'd, with slightly lower confidence.
        """
        fields = result.fields
        for name, attempt in attempts:
            if attempt is best or not attempt.lines:
                continue
            texts = [line.text for line in attempt.lines]
            confidences = [line.confidence for line in attempt.lines]
            if fields.date.value is None:
                candidate = extract_date(texts, confidences, self.config.date_order, today).field
                if candidate.value:
                    candidate.confidence *= 0.9
                    candidate.source += f"(variant:{name})"
                    candidate.line_index = None  # line numbers refer to another OCR run
                    fields.date = candidate
            if fields.merchant.value is None:
                merchant = extract_merchant(texts, confidences, self.config.merchant_fuzzy_threshold)
                if merchant.value:
                    merchant.confidence *= 0.9
                    merchant.line_index = None
                    fields.merchant = merchant
            if fields.total.value is None or "crosscheck" not in fields.total.source:
                amounts = extract_amounts(texts, confidences)
                if amounts.total.value is not None and "crosscheck" in amounts.total.source:
                    amounts.total.confidence *= 0.95
                    amounts.total.source += f"(variant:{name})"
                    amounts.total.line_index = None
                    fields.total = amounts.total
                    fields.subtotal, fields.tax = amounts.subtotal, amounts.tax
                    fields.service, fields.discount = amounts.service, amounts.discount

    @staticmethod
    def _safe(result: ScanResult, stage: str, action: Callable[[], Any]) -> None:
        """Run one step; on failure record a readable error and continue."""
        try:
            action()
        except Exception as exc:
            logger.exception("Stage %s failed", stage)
            result.errors.append(f"{stage} step failed: {type(exc).__name__}: {exc}")


def scan_receipt(image: ImageSource, image_id: Optional[str] = None, **overrides: Any) -> ScanResult:
    """One-call convenience wrapper.

    Example::

        from receipt_pipeline import scan_receipt
        result = scan_receipt("receipt.jpg", engine="tesseract")
        print(result.fields.total.value)
    """
    config = PipelineConfig.from_env(**overrides)
    return ReceiptPipeline(config).scan(image, image_id=image_id)
