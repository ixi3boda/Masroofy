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
    """Pretend no real OCR engine is installed (even if Tesseract is)."""
    for engine_class in (TesseractEngine, EasyOCREngine, PaddleOCREngine):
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
    assert names == ["tesseract", "easyocr", "paddleocr", "sidecar"]


@pytest.mark.requires_tesseract
def test_tesseract_reads_clean_english_receipt(tmp_path):
    from synthetic.generator import generate_receipt

    receipt = generate_receipt(tmp_path, "t", "en", "clean", seed=21)
    config = PipelineConfig(engine="tesseract", check_duplicates=False)
    result = ReceiptPipeline(config).scan(receipt.image_path)
    assert result.ocr.engine == "tesseract"
    assert len(result.ocr.lines) >= 8
    assert result.status in ("ok", "partial")
