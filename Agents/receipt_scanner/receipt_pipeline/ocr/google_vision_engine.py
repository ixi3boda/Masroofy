"""Google Cloud Vision OCR engine (``DOCUMENT_TEXT_DETECTION``).

This is Google's general OCR service, the same family of technology behind
the text recognition in Google Lens and the camera mode of Google Translate
(those apps have no public API themselves). It reads Arabic and English in
the same image and returns words with boxes and confidences, which we group
into lines and give to the normal rule-based parsers.

Setup:
    1. Create a Google Cloud project, enable billing and the "Cloud Vision API".
    2. Create an API key (APIs & Services > Credentials).
    3. Set it:  Windows PowerShell  $env:GOOGLE_VISION_API_KEY="..."
                Linux/macOS/Colab    export GOOGLE_VISION_API_KEY=...

Privacy: the receipt photo is sent to Google's servers.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Optional

import numpy as np

from ..config import PipelineConfig
from .base import OCRResult, merge_boxes_into_lines
from .http_utils import CloudError, encode_image, post_json

ENDPOINT = "https://vision.googleapis.com/v1/images:annotate"


def _box(bounding: dict[str, Any]) -> tuple[int, int, int, int]:
    """Vision returns 4 vertices; missing x/y mean 0."""
    vertices = bounding.get("vertices") or [{}]
    xs = [int(v.get("x", 0)) for v in vertices]
    ys = [int(v.get("y", 0)) for v in vertices]
    return min(xs), min(ys), max(xs), max(ys)


def parse_vision_response(response: dict[str, Any]) -> list[tuple[tuple[int, int, int, int], str, float]]:
    """Extract ``(box, word, confidence)`` tuples from an ``images:annotate`` response.

    Raises:
        CloudError: if the response contains an API error.
    """
    responses = response.get("responses") or [{}]
    first = responses[0] or {}
    if "error" in first:
        message = first["error"].get("message", "unknown error")
        raise CloudError(f"Google Vision error: {message}")
    words: list[tuple[tuple[int, int, int, int], str, float]] = []
    annotation = first.get("fullTextAnnotation") or {}
    for page in annotation.get("pages", []):
        for block in page.get("blocks", []):
            for paragraph in block.get("paragraphs", []):
                for word in paragraph.get("words", []):
                    text = "".join(symbol.get("text", "") for symbol in word.get("symbols", []))
                    if not text.strip():
                        continue
                    confidence = float(word.get("confidence", 0.9))
                    words.append((_box(word.get("boundingBox", {})), text, confidence))
    if not words:
        # Older or simpler responses: textAnnotations[0] is the full text,
        # the rest are single words without confidence.
        for annotation_item in (first.get("textAnnotations") or [])[1:]:
            words.append((_box(annotation_item.get("boundingPoly", {})), annotation_item.get("description", ""), 0.9))
    return words


class GoogleVisionEngine:
    """OCR with Google Cloud Vision (needs an API key and internet)."""

    name = "google_vision"
    uses_original_image = True

    def __init__(self, config: Optional[PipelineConfig] = None) -> None:
        self.config = config or PipelineConfig()

    def is_available(self) -> tuple[bool, str]:
        if self.name in self.config.disabled_engines:
            return False, "disabled by configuration (RECEIPT_DISABLED_ENGINES)"
        if not self.config.google_vision_api_key:
            return False, "no API key: set GOOGLE_VISION_API_KEY to use Google Cloud Vision (cloud, paid after free tier)"
        return True, "Google Cloud Vision (cloud; the photo is sent to Google)"

    def prepare(self) -> tuple[bool, str]:
        return self.is_available()

    def recognize(self, image_bgr: np.ndarray, source_path: Optional[Path] = None) -> OCRResult:
        """Send the image to Vision and group the returned words into lines."""
        start = time.perf_counter()
        result = OCRResult(engine_name=self.name)
        available, reason = self.is_available()
        if not available:
            result.error = reason
            return result
        try:
            content, _ = encode_image(image_bgr, self.config.cloud_max_image_side)
            body = {
                "requests": [{
                    "image": {"content": content},
                    "features": [{"type": "DOCUMENT_TEXT_DETECTION"}],
                    # Hints help with mixed receipts; Vision still auto-detects.
                    "imageContext": {"languageHints": ["ar", "en"]},
                }]
            }
            response = post_json(
                ENDPOINT, body, {"x-goog-api-key": str(self.config.google_vision_api_key)},
                self.config.cloud_timeout_s, "Google Cloud Vision",
            )
            result.lines = merge_boxes_into_lines(parse_vision_response(response))
            result.raw_text = "\n".join(line.text for line in result.lines)
            result.warnings.append("Google Cloud Vision was used: the photo was sent to Google.")
        except CloudError as exc:
            result.error = str(exc)
        except Exception as exc:
            result.error = f"Google Cloud Vision failed: {type(exc).__name__}: {exc}"
        result.elapsed_ms = (time.perf_counter() - start) * 1000.0
        return result
