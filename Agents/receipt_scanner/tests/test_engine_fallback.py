import numpy as np
import pytest

from receipt_pipeline.config import PipelineConfig
from receipt_pipeline.ocr import registry
from receipt_pipeline.ocr.easyocr_engine import EasyOCREngine
from receipt_pipeline.ocr.paddle_engine import PaddleOCREngine
from receipt_pipeline.ocr.tesseract_engine import TesseractEngine
from receipt_pipeline.pipeline import ReceiptPipeline


@pytest.fixture
def no_real_engines(monkeypatch):
    """Pretend no real OCR engine is installed (even if Tesseract is or API keys are set)."""
    from receipt_pipeline.ocr.gemini_engine import GeminiEngine
    from receipt_pipeline.ocr.google_vision_engine import GoogleVisionEngine

    for engine_class in (TesseractEngine, EasyOCREngine, PaddleOCREngine, GeminiEngine, GoogleVisionEngine):
        monkeypatch.setattr(engine_class, "is_available", lambda self: (False, "not installed (test)"))


def test_registry_falls_back_to_sidecar(no_real_engines, demo_receipts):
    selection = registry.get_engine(PipelineConfig(), demo_receipts[0].image_path)
    assert selection.name == "sidecar"
    tried = {attempt.name: attempt for attempt in selection.engines_tried}
    assert not tried["tesseract"].available and "not installed" in tried["tesseract"].reason
    assert tried["sidecar"].available


def test_no_engine_and_no_sidecar_gives_failed_status(no_real_engines, tmp_path):
    image = np.full((400, 300, 3), 255, dtype=np.uint8)
    config = PipelineConfig(duplicate_db_path=str(tmp_path / "h.sqlite"))
    result = ReceiptPipeline(config).scan(image)
    assert result.status == "failed"
    assert any("tesseract" in error.lower() for error in result.errors)  # install hint included
    assert result.review_required


def test_explicit_engine_never_replaced_by_sidecar(no_real_engines, demo_receipts):
    selection = registry.get_engine(PipelineConfig(engine="tesseract"), demo_receipts[0].image_path)
    assert selection.engine is None
    assert [attempt.name for attempt in selection.engines_tried] == ["tesseract"]


def test_unknown_engine_name_reported():
    selection = registry.get_engine(PipelineConfig(engine="magic"))
    assert selection.engine is None
    assert "unknown engine" in selection.engines_tried[0].reason


def test_list_engines_reports_every_engine():
    names = [status.name for status in registry.list_engines(PipelineConfig())]
    assert sorted(names) == sorted(["gemini", "google_vision", "tesseract", "easyocr", "paddleocr", "sidecar"])


@pytest.mark.requires_tesseract
def test_tesseract_reads_clean_english_receipt(tmp_path):
    from synthetic.generator import generate_receipt

    receipt = generate_receipt(tmp_path, "t", "en", "clean", seed=21)
    config = PipelineConfig(engine="tesseract", check_duplicates=False, second_opinion_engine="")
    result = ReceiptPipeline(config).scan(receipt.image_path)
    assert result.ocr.engine == "tesseract"
    assert len(result.ocr.lines) >= 8
    assert result.status in ("ok", "partial")


class _FakeSecondEngine:
    """A second-opinion engine that reads a correct total line."""

    name = "fake_second"

    def __init__(self, config=None):
        self.config = config

    def is_available(self):
        return True, "fake"

    def prepare(self):
        return True, "fake"

    def recognize(self, image_bgr, source_path=None):
        from receipt_pipeline.ocr.base import OCRLine, OCRResult

        lines = ["Subtotal 100.00", "VAT 14% 14.00", "Total 114.00"]
        return OCRResult(lines=[OCRLine(text, 0.9) for text in lines], engine_name=self.name)


def test_second_opinion_fills_a_missing_total(monkeypatch, tmp_path):
    monkeypatch.setitem(registry.ENGINE_CLASSES, "fake_first", _FakeFirstEngine)
    monkeypatch.setitem(registry.ENGINE_CLASSES, "fake_second", _FakeSecondEngine)
    config = PipelineConfig(engine="fake_first", second_opinion_engine="fake_second",
                            check_duplicates=False, today="2026-06-30")
    result = ReceiptPipeline(config).scan(np.full((300, 300, 3), 255, dtype=np.uint8))
    assert result.fields.total.value == 114.00
    assert "fake_second_agrees" in result.fields.total.source  # both readings give 114.00
    assert result.fields.total.confidence >= 0.95
    assert result.ocr.engine == "fake_first+fake_second"


def test_second_opinion_skipped_when_first_reading_is_verified(monkeypatch):
    monkeypatch.setitem(registry.ENGINE_CLASSES, "fake_second", _FakeSecondEngine)
    monkeypatch.setitem(registry.ENGINE_CLASSES, "fake_good", _FakeGoodEngine)
    config = PipelineConfig(engine="fake_good", second_opinion_engine="fake_second",
                            check_duplicates=False, today="2026-06-30")
    result = ReceiptPipeline(config).scan(np.full((300, 300, 3), 255, dtype=np.uint8))
    assert result.ocr.engine == "fake_good"  # English, verified total, merchant and date found


class _FakeFirstEngine(_FakeSecondEngine):
    """First engine that misses the total line."""

    name = "fake_first"

    def recognize(self, image_bgr, source_path=None):
        from receipt_pipeline.ocr.base import OCRLine, OCRResult

        lines = ["Al Nour Market", "Date: 14/03/2026", "Subtotal 100.00", "VAT 14% 14.00", "Tota1 l14.0O"]
        return OCRResult(lines=[OCRLine(text, 0.9) for text in lines], engine_name=self.name)


class _FakeGoodEngine(_FakeSecondEngine):
    name = "fake_good"

    def recognize(self, image_bgr, source_path=None):
        from receipt_pipeline.ocr.base import OCRLine, OCRResult

        lines = ["Al Nour Market", "Date: 14/03/2026", "Subtotal 100.00", "VAT 14% 14.00", "Total 114.00"]
        return OCRResult(lines=[OCRLine(text, 0.9) for text in lines], engine_name=self.name)


class _GarbledArabicFirst(_FakeSecondEngine):
    """First engine that garbles an Arabic receipt into mostly Latin letters."""

    name = "fake_garbled"

    def recognize(self, image_bgr, source_path=None):
        from receipt_pipeline.ocr.base import OCRLine, OCRResult

        lines = ["sac Wg LS market", "Date: 14/03/2026", "ot ley) 17.00 abil!"]
        return OCRResult(lines=[OCRLine(text, 0.6) for text in lines], engine_name=self.name)


class _ArabicSecond(_FakeSecondEngine):
    name = "fake_arabic"

    def recognize(self, image_bgr, source_path=None):
        from receipt_pipeline.ocr.base import OCRLine, OCRResult

        lines = ["سوبر ماركت النور", "التاريخ: 14/03/2026", "الإجمالي 171.00 ج.م", "نقدي 200.00", "الباقي 29.00"]
        return OCRResult(lines=[OCRLine(text, 0.8) for text in lines], engine_name=self.name)


def test_second_opinion_language_comes_from_both_readings(monkeypatch):
    monkeypatch.setitem(registry.ENGINE_CLASSES, "fake_garbled", _GarbledArabicFirst)
    monkeypatch.setitem(registry.ENGINE_CLASSES, "fake_arabic", _ArabicSecond)
    config = PipelineConfig(engine="fake_garbled", second_opinion_engine="fake_arabic",
                            second_opinion_prefer_languages=["ar"], check_duplicates=False, today="2026-06-30")
    result = ReceiptPipeline(config).scan(np.full((300, 300, 3), 255, dtype=np.uint8))
    assert result.fields.total.value == 171.00  # the Arabic reading wins (300 - 29 also confirms it)
    assert result.language == "ar"


def test_auto_second_opinion_choice(monkeypatch):
    from receipt_pipeline.ocr.paddle_engine import PaddleOCREngine
    from receipt_pipeline import pipeline as pipeline_module

    monkeypatch.setattr(PaddleOCREngine, "is_available", lambda self: (True, "fake"))
    monkeypatch.setattr(TesseractEngine, "is_available", lambda self: (True, "fake"))
    pipeline = ReceiptPipeline(PipelineConfig(check_duplicates=False))
    assert pipeline._second_engine("paddleocr").name == "tesseract"
    assert pipeline._second_engine("tesseract").name == "paddleocr"
    assert pipeline._second_engine("sidecar") is None
    assert pipeline_module.SECOND_OPINION_PREFERENCE["tesseract"] == []  # Tesseract never overrides PaddleOCR


def test_warm_up_never_raises_and_reports(no_real_engines):
    report = ReceiptPipeline(PipelineConfig(engine="tesseract", check_duplicates=False)).warm_up()
    assert "error" in report and report["engines"] == {}
    assert report["ms"] >= 0


def test_pipeline_scans_one_image_at_a_time(no_real_engines, tmp_path):
    import threading

    pipeline = ReceiptPipeline(PipelineConfig(check_duplicates=False))
    image = np.full((200, 200, 3), 255, dtype=np.uint8)
    results = []
    threads = [threading.Thread(target=lambda: results.append(pipeline.scan(image))) for _ in range(3)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    assert len(results) == 3 and all(result.status == "failed" for result in results)
