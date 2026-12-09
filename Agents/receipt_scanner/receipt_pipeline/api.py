"""Optional REST API for the mobile app (FastAPI).

Install:  pip install -r requirements-api.txt
Run:      uvicorn receipt_pipeline.api:app --host 0.0.0.0 --port 8000

At startup the default pipeline loads its OCR models in the background
(set RECEIPT_API_WARMUP=0 to skip), so the first /scan is not slow.
Use ONE worker process per CPU-heavy OCR model set (``--workers 1``); each
worker loads its own copy of the models (~1 GB RAM with PaddleOCR).
See INTEGRATION.md for request/response examples.

Endpoints:
    GET  /health    version + OCR engine availability
    POST /scan      multipart image -> JSON contract (never saves a transaction)
    POST /confirm   user-corrected fields + receipt_id -> saved transaction id
    GET  /history   recent confirmed transactions

If FastAPI is not installed, importing this module prints how to install it
and sets ``app = None``; the rest of the project is unaffected.
"""

from __future__ import annotations

import os
import threading
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Optional

from .config import PipelineConfig
from .duplicates import DuplicateStore
from .image_io import load_image
from .logging_utils import get_logger
from .ocr.registry import list_engines
from .pipeline import ReceiptPipeline
from .schemas import PIPELINE_VERSION

logger = get_logger(__name__)

try:
    from fastapi import FastAPI, File, Query, Request, UploadFile
    from fastapi.responses import JSONResponse
    from pydantic import BaseModel
    from starlette.concurrency import run_in_threadpool

    FASTAPI_AVAILABLE = True
except ImportError:  # pragma: no cover - depends on the environment
    FASTAPI_AVAILABLE = False
    print("FastAPI is not installed. To use the API run: pip install -r requirements-api.txt")

BAD_UPLOAD = {
    "en": "The uploaded file is not a readable receipt image. Please upload a JPG or PNG photo.",
    "ar": "الملف المرفوع ليس صورة فاتورة صالحة. برجاء رفع صورة بصيغة JPG أو PNG.",
}
SERVER_ERROR = {
    "en": "Something went wrong while scanning. Please try again or enter the details by hand.",
    "ar": "حدث خطأ أثناء قراءة الفاتورة. برجاء المحاولة مرة أخرى أو إدخال البيانات يدوي\u064bا.",
}
NOT_FOUND = {
    "en": "This scan was not found. Please scan the receipt again.",
    "ar": "لم يتم العثور على هذه العملية. برجاء تصوير الفاتورة مرة أخرى.",
}

BAD_ENGINE = {
    "en": "Unknown OCR engine. Use auto, paddleocr, tesseract or easyocr.",
    "ar": "محرك قراءة غير معروف. استخدم auto أو paddleocr أو tesseract أو easyocr.",
}
ALLOWED_ENGINES = ("auto", "paddleocr", "tesseract", "easyocr", "gemini", "google_vision")

_PIPELINES: dict[tuple[str, bool], ReceiptPipeline] = {}
_PIPELINES_LOCK = threading.Lock()
WARMUP_STATUS: dict[str, Any] = {"state": "not_started"}


def _pipeline(engine: str, check_duplicates: bool) -> ReceiptPipeline:
    """One pipeline per (engine, duplicate setting), reused so OCR models stay loaded."""
    key = (engine, check_duplicates)
    with _PIPELINES_LOCK:
        if key not in _PIPELINES:
            _PIPELINES[key] = ReceiptPipeline(PipelineConfig.from_env(engine=engine, check_duplicates=check_duplicates))
        return _PIPELINES[key]


def _warm_up_default_pipeline() -> None:
    """Load the default engines (PaddleOCR + Tesseract) so the first scan is fast."""
    WARMUP_STATUS["state"] = "running"
    report = _pipeline("auto", True).warm_up()
    WARMUP_STATUS.update(report)
    WARMUP_STATUS["state"] = "failed" if report.get("error") else "done"
    logger.info("OCR warm-up: %s", WARMUP_STATUS)


def _store() -> DuplicateStore:
    config = PipelineConfig.from_env()
    return DuplicateStore(config.resolved_db_path(), config)


if FASTAPI_AVAILABLE:

    class ConfirmRequest(BaseModel):
        """Fields the user reviewed in the app. Omitted fields keep the scanned value."""

        receipt_id: str
        merchant: Optional[str] = None
        date: Optional[str] = None
        total: Optional[float] = None
        currency: Optional[str] = None
        category: Optional[str] = None

    @asynccontextmanager
    async def _lifespan(_app: Any) -> AsyncIterator[None]:
        if os.environ.get("RECEIPT_API_WARMUP", "1").strip().lower() not in ("0", "false", "no", "off"):
            # In a thread: the server accepts requests (e.g. /health) while models load.
            threading.Thread(target=_warm_up_default_pipeline, name="ocr-warmup", daemon=True).start()
        yield

    app = FastAPI(title="Receipt Scanner API", version=PIPELINE_VERSION, lifespan=_lifespan)

    @app.exception_handler(Exception)
    async def _unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        # Log the details for developers, but never send a stack trace to the client.
        logger.exception("Unhandled API error on %s", request.url.path)
        return JSONResponse(status_code=500, content={"error": SERVER_ERROR})

    @app.get("/health")
    def health() -> dict[str, Any]:
        """Version and which OCR engines are available."""
        engines = [status.to_dict() for status in list_engines(PipelineConfig.from_env())]
        real = [e["name"] for e in engines if e["available"] and e["name"] != "sidecar"]
        return {
            "status": "ok",
            "version": PIPELINE_VERSION,
            "real_ocr_available": bool(real),
            "warmup": dict(WARMUP_STATUS),
            "engines": engines,
        }

    @app.post("/scan")
    async def scan(
        file: UploadFile = File(...),
        engine: str = Query("auto", description="auto | paddleocr | tesseract | easyocr"),
        check_duplicates: bool = Query(True),
    ) -> JSONResponse:
        """Scan an uploaded receipt photo and return the JSON contract."""
        engine = engine.strip().lower()
        if engine not in ALLOWED_ENGINES:
            return JSONResponse(status_code=400, content={"error": BAD_ENGINE})
        data = await file.read()
        config = PipelineConfig.from_env()
        loaded = load_image(data, config.max_file_mb)
        if not loaded.ok:
            return JSONResponse(status_code=400, content={"error": BAD_UPLOAD, "detail": loaded.error})
        pipeline = _pipeline(engine, check_duplicates)
        # OCR is CPU-heavy and blocking: run it in a worker thread so the
        # server can keep answering other requests (e.g. /health).
        result = await run_in_threadpool(pipeline.scan, data)
        return JSONResponse(status_code=200, content=result.to_dict())

    @app.post("/confirm")
    def confirm(request: ConfirmRequest) -> JSONResponse:
        """Save the user-reviewed transaction (the ONLY endpoint that saves)."""
        payload = request.model_dump() if hasattr(request, "model_dump") else request.dict()
        receipt_id = payload.pop("receipt_id")
        corrections = {key: value for key, value in payload.items() if value is not None}
        store = _store()
        try:
            transaction_id = store.confirm_transaction(receipt_id, corrections)
        except KeyError:
            return JSONResponse(status_code=404, content={"error": NOT_FOUND})
        return JSONResponse(status_code=200, content={"transaction_id": transaction_id, "receipt_id": receipt_id})

    @app.get("/history")
    def history(limit: int = Query(50, ge=1, le=500)) -> dict[str, Any]:
        """Most recent confirmed transactions."""
        return {"transactions": _store().list_transactions(limit)}

else:
    app = None
