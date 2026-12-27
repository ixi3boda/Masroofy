"""Gemini and Google Cloud Vision adapters, tested OFFLINE with fake API responses.

These tests check that requests are built correctly and that responses and
errors are parsed correctly. They cannot prove the live API still accepts the
request; run `python benchmark.py --engines gemini google_vision` with your
keys for that.
"""

import io
import json
import urllib.error

import numpy as np
import pytest

from receipt_pipeline import PipelineConfig, ReceiptPipeline
from receipt_pipeline.ocr import http_utils
from receipt_pipeline.ocr.gemini_engine import GeminiEngine, parse_json_answer
from receipt_pipeline.ocr.google_vision_engine import GoogleVisionEngine, parse_vision_response

IMAGE = np.full((400, 300, 3), 255, dtype=np.uint8)

GEMINI_ANSWER = {
    "lines": ["KH GOMLA MARKET", "بيبسي 2.43 لتر", "70.00 35.00 2 6223001366041",
              "عدد القطع 2 الإجمالي 70.00", "Date: 19/03/2026 11:53:59"],
    "merchant": "KH GOMLA MARKET", "date": "2026-03-19", "time": "11:53", "currency": "EGP",
    "subtotal": None, "tax": None, "service": None, "discount": None, "total": 70.0,
    "items": [{"name": "بيبسي 2.43 لتر", "quantity": 2, "unit_price": 35.0, "line_total": 70.0}],
}


class FakeResponse:
    def __init__(self, payload):
        self._data = json.dumps(payload).encode("utf-8")

    def read(self):
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def gemini_payload(answer):
    return {"candidates": [{"content": {"parts": [{"text": json.dumps(answer, ensure_ascii=False)}]}, "finishReason": "STOP"}]}


def http_error(code, message):
    body = json.dumps({"error": {"code": code, "message": message}}).encode("utf-8")
    return urllib.error.HTTPError("https://example", code, message, {}, io.BytesIO(body))


@pytest.fixture
def calls(monkeypatch):
    """Record requests and answer them from a queue of responses/exceptions."""
    state = {"requests": [], "queue": []}

    def fake_urlopen(request, timeout=None):
        state["requests"].append({"url": request.full_url, "headers": dict(request.header_items()),
                                  "body": json.loads(request.data.decode("utf-8"))})
        item = state["queue"].pop(0)
        if isinstance(item, Exception):
            raise item
        return FakeResponse(item)

    monkeypatch.setattr(http_utils, "urlopen", fake_urlopen)
    return state


def test_gemini_unavailable_without_key():
    available, reason = GeminiEngine(PipelineConfig(gemini_api_key=None)).is_available()
    assert not available and "GEMINI_API_KEY" in reason


def test_gemini_request_and_parsing(calls):
    calls["queue"].append(gemini_payload(GEMINI_ANSWER))
    engine = GeminiEngine(PipelineConfig(gemini_api_key="test-key", gemini_model="gemini-test"))
    result = engine.recognize(IMAGE)
    assert result.error is None
    assert result.lines[0].text == "KH GOMLA MARKET"
    assert result.structured["total"] == 70.0
    request = calls["requests"][0]
    assert request["url"].endswith("/models/gemini-test:generateContent")
    assert request["headers"].get("X-goog-api-key") == "test-key"
    parts = request["body"]["contents"][0]["parts"]
    assert parts[0]["inlineData"]["mimeType"] == "image/jpeg"
    assert "responseFormat" in request["body"]["generationConfig"]


def test_gemini_falls_back_to_older_json_format_on_400(calls):
    calls["queue"].extend([http_error(400, "Unknown name responseFormat"), gemini_payload(GEMINI_ANSWER)])
    engine = GeminiEngine(PipelineConfig(gemini_api_key="k"))
    assert engine.recognize(IMAGE).error is None
    assert "responseMimeType" in calls["requests"][1]["body"]["generationConfig"]


def test_gemini_bad_key_is_reported_without_retry(calls):
    calls["queue"].append(http_error(403, "API key not valid"))
    result = GeminiEngine(PipelineConfig(gemini_api_key="bad")).recognize(IMAGE)
    assert "rejected the API key" in result.error
    assert len(calls["requests"]) == 1


def test_gemini_answer_with_code_fence_is_parsed():
    assert parse_json_answer('```json\n{"total": 5}\n```') == {"total": 5}


def test_vision_response_grouped_into_lines(calls):
    def word(text, x1, y1, x2, y2, conf=0.98):
        return {"boundingBox": {"vertices": [{"x": x1, "y": y1}, {"x": x2, "y": y1}, {"x": x2, "y": y2}, {"x": x1, "y": y2}]},
                "symbols": [{"text": ch} for ch in text], "confidence": conf}

    payload = {"responses": [{"fullTextAnnotation": {"pages": [{"blocks": [{"paragraphs": [{"words": [
        word("Total", 10, 100, 80, 120), word("247.00", 200, 101, 280, 121),
        word("KH", 10, 10, 40, 30), word("MARKET", 50, 10, 140, 30),
    ]}]}]}]}}]}
    calls["queue"].append(payload)
    result = GoogleVisionEngine(PipelineConfig(google_vision_api_key="k")).recognize(IMAGE)
    assert [line.text for line in result.lines] == ["KH MARKET", "Total 247.00"]
    assert calls["requests"][0]["body"]["requests"][0]["features"][0]["type"] == "DOCUMENT_TEXT_DETECTION"


def test_vision_api_error_is_reported():
    with pytest.raises(Exception, match="billing"):
        parse_vision_response({"responses": [{"error": {"message": "This API method requires billing"}}]})


def test_pipeline_merges_gemini_fields(calls, tmp_path):
    calls["queue"].append(gemini_payload(GEMINI_ANSWER))
    config = PipelineConfig(engine="gemini", gemini_api_key="k", check_duplicates=False, today="2026-06-30")
    result = ReceiptPipeline(config).scan(IMAGE)
    fields = result.fields
    assert result.ocr.engine == "gemini" and result.ocr.variant == "original"
    assert fields.merchant.value == "KH GOMLA MARKET"
    assert fields.date.value == "2026-03-19"
    assert fields.total.value == 70.0
    assert "gemini_agrees" in fields.total.source  # rules and Gemini read the same total
    assert result.items[0].name == "بيبسي 2.43 لتر"
    assert result.consistency.status == "match"


def test_auto_mode_falls_back_when_gemini_is_offline(calls, demo_receipts):
    calls["queue"].append(urllib.error.URLError("no internet"))
    config = PipelineConfig(gemini_api_key="k", engine_preference=["gemini", "sidecar"],
                            check_duplicates=False, today="2026-06-30")
    result = ReceiptPipeline(config).scan(demo_receipts[0].image_path)
    assert result.ocr.engine == "sidecar"
    assert result.status in ("ok", "partial")
    assert any("Could not reach Gemini" in warning for warning in result.warnings)


def test_verified_rule_total_beats_disagreeing_model():
    import datetime as dt

    from receipt_pipeline.llm_fields import apply_structured_fields
    from receipt_pipeline.schemas import ScanResult, TotalField

    result = ScanResult(receipt_id="r")
    result.fields.total = TotalField(value=285.0, confidence=0.95, source="keyword:total+crosscheck")
    apply_structured_fields(result, {"total": 258.0, "items": []}, dt.date(2026, 6, 30))
    assert result.fields.total.value == 285.0  # the arithmetic-verified value wins

    unverified = ScanResult(receipt_id="u")
    unverified.fields.total = TotalField(value=6.0, confidence=0.6, source="keyword:total")
    apply_structured_fields(unverified, {"total": 848.16, "items": []}, dt.date(2026, 6, 30))
    assert unverified.fields.total.value == 848.16
    assert unverified.fields.total.confidence < 0.75  # disagreement goes to review


def test_model_values_are_validated():
    import datetime as dt

    from receipt_pipeline.llm_fields import apply_structured_fields
    from receipt_pipeline.schemas import ScanResult

    result = ScanResult(receipt_id="v")
    apply_structured_fields(result, {"date": "2031-01-01", "total": "-5", "currency": "XYZ", "items": "oops"}, dt.date(2026, 6, 30))
    assert result.fields.date.value is None  # future date rejected
    assert result.fields.total.value is None  # negative rejected
    assert result.fields.currency.source == "default"
