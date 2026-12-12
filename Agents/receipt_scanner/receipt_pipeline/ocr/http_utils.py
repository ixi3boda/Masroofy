"""Tiny HTTP helper for the cloud engines (standard library only).

Using ``urllib`` instead of Google's SDKs keeps the project free of extra
dependencies. Every problem (no internet, bad key, quota, server error) is
turned into a ``CloudError`` with a sentence a beginner can act on.
"""

from __future__ import annotations

import base64
import json
import socket
import urllib.error
import urllib.request
from typing import Any, Optional

import cv2
import numpy as np

# Tests replace this with a fake to simulate the API without internet.
urlopen = urllib.request.urlopen


class CloudError(Exception):
    """A cloud API call failed; ``str(error)`` is a readable explanation."""

    def __init__(self, message: str, status: Optional[int] = None) -> None:
        super().__init__(message)
        self.status = status


def _explain_http_error(status: int, body: str, service: str) -> str:
    """Turn an HTTP error into advice."""
    detail = body.strip()
    try:
        parsed = json.loads(body)
        detail = parsed.get("error", {}).get("message", detail) if isinstance(parsed, dict) else detail
    except (ValueError, AttributeError):
        pass
    detail = detail[:300]
    if status in (401, 403):
        return f"{service} rejected the API key (HTTP {status}): {detail}. Check the key and that the API is enabled for your project."
    if status == 429:
        return f"{service} quota or rate limit reached (HTTP 429): {detail}. Wait a minute or check your plan."
    if status == 404:
        return f"{service} endpoint or model not found (HTTP 404): {detail}. Check the model name in config.py."
    if status >= 500:
        return f"{service} server error (HTTP {status}): {detail}. Try again later."
    return f"{service} request failed (HTTP {status}): {detail}"


def post_json(url: str, body: dict[str, Any], headers: dict[str, str], timeout: float, service: str) -> dict[str, Any]:
    """POST a JSON body and return the parsed JSON response.

    Raises:
        CloudError: on any network, HTTP or decoding problem.
    """
    data = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(url, data=data, method="POST")
    request.add_header("Content-Type", "application/json; charset=utf-8")
    for name, value in headers.items():
        request.add_header(name, value)
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        try:
            error_body = exc.read().decode("utf-8", errors="replace")
        except Exception:
            error_body = ""
        raise CloudError(_explain_http_error(exc.code, error_body, service), status=exc.code) from None
    except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError) as exc:
        reason = getattr(exc, "reason", exc)
        raise CloudError(f"Could not reach {service} ({reason}). Check your internet connection.") from None
    try:
        return json.loads(raw)
    except ValueError:
        raise CloudError(f"{service} returned a response that is not JSON: {raw[:200]}") from None


def encode_image(image: np.ndarray, max_side: int, quality: int = 90) -> tuple[str, str]:
    """JPEG-encode an image (downscaled to ``max_side``) and return ``(base64_text, mime_type)``.

    JPEG at quality 90 keeps receipt text sharp while making uploads ~5-10x
    smaller than PNG.
    """
    height, width = image.shape[:2]
    scale = min(1.0, float(max_side) / max(height, width))
    if scale < 1.0:
        image = cv2.resize(image, (int(width * scale), int(height * scale)), interpolation=cv2.INTER_AREA)
    ok, encoded = cv2.imencode(".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    if not ok:
        raise CloudError("Could not encode the image as JPEG.")
    return base64.b64encode(encoded.tobytes()).decode("ascii"), "image/jpeg"
