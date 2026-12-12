"""EasyOCR and PaddleOCR adapters, tested with fake libraries (works without installing them)."""

import sys
import types

import numpy as np

from receipt_pipeline import PipelineConfig, ReceiptPipeline
from receipt_pipeline.ocr import easyocr_engine, paddle_engine
from receipt_pipeline.ocr.easyocr_engine import repair_decimal

IMAGE = np.full((400, 300, 3), 255, dtype=np.uint8)


def test_repair_decimal_only_fixes_prices():
    assert repair_decimal("70 00") == "70.00"
    assert repair_decimal("14:32") == "14:32"  # a time stays a time
    assert repair_decimal("Total") == "Total"


def test_paddle_3x_uses_ar_or_model_name(monkeypatch):
    created = []

    class FakePaddleOCR:
        def __init__(self, **kwargs):
            created.append(kwargs)
            if kwargs.get("lang") in ("ar", "arabic"):
                raise ValueError(f"No models are available for lang='{kwargs['lang']}' and ocr_version=None.")

        def predict(self, image):
            return [{
                "rec_texts": ["Total 25.00", "KH MARKET"],
                "rec_scores": [0.91, 0.95],
                "rec_polys": [[[10, 100], [200, 100], [200, 120], [10, 120]], [[10, 10], [200, 10], [200, 30], [10, 30]]],
            }]

    monkeypatch.setitem(sys.modules, "paddleocr", types.SimpleNamespace(PaddleOCR=FakePaddleOCR, __version__="3.x-test"))
    monkeypatch.setitem(sys.modules, "paddle", types.SimpleNamespace())
    monkeypatch.setattr(paddle_engine, "_MODEL_CACHE", {})
    engine = paddle_engine.PaddleOCREngine(PipelineConfig(use_gpu="false"))
    ready, reason = engine.prepare()
    assert ready, reason
    assert "arabic_PP-OCRv5_mobile_rec" in reason  # fell back to the model name
    assert created[-1]["enable_mkldnn"] is False  # avoids the PaddlePaddle 3.3 oneDNN crash on CPU
    result = engine.recognize(IMAGE)
    assert [line.text for line in result.lines] == ["KH MARKET", "Total 25.00"]


def test_easyocr_reads_one_gray_image_and_repairs_decimals(monkeypatch):
    calls = []

    class FakeReader:
        def __init__(self, langs, gpu=False, verbose=False):
            self.langs = langs

        def readtext(self, image, detail=1, paragraph=False):
            calls.append(image.shape)
            return [
                ([[10, 10], [150, 10], [150, 30], [10, 30]], "Al Nour Market", 0.95),
                ([[10, 100], [80, 100], [80, 120], [10, 120]], "Total", 0.9),
                ([[150, 100], [230, 100], [230, 120], [150, 120]], "114 00", 0.9),
            ]

    monkeypatch.setitem(sys.modules, "easyocr", types.SimpleNamespace(Reader=FakeReader))
    monkeypatch.setattr(easyocr_engine, "_READER_CACHE", {})
    config = PipelineConfig(engine="easyocr", use_gpu="false", check_duplicates=False, today="2026-06-30")
    result = ReceiptPipeline(config).scan(IMAGE)
    assert len(calls) == 1  # one gray image, not three variants
    assert result.ocr.variant == "gray_clahe"
    assert result.fields.total.value == 114.00


def test_mkldnn_auto_depends_on_paddle_version():
    assert paddle_engine.resolve_mkldnn("auto", (3, 2)) is True
    assert paddle_engine.resolve_mkldnn("auto", (3, 3)) is False  # the crashing release
    assert paddle_engine.resolve_mkldnn("auto", None) is False
    assert paddle_engine.resolve_mkldnn("true", (3, 3)) is True
    assert paddle_engine.resolve_mkldnn("false", (3, 0)) is False


def test_unknown_paddle_option_is_dropped_alone():
    seen = []

    def factory(**kwargs):
        seen.append(dict(kwargs))
        if "cpu_threads" in kwargs:
            raise TypeError("__init__() got an unexpected keyword argument 'cpu_threads'")
        return kwargs

    built = paddle_engine.construct_with_fallback(factory, {"lang": "ar"}, {"cpu_threads": 4, "enable_mkldnn": True})
    assert built == {"lang": "ar", "enable_mkldnn": True}  # the other speed option is kept
    assert len(seen) == 2


def test_paddle_rebuilds_without_onednn_after_crash(monkeypatch):
    created = []

    class FakePaddleOCR:
        def __init__(self, **kwargs):
            created.append(kwargs)
            self.mkldnn = kwargs.get("enable_mkldnn")

        def predict(self, image):
            if self.mkldnn:
                raise NotImplementedError("(Unimplemented) ConvertPirAttribute2RuntimeAttribute not support [pir::ArrayAttribute]")
            return [{"rec_texts": ["Total 25.00"], "rec_scores": [0.9], "rec_polys": [[[10, 10], [200, 10], [200, 30], [10, 30]]]}]

    monkeypatch.setitem(sys.modules, "paddleocr", types.SimpleNamespace(PaddleOCR=FakePaddleOCR, __version__="3.x-test"))
    monkeypatch.setitem(sys.modules, "paddle", types.SimpleNamespace(__version__="3.2.0"))
    monkeypatch.setattr(paddle_engine, "_MODEL_CACHE", {})
    engine = paddle_engine.PaddleOCREngine(PipelineConfig(use_gpu="false"))
    ready, reason = engine.prepare()
    assert ready and "oneDNN=on" in reason  # 3.2 -> fast path
    result = engine.recognize(IMAGE)
    assert result.error is None
    assert [line.text for line in result.lines] == ["Total 25.00"]
    assert created[-1]["enable_mkldnn"] is False and engine.mkldnn_enabled is False


def test_paddle_gpu_is_decided_by_paddle_not_torch(monkeypatch):
    cuda = types.SimpleNamespace(device_count=lambda: 1)
    gpu_build = types.SimpleNamespace(device=types.SimpleNamespace(is_compiled_with_cuda=lambda: True, cuda=cuda))
    cpu_build = types.SimpleNamespace(device=types.SimpleNamespace(is_compiled_with_cuda=lambda: False, cuda=cuda))
    monkeypatch.setitem(sys.modules, "paddle", cpu_build)
    assert paddle_engine.resolve_paddle_gpu("auto") is False
    assert paddle_engine.resolve_paddle_gpu("true") is False  # CPU build: never ask for device="gpu"
    monkeypatch.setitem(sys.modules, "paddle", gpu_build)
    assert paddle_engine.resolve_paddle_gpu("auto") is True
    assert paddle_engine.resolve_paddle_gpu("false") is False


def test_arabic_recognition_model_is_named_explicitly(monkeypatch):
    """With a named detection model, PaddleOCR 3.x ignores lang="ar"; the Arabic model must be named."""
    created = []

    class FakePaddleOCR:
        def __init__(self, **kwargs):
            created.append(kwargs)

        def predict(self, image):
            return []

    monkeypatch.setitem(sys.modules, "paddleocr", types.SimpleNamespace(PaddleOCR=FakePaddleOCR, __version__="3.x-test"))
    monkeypatch.setitem(sys.modules, "paddle", types.SimpleNamespace(__version__="3.2.0"))
    monkeypatch.setattr(paddle_engine, "_MODEL_CACHE", {})
    engine = paddle_engine.PaddleOCREngine(PipelineConfig(use_gpu="false"))
    ready, reason = engine.prepare()
    assert ready and "arabic_PP-OCRv5_mobile_rec" in reason
    first = created[0]
    assert first["text_recognition_model_name"] == "arabic_PP-OCRv5_mobile_rec"
    assert first["text_detection_model_name"] == "PP-OCRv5_mobile_det"
    assert "lang" not in first  # it would be ignored anyway; never rely on it with model names

    created.clear()
    monkeypatch.setattr(paddle_engine, "_MODEL_CACHE", {})
    general = paddle_engine.PaddleOCREngine(PipelineConfig(use_gpu="false", paddle_rec_model="general"))
    assert general.prepare()[0]
    assert "text_recognition_model_name" not in created[0]
