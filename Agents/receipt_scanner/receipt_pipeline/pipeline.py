"""The receipt pipeline: image -> preprocess -> OCR -> parse -> checks -> JSON.

``ReceiptPipeline.scan`` NEVER raises. Each stage runs inside its own
try/except; a failing stage adds a readable message to ``errors`` and the
pipeline keeps going with whatever it has. For example, if item parsing
breaks, the merchant, date and total are still returned.
"""

from __future__ import annotations

import datetime as dt
import threading
from concurrent.futures import ThreadPoolExecutor
import time
import uuid
from pathlib import Path
from typing import Any, Callable, Optional

import numpy as np

from .categorizer import CategoryModel, categorize
from .config import PipelineConfig
from .consistency import check_consistency
from .duplicates import DuplicateStore, dhash
from .image_io import ImageSource, load_image
from .llm_fields import MergePolicy, apply_structured_fields
from .logging_utils import Timer, get_logger
from .ocr.base import OCREngine, OCRResult
from .ocr.registry import create_engine, get_engine
from .parsing.amounts import extract_amounts, find_money_tokens, total_from_items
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

# Which engine gives the second opinion in "auto" mode, by main engine.
# Chosen from our benchmark: PaddleOCR was the most accurate overall but
# weaker on dates, Tesseract fast and good on English, EasyOCR good on Arabic.
SECOND_OPINION_CHOICES: dict[str, list[str]] = {
    "paddleocr": ["tesseract", "paddleocr_general"],
    "tesseract": ["paddleocr", "easyocr"],
    "easyocr": ["tesseract"],
}
# Languages where the SECOND engine's reading wins a disagreement that no
# arithmetic check can settle. PaddleOCR beat Tesseract on every language;
# EasyOCR only on Arabic; Tesseract (as second opinion) never overrides.
SECOND_OPINION_PREFERENCE: dict[str, list[str]] = {
    "paddleocr": ["ar", "en", "mixed", "unknown"],
    # The general PaddleOCR model wins only on English-only receipts (decided
    # from the FIRST reading: on Arabic receipts its own text looks English).
    "paddleocr_general": ["en"],
    "easyocr": ["ar"],
    "tesseract": [],
}
CLOUD_ENGINE_NAMES = ("gemini", "google_vision")
# Engines that cannot read Arabic (PaddleOCR's general model). They go first
# on English-only receipts, and only the FIRST reading's language decides
# whether they win a disagreement (their own text never looks Arabic).
LATIN_ONLY_ENGINES: set[str] = {"paddleocr_general"}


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


def parse_reading(texts: list[str], confidences: list[float], config: PipelineConfig, today: dt.date) -> dict[str, Any]:
    """Parse OCR lines into the same dict shape Gemini returns (used for second opinions)."""
    amounts = extract_amounts(texts, confidences)
    date_field = extract_date(texts, confidences, config.date_order, today).field
    merchant = extract_merchant(texts, confidences, config.merchant_fuzzy_threshold)
    currency = detect_currency(texts, config.default_currency)
    items = extract_items(texts, confidences)
    return {
        "merchant": merchant.value,
        "date": date_field.value,
        "time": date_field.time,
        "currency": currency.value if currency.source == "detected" else None,
        "subtotal": amounts.subtotal.value,
        "tax": amounts.tax.value,
        "service": amounts.service.value,
        "discount": amounts.discount.value,
        "fees": amounts.fees.value,
        "total": amounts.total.value if not amounts.total.source.startswith("fallback") else None,
        "items": [
            {"name": item.name, "quantity": item.quantity, "unit_price": item.unit_price,
             "line_total": item.line_total, "confidence": item.confidence, "raw_line": item.raw_line}
            for item in items
        ],
        # Verified = the arithmetic checks out AND no safety check lowered it.
        "_total_verified": "crosscheck" in amounts.total.source and amounts.total.confidence >= 0.75,
        "_currency_confidence": currency.confidence,
    }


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
        # OCR models (PaddleOCR, EasyOCR) are not safe to call from two
        # threads at once, so one pipeline object scans one image at a time.
        # A web server can still answer other requests meanwhile.
        self._lock = threading.Lock()

    def warm_up(self) -> dict[str, Any]:
        """Load the OCR models now instead of during the first scan.

        Call it once when a server starts: PaddleOCR needs 5-20 s to load its
        models (and downloads them on the very first run). Returns which
        engines are ready, for logging. Never raises.
        """
        report: dict[str, Any] = {"engines": {}, "ms": 0}
        start = time.perf_counter()
        with self._lock:
            try:
                selection = get_engine(self.config, None, self._engine_cache)
                engines = [selection.engine] if selection.engine is not None else []
                if selection.engine is not None:
                    engines.extend(self._second_engines(selection.engine.name))
                blank = np.full((64, 256, 3), 255, dtype=np.uint8)
                for engine in engines:
                    prepare = getattr(engine, "prepare", None)
                    status = prepare() if callable(prepare) else engine.is_available()
                    if status[0] and engine.name not in CLOUD_ENGINE_NAMES and engine.name != "sidecar":
                        engine.recognize(blank)  # first inference compiles/initializes kernels
                    report["engines"][engine.name] = status[1]
                if not engines:
                    report["error"] = selection.error or "no OCR engine available"
            except Exception as exc:  # warm-up must never stop a server from starting
                report["error"] = f"{type(exc).__name__}: {exc}"
        report["ms"] = int((time.perf_counter() - start) * 1000)
        return report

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
            with self._lock:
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

        # ---- 2. Preprocess ------------------------------------------------------
        self._progress(progress, "preprocess", 15)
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

        # ---- 3. Choose engine and 4. OCR -------------------------------------------
        # In "auto" mode, if the chosen engine fails at scan time (for example
        # Gemini without internet or with a bad key), the next available engine
        # is tried, so a cloud problem never blocks the scan.
        self._progress(progress, "ocr", 30)
        failed_engines: set[str] = set()
        best: Optional[OCRResult] = None
        attempts: list[tuple[str, OCRResult]] = []
        best_name = "none"
        ocr_ms = 0.0
        while True:
            selection = get_engine(config, source_path, self._engine_cache, exclude=failed_engines)
            result.ocr.engines_tried.extend(selection.engines_tried)
            if selection.engine is None:
                if not failed_engines:
                    result.errors.append(selection.error or "No OCR engine is available.")
                break
            engine = selection.engine
            result.ocr.engine = engine.name
            with Timer() as timer:
                best, best_name, attempts, ocr_errors = self._run_ocr(engine, variants, original, source_path, result, progress)
            ocr_ms += timer.ms
            if best is not None:
                break
            result.errors.append(f"OCR with {engine.name} failed: " + " | ".join(ocr_errors or ["no result"]))
            if config.engine.lower() != "auto":
                break
            failed_engines.add(engine.name)
        timings["ocr"] = ocr_ms
        # An engine can be listed in several fallback rounds; keep its last status.
        unique_attempts: dict[str, Any] = {}
        for attempt_record in result.ocr.engines_tried:
            unique_attempts[attempt_record.name] = attempt_record
        result.ocr.engines_tried = list(unique_attempts.values())

        if best is None:
            result.status = STATUS_FAILED
            apply_review(result, config, today)
            return
        if result.errors and best is not None:
            # An earlier engine failed but a fallback engine worked: keep the
            # message as a warning, not an error.
            result.warnings.extend(result.errors)
            result.errors.clear()
        for line in best.lines:
            line.text = clean_ocr_text(line.text)  # drop invisible RTL/LTR marks
        best.lines = [line for line in best.lines if line.text]
        result.warnings.extend(best.warnings)
        result.ocr.variant = best_name
        result.ocr.mean_confidence = best.mean_confidence
        result.ocr.lines = [line.to_dict() for line in best.lines]
        result.debug_image = original if best_name == "original" else variants.get(best_name, original)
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
                fields.fees = amounts.fees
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
            if fields.total.value is None or fields.total.source.startswith("fallback"):
                self._safe(result, "total_from_items", lambda: self._total_from_items(result, texts))
            if best.structured:
                # Gemini also returned the fields directly: merge both readings.
                self._safe(result, "model_fields", lambda: apply_structured_fields(result, best.structured, today))
        timings["parse"] = timer.ms

        # ---- 5b. Second opinion from another engine (e.g. EasyOCR) ---------------
        if not best.structured and self._needs_second_opinion(result):
            with Timer() as timer:
                self._safe(result, "second_opinion", lambda: self._second_opinion(result, original, variants, source_path, today, progress))
            timings["ocr"] += timer.ms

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
                fees=fields.fees,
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

    def _second_engine(self, primary: str) -> Optional[OCREngine]:
        """The first engine to ask for a second opinion, or None (off, same engine or not installed)."""
        engines = self._second_engines(primary)
        return engines[0] if engines else None

    def _second_engines(self, primary: str, language: Optional[str] = None) -> list[OCREngine]:
        """Engines to ask, in order, while fields are still missing.

        In auto mode PaddleOCR (Arabic model) is followed by Tesseract, then by
        PaddleOCR's general model. On English-only receipts the general model
        goes first: it reads Latin text better than both.
        """
        setting = (self.config.second_opinion_engine or "").lower()
        base = primary.split("+")[0]
        if setting in ("", "none") or base == "sidecar" or base in CLOUD_ENGINE_NAMES:
            return []  # the sidecar is for parsing tests; cloud engines already return fields
        candidates = list(SECOND_OPINION_CHOICES.get(base, [])) if setting == "auto" else [setting]
        if not self.config.paddle_general_fallback:
            candidates = [name for name in candidates if name != "paddleocr_general"]
        if language == "en":
            candidates.sort(key=lambda name: name not in LATIN_ONLY_ENGINES)  # stable: Latin-only first
        engines = []
        for name in candidates:
            if name == base:
                continue
            engine = self._load_engine(name)
            if engine is not None:
                engines.append(engine)
        return engines

    def _load_engine(self, name: str) -> Optional[OCREngine]:
        """A cached engine by name, or None if unknown / not installed."""
        engine = self._engine_cache.get(name)
        if engine is None:
            try:
                engine = create_engine(name, self.config)
            except KeyError:
                return None
            self._engine_cache[name] = engine
        return engine if engine.is_available()[0] else None

    def _needs_second_opinion(self, result: ScanResult) -> bool:
        """Ask a second engine only when it can help: Arabic text, or a key field missing/unverified."""
        if not self._second_engines(result.ocr.engine):
            return False
        return self._fields_need_help(result)

    @staticmethod
    def _fields_need_help(result: ScanResult) -> bool:
        fields = result.fields
        total_verified = fields.total.value is not None and "crosscheck" in fields.total.source
        if not total_verified or fields.merchant.value is None or fields.date.value is None:
            return True
        # Everything was found and the total adds up. Arabic receipts still get
        # a second look at the shop name, unless it is a known shop (matched
        # in the merchant dictionary), which the second engine cannot improve.
        return result.language == "ar" and fields.merchant.source != "dictionary"

    def _second_opinion(
        self,
        result: ScanResult,
        original: np.ndarray,
        variants: dict[str, np.ndarray],
        source_path: Optional[Path],
        today: dt.date,
        progress: Optional[ProgressCallback],
    ) -> None:
        """Ask the extra engines in turn, each only while fields are still missing."""
        first_language = result.language
        for position, engine in enumerate(self._second_engines(result.ocr.engine, first_language)):
            if position > 0 and not self._still_missing(result):
                break
            self._one_more_opinion(engine, first_language, result, original, variants, source_path, today, progress)

    @staticmethod
    def _still_missing(result: ScanResult) -> bool:
        """After one extra reading: is anything still missing or unverified?"""
        fields = result.fields
        total_verified = fields.total.value is not None and "crosscheck" in fields.total.source
        return not total_verified or fields.merchant.value is None or fields.date.value is None

    def _one_more_opinion(
        self,
        engine: OCREngine,
        first_language: str,
        result: ScanResult,
        original: np.ndarray,
        variants: dict[str, np.ndarray],
        source_path: Optional[Path],
        today: dt.date,
        progress: Optional[ProgressCallback],
    ) -> None:
        """Read the receipt with one more engine, parse it, and merge it into ``result``."""
        name = engine.name
        ready, reason = engine.prepare()
        if not ready:
            return  # could not load: silently keep the first reading
        self._progress(progress, f"ocr:{name}", 72)
        other, _, _, errors = self._run_ocr(engine, variants, original, source_path, result, progress)
        if other is None or not other.lines:
            result.warnings.append(f"Second opinion from {name} failed: {' | '.join(errors) or 'no text'}")
            return
        texts = [clean_ocr_text(line.text) for line in other.lines]
        confidences = [line.confidence for line in other.lines]
        reading = parse_reading(texts, confidences, self.config, today)
        # Decide the language from BOTH readings: Tesseract often garbles Arabic
        # so badly that its text no longer looks Arabic, while EasyOCR's does.
        other_language = detect_language(texts)
        preferred = self.config.second_opinion_prefer_languages or SECOND_OPINION_PREFERENCE.get(name, [])
        if isinstance(preferred, str):  # set from an environment variable: "ar,mixed"
            preferred = [part.strip() for part in preferred.split(",") if part.strip()]
        if name in LATIN_ONLY_ENGINES:
            # Its own text never looks Arabic, so only the first reading decides.
            prefer_other = first_language in preferred
        else:
            prefer_other = result.language in preferred or other_language in preferred
        policy = MergePolicy(
            source=name,
            prefer_other=prefer_other,
            other_total_verified=reading.pop("_total_verified"),
            recheck_arithmetic=False,
        )
        if other_language == "ar" and result.language != "ar" and "ar" in preferred:
            # Engines trusted on Arabic (EasyOCR, PaddleOCR) do not turn English
            # into Arabic letters, so an Arabic second reading means the
            # receipt really is Arabic.
            result.language = other_language
        apply_structured_fields(result, reading, today, policy)
        result.ocr.engine = f"{result.ocr.engine}+{name}"
        result.warnings.append(f"A second engine ({name}) also read this receipt and the two readings were merged.")

    @staticmethod
    def _total_from_items(result: ScanResult, texts: list[str]) -> None:
        """Replace a weak fallback total with the items sum when that sum is printed on the receipt."""
        if not result.items:
            return
        items_sum = round(sum(item.line_total or 0.0 for item in result.items), 2)
        item_lines = {item.line_index for item in result.items if item.line_index is not None}
        recovered = total_from_items(texts, items_sum, item_lines)
        if recovered is not None:
            result.fields.total = recovered
            result.warnings.append(f"No readable 'Total' line; the items add up to {items_sum:.2f}, which is printed on the receipt.")

    def _run_ocr(
        self,
        engine: OCREngine,
        variants: dict[str, np.ndarray],
        original: np.ndarray,
        source_path: Optional[Path],
        result: ScanResult,
        progress: Optional[ProgressCallback],
    ) -> tuple[Optional[OCRResult], str, list[tuple[str, OCRResult]], list[str]]:
        """OCR one or more preprocessing variants with one engine and keep the best.

        Returns ``(best_result, best_variant_name, all_successful_attempts, error_messages)``.
        """
        config = self.config
        if getattr(engine, "uses_original_image", False):
            # Cloud models read colour photos best and are billed per call.
            images = {"original": original}
            names = ["original"]
        elif engine.name == "sidecar":
            images = variants
            names = [next(iter(variants))]  # the sidecar ignores pixels
        elif getattr(engine, "preferred_variants", None):
            # Deep-learning engines (EasyOCR, PaddleOCR) read one gray image.
            images = variants
            names = [name for name in engine.preferred_variants if name in variants] or list(variants)[:1]
        else:
            images = variants
            usable = [name for name in config.variants if name in variants]
            names = usable[: max(1, config.max_variants)] if config.try_multiple_variants else usable[:1]
            if not names:
                names = list(variants)[:1]
        best: Optional[OCRResult] = None
        best_name, best_score = "none", -1.0
        attempts: list[tuple[str, OCRResult]] = []
        errors: list[str] = []
        # Tesseract runs as a separate program, so the variants can be read at
        # the same time: the wait is one variant instead of up to three. The
        # results are then judged in the usual order, so the outcome is the
        # same as reading them one by one.
        parallel = (
            config.parallel_variants and len(names) > 1
            and not getattr(engine, "preferred_variants", None)
            and not getattr(engine, "uses_original_image", False)
            and engine.name != "sidecar"
        )
        futures: dict[str, Any] = {}
        pool: Optional[ThreadPoolExecutor] = None
        if parallel:
            pool = ThreadPoolExecutor(max_workers=len(names), thread_name_prefix=f"ocr-{engine.name}")
            futures = {name: pool.submit(self._recognize_safely, engine, images[name], source_path) for name in names}
        try:
            with Timer() as timer:
                for position, name in enumerate(names):
                    if not parallel and position > 0 and timer.elapsed_ms() > config.variant_time_budget_ms:
                        result.warnings.append(f"Time budget reached after {position} preprocessing variant(s); skipped the rest.")
                        break
                    self._progress(progress, f"ocr:{name}", 30 + int(40 * position / max(1, len(names))))
                    if parallel:
                        attempt = futures[name].result()
                    else:
                        attempt = self._recognize_safely(engine, images[name], source_path)
                    if self._judge_attempt(name, attempt, attempts, errors):
                        score, cross_checked = score_ocr_result(attempt)
                        if score > best_score:
                            best, best_name, best_score = attempt, name, score
                        if cross_checked and score >= config.variant_early_stop_score:
                            break  # good enough: skip the remaining variants to save time
        finally:
            if pool is not None:
                pool.shutdown(wait=False, cancel_futures=True)
        return best, best_name, attempts, errors

    @staticmethod
    def _recognize_safely(engine: OCREngine, image: np.ndarray, source_path: Optional[Path]) -> OCRResult:
        try:
            return engine.recognize(image, source_path)
        except Exception as exc:  # engines should not raise, but be safe
            return OCRResult(engine_name=engine.name, error=f"{type(exc).__name__}: {exc}")

    @staticmethod
    def _judge_attempt(name: str, attempt: OCRResult, attempts: list, errors: list[str]) -> bool:
        """Record one variant's result; False if it failed."""
        if attempt.error:
            errors.append(f"{name}: {attempt.error}")
            return False
        attempts.append((name, attempt))
        return True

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
                    fields.fees = amounts.fees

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
