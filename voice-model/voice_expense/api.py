"""REST API used by the mobile app (FastAPI).

Run:  uvicorn voice_expense.api:app --reload      then open http://127.0.0.1:8000/docs

The phone's speech recognizer turns speech into text on the device; the app sends
that text (or typed text) to parse-text.

WHY these endpoints:
    parse-text returns a DRAFT (nothing saved). The app shows it,
    highlights `needs_review` fields, lets the user edit, then calls confirm.
    Only confirm writes to the database and it stores which fields were
    edited, which gives us the real-world correction rate.

Every error has the same JSON shape: {"error_code": "...", "message": "..."}.
See docs/API.md for examples.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Optional

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import ValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import __version__
from .config import get_settings, resolve_now
from .extractor import get_llm
from .pipeline import process_text
from .schemas import ConfirmedTransaction, ConfirmRequest, ErrorResponse, ExpenseDraft, ParseTextRequest
from .storage import correction_stats, list_transactions, save_confirmed


logger = logging.getLogger("voice_expense.api")


class APIError(Exception):
    def __init__(self, status_code: int, error_code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
        self.message = message


_ERRORS: dict[int | str, dict[str, Any]] = {
    400: {"model": ErrorResponse, "description": "Bad input"},
    422: {"model": ErrorResponse, "description": "Validation error"},
}


app = FastAPI(
    title="Voice Expense Pipeline API",
    version=__version__,
    description=(
        "Turns typed text, or the text the phone's speech recognizer heard (Egyptian Arabic, English or mixed), "
        "into a draft transaction. "
        "The user reviews the draft and confirms it; only confirmed transactions are saved."
    ),
)
_cors_origins = [o.strip() for o in get_settings().cors_allowed_origins.split(",") if o.strip()]
if _cors_origins:  # CORS_ALLOWED_ORIGINS="" turns it off (backend-only deployments)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )


@app.exception_handler(APIError)
async def _api_error_handler(request: Request, exc: APIError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"error_code": exc.error_code, "message": exc.message})


@app.exception_handler(RequestValidationError)
async def _validation_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    parts = []
    for err in exc.errors():
        loc = ".".join(str(x) for x in err.get("loc", []) if x != "body")
        parts.append(f"{loc}: {err.get('msg', 'invalid')}" if loc else str(err.get("msg", "invalid")))
    return JSONResponse(status_code=422, content={"error_code": "validation_error", "message": "; ".join(parts)})


@app.exception_handler(StarletteHTTPException)
async def _http_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = {404: "not_found", 405: "method_not_allowed"}.get(exc.status_code, "http_error")
    return JSONResponse(status_code=exc.status_code, content={"error_code": code, "message": str(exc.detail)})


@app.exception_handler(Exception)
async def _unexpected_handler(request: Request, exc: Exception) -> JSONResponse:
    # Full details go to the server log; the client gets no internals (paths, SQL, keys...).
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"error_code": "internal_error", "message": "Unexpected server error"})


def _parse_reference(value: Optional[str | datetime]) -> datetime:
    settings = get_settings()
    try:
        return resolve_now(value, settings.timezone_name)
    except (ValueError, OverflowError) as exc:
        raise APIError(422, "invalid_reference_time", f"reference_time is not a valid ISO datetime: {exc}")


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    """Opening the service in a browser shows the API docs instead of a 404."""
    return RedirectResponse(url="/docs")


@app.get("/health", summary="Service status")
def health() -> dict[str, Any]:
    settings = get_settings()
    llm = get_llm(settings)
    return {
        "status": "ok",
        "version": __version__,
        "extractor_mode": settings.extractor_mode,
        "llm_provider": settings.llm_provider,
        "llm_available": llm.available,
        "llm_unavailable_reason": llm.unavailable_reason,
        "timezone": settings.timezone_name,
    }


@app.post("/v1/expenses/parse-text", response_model=ExpenseDraft, responses=_ERRORS,
          summary="Parse typed text or text from the phone's speech recognizer")
def parse_text(req: ParseTextRequest) -> ExpenseDraft:
    if not req.text.strip():
        raise APIError(400, "empty_text", "text is empty")
    if req.source == "typed" and (req.alternatives or req.speech_confidence is not None):
        raise APIError(422, "speech_fields_without_speech",
                       "alternatives and speech_confidence are only accepted with source=speech")
    ref = _parse_reference(req.reference_time)
    return process_text(req.text, now=ref, extractor=req.extractor, source=req.source,
                        alternatives=req.alternatives, speech_confidence=req.speech_confidence)


@app.post("/v1/expenses/confirm", response_model=ConfirmedTransaction, status_code=201, responses=_ERRORS,
          summary="Confirm (and optionally correct) a draft; saves it")
def confirm(req: ConfirmRequest) -> ConfirmedTransaction:
    try:
        return save_confirmed(req)
    except ValidationError as exc:
        msg = "; ".join(f"{'.'.join(str(x) for x in e.get('loc', []))}: {e.get('msg')}" for e in exc.errors())
        raise APIError(422, "invalid_correction", msg)
    except ValueError as exc:
        if str(exc) == "amount_required":
            raise APIError(422, "amount_required", "An amount is required before saving. Please enter the amount.")
        raise APIError(422, "invalid_correction", str(exc))


@app.get("/v1/expenses", response_model=list[ConfirmedTransaction], summary="List saved transactions (newest first)")
def list_expenses(limit: int = 50) -> list[ConfirmedTransaction]:
    if limit < 1 or limit > 1000:
        raise APIError(422, "invalid_limit", "limit must be between 1 and 1000")
    return list_transactions(limit=limit)


@app.get("/v1/expenses/stats", summary="Real-usage correction statistics")
def stats() -> dict[str, Any]:
    return correction_stats()
