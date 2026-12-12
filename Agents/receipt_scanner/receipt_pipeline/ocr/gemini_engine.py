"""Gemini engine: Google's multimodal model reads the receipt in one call.

Unlike a classic OCR engine, Gemini is a vision-language model: it looks at
the photo and returns BOTH the text lines and the fields we need (merchant,
date, total, items) as JSON. The pipeline still runs its own rule-based
parsers on the returned lines and compares the two answers (see
``receipt_pipeline/llm_fields.py``), so arithmetic checks, duplicate
detection and review flags keep working the same way.

Setup:
    1. Get a key at https://aistudio.google.com (Get API key).
    2. Windows PowerShell:  $env:GEMINI_API_KEY="..."
       Linux/macOS/Colab:   export GEMINI_API_KEY=...
    3. Optional: choose the model with RECEIPT_GEMINI_MODEL (default in config.py).

Privacy: the receipt photo is sent to Google's servers. Check Google's terms
for the free tier (data may be used to improve their products) before using
real users' receipts.

The request is sent with the documented ``generateContent`` REST endpoint.
Google has changed how JSON output is requested over time, so we try the
current format first and fall back to older formats if the API rejects it.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any, Optional

import numpy as np

from ..config import PipelineConfig
from .base import OCRLine, OCRResult
from .http_utils import CloudError, encode_image, post_json

ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

# Gemini gives no per-line confidence, so lines get this nominal value.
NOMINAL_CONFIDENCE = 0.9

PROMPT = """You are reading a photo of a shop receipt, usually from Egypt, printed in Arabic, English or both.
Return ONLY a JSON object with these keys:
- "lines": every printed text line from top to bottom, exactly as printed. Keep Arabic words in normal reading order. Keep numbers exactly as printed (do not convert Arabic-Indic digits). Skip barcode stripes.
- "merchant": the shop or company name (not the branch, address or cashier), or null.
- "date": purchase date as YYYY-MM-DD (Egyptian receipts write day/month/year), or null.
- "time": purchase time as HH:MM in 24-hour format, or null.
- "currency": ISO code such as EGP, or null if no currency is printed.
- "subtotal", "tax", "service", "discount", "total": numbers, or null when not printed. "total" is the amount the customer had to pay, NOT the cash handed over and NOT the change.
- "items": list of purchased items, each {"name": string as printed, "quantity": number, "unit_price": number or null, "line_total": number}.
Do not guess values that are not printed; use null instead."""

_NUMBER_OR_NULL = {"type": ["number", "null"]}
RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "lines": {"type": "array", "items": {"type": "string"}},
        "merchant": {"type": ["string", "null"]},
        "date": {"type": ["string", "null"]},
        "time": {"type": ["string", "null"]},
        "currency": {"type": ["string", "null"]},
        "subtotal": _NUMBER_OR_NULL,
        "tax": _NUMBER_OR_NULL,
        "service": _NUMBER_OR_NULL,
        "discount": _NUMBER_OR_NULL,
        "total": _NUMBER_OR_NULL,
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "quantity": {"type": "number"},
                    "unit_price": _NUMBER_OR_NULL,
                    "line_total": {"type": "number"},
                },
                "required": ["name", "line_total"],
            },
        },
    },
    "required": ["lines", "merchant", "date", "total", "items"],
}


def build_request_bodies(image_b64: str, mime_type: str) -> list[tuple[str, dict[str, Any]]]:
    """Request bodies to try in order: current JSON format, legacy JSON format, plain prompt."""
    contents = [{
        "role": "user",
        "parts": [
            {"inlineData": {"mimeType": mime_type, "data": image_b64}},
            {"text": PROMPT},
        ],
    }]
    return [
        ("responseFormat", {
            "contents": contents,
            "generationConfig": {
                "temperature": 0,
                "responseFormat": {"text": {"mimeType": "application/json", "schema": RESPONSE_SCHEMA}},
            },
        }),
        ("responseMimeType", {
            "contents": contents,
            "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
        }),
        ("prompt_only", {"contents": contents, "generationConfig": {"temperature": 0}}),
    ]


def extract_text(response: dict[str, Any]) -> str:
    """Join the text parts of the first candidate (skipping 'thought' parts)."""
    candidates = response.get("candidates") or []
    if not candidates:
        feedback = response.get("promptFeedback", {})
        reason = feedback.get("blockReason") or "no candidates returned"
        raise CloudError(f"Gemini returned no answer ({reason}).")
    parts = (candidates[0].get("content") or {}).get("parts") or []
    texts = [part.get("text", "") for part in parts if isinstance(part, dict) and not part.get("thought")]
    text = "".join(texts).strip()
    if not text:
        raise CloudError(f"Gemini returned an empty answer (finishReason={candidates[0].get('finishReason')}).")
    return text


def parse_json_answer(text: str) -> dict[str, Any]:
    """Parse the model's JSON, tolerating ```json fences or text around it."""
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.IGNORECASE)
    try:
        data = json.loads(cleaned)
    except ValueError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start < 0 or end <= start:
            raise CloudError("Gemini's answer was not JSON.") from None
        try:
            data = json.loads(cleaned[start:end + 1])
        except ValueError:
            raise CloudError("Gemini's answer was not valid JSON.") from None
    if not isinstance(data, dict):
        raise CloudError("Gemini's answer was JSON but not an object.")
    return data


class GeminiEngine:
    """Receipt reading with a Gemini model (needs an API key and internet)."""

    name = "gemini"
    uses_original_image = True

    def __init__(self, config: Optional[PipelineConfig] = None) -> None:
        self.config = config or PipelineConfig()
        # Remember which request format worked so later scans skip failures.
        self._working_format: Optional[str] = None

    def is_available(self) -> tuple[bool, str]:
        if self.name in self.config.disabled_engines:
            return False, "disabled by configuration (RECEIPT_DISABLED_ENGINES)"
        if not self.config.gemini_api_key:
            return False, "no API key: set GEMINI_API_KEY to use Gemini (cloud)"
        return True, f"Gemini {self.config.gemini_model} (cloud; the photo is sent to Google)"

    def prepare(self) -> tuple[bool, str]:
        return self.is_available()

    def _call(self, image_bgr: np.ndarray) -> dict[str, Any]:
        image_b64, mime_type = encode_image(image_bgr, self.config.cloud_max_image_side)
        url = ENDPOINT.format(model=self.config.gemini_model)
        headers = {"x-goog-api-key": str(self.config.gemini_api_key)}
        bodies = build_request_bodies(image_b64, mime_type)
        if self._working_format:
            bodies.sort(key=lambda item: item[0] != self._working_format)
        last_error: Optional[CloudError] = None
        for format_name, body in bodies:
            try:
                response = post_json(url, body, headers, self.config.cloud_timeout_s, "Gemini")
                data = parse_json_answer(extract_text(response))
                self._working_format = format_name
                return data
            except CloudError as exc:
                last_error = exc
                # Only a 400 (request format not accepted) or an unreadable
                # answer is worth retrying with another format. Key, quota and
                # network errors would fail the same way again.
                if exc.status not in (None, 400) or "Could not reach" in str(exc):
                    raise
        assert last_error is not None
        raise last_error

    def recognize(self, image_bgr: np.ndarray, source_path: Optional[Path] = None) -> OCRResult:
        """Return Gemini's text lines (no boxes) plus its structured fields."""
        start = time.perf_counter()
        result = OCRResult(engine_name=self.name)
        available, reason = self.is_available()
        if not available:
            result.error = reason
            return result
        try:
            data = self._call(image_bgr)
            lines = [str(line).strip() for line in (data.get("lines") or []) if str(line).strip()]
            result.lines = [OCRLine(text=line, confidence=NOMINAL_CONFIDENCE) for line in lines]
            result.raw_text = "\n".join(lines)
            result.structured = data
            result.warnings.append(
                f"Gemini ({self.config.gemini_model}) was used: the photo was sent to Google. "
                "Line confidences are nominal (Gemini does not report them)."
            )
        except CloudError as exc:
            result.error = str(exc)
        except Exception as exc:
            result.error = f"Gemini failed: {type(exc).__name__}: {exc}"
        result.elapsed_ms = (time.perf_counter() - start) * 1000.0
        return result
