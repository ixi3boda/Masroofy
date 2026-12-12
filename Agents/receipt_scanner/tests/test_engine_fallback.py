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
    assert sorted(names) == sorted(["gemini", "google_vision", "tesseract", "easyocr", "paddleocr", "paddleocr_general", "sidecar"])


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


class _SlowVariantEngine(_FakeSecondEngine):
    """Tesseract-like engine (reads every variant) that takes 0.3 s per image.

    The variant it is given changes what it reads, so the test can check the
    pipeline still picks the same variant when they run at the same time.
    """

    name = "fake_slow"
    calls: list = []

    def recognize(self, image_bgr, source_path=None):
        import threading
        import time as _time

        from receipt_pipeline.ocr.base import OCRLine, OCRResult

        _time.sleep(0.3)
        _SlowVariantEngine.calls.append(threading.current_thread().name)
        good = float(image_bgr.mean()) > 120  # the variants differ in brightness
        lines = ["Al Nour Market", "Date: 14/03/2026", "Subtotal 100.00", "VAT 14% 14.00",
                 "Total 114.00" if good else "Tota1 l14.0O"]
        return OCRResult(lines=[OCRLine(text, 0.9 if good else 0.5) for text in lines], engine_name=self.name)


@pytest.mark.parametrize("parallel", [False, True])
def test_variants_in_parallel_give_the_same_result_faster(monkeypatch, parallel):
    import time as _time

    monkeypatch.setitem(registry.ENGINE_CLASSES, "fake_slow", _SlowVariantEngine)
    _SlowVariantEngine.calls = []
    config = PipelineConfig(engine="fake_slow", second_opinion_engine="", check_duplicates=False,
                            today="2026-06-30", parallel_variants=parallel, variant_early_stop_score=2.0)
    pipeline = ReceiptPipeline(config)
    image = np.full((600, 400, 3), 255, dtype=np.uint8)
    start = _time.perf_counter()
    result = pipeline.scan(image)
    elapsed = _time.perf_counter() - start
    assert result.fields.total.value == 114.00
    assert len(_SlowVariantEngine.calls) == 3  # all three variants were read
    if parallel:
        assert elapsed < 0.85, elapsed  # ~0.3 s instead of ~0.9 s
        assert all(name.startswith("ocr-fake_slow") for name in _SlowVariantEngine.calls)


def test_known_arabic_shop_with_verified_total_skips_the_second_engine(monkeypatch):
    class _ArabicVerified(_FakeSecondEngine):
        name = "fake_ar_ok"

        def recognize(self, image_bgr, source_path=None):
            from receipt_pipeline.ocr.base import OCRLine, OCRResult

            lines = ["كارفور", "التاريخ: 14/03/2026", "المجموع 100.00", "ضريبة القيمة المضافة 14% 14.00", "الإجمالي 114.00"]
            return OCRResult(lines=[OCRLine(text, 0.9) for text in lines], engine_name=self.name)

    monkeypatch.setitem(registry.ENGINE_CLASSES, "fake_ar_ok", _ArabicVerified)
    monkeypatch.setitem(registry.ENGINE_CLASSES, "fake_second", _FakeSecondEngine)
    config = PipelineConfig(engine="fake_ar_ok", second_opinion_engine="fake_second",
                            check_duplicates=False, today="2026-06-30")
    result = ReceiptPipeline(config).scan(np.full((300, 300, 3), 255, dtype=np.uint8))
    assert result.language == "ar"
    assert result.fields.merchant.value == "Carrefour"
    assert result.ocr.engine == "fake_ar_ok"  # nothing for a second engine to add


def _fake_engine(engine_name, lines):
    class _Fake(_FakeSecondEngine):
        name = engine_name
        calls = 0

        def recognize(self, image_bgr, source_path=None):
            from receipt_pipeline.ocr.base import OCRLine, OCRResult

            type(self).calls += 1
            return OCRResult(lines=[OCRLine(text, 0.9) for text in lines], engine_name=self.name)

    return _Fake


def _chain_setup(monkeypatch, primary_lines, second_lines, third_lines):
    from receipt_pipeline import pipeline as pipeline_module

    primary = _fake_engine("fake_ar", primary_lines)
    second = _fake_engine("fake_tess", second_lines)
    third = _fake_engine("fake_general", third_lines)
    for engine in (primary, second, third):
        monkeypatch.setitem(registry.ENGINE_CLASSES, engine.name, engine)
    monkeypatch.setitem(pipeline_module.SECOND_OPINION_CHOICES, "fake_ar", ["fake_tess", "fake_general"])
    monkeypatch.setitem(pipeline_module.SECOND_OPINION_PREFERENCE, "fake_general", ["en"])
    monkeypatch.setattr(pipeline_module, "LATIN_ONLY_ENGINES", {"paddleocr_general", "fake_general"})
    config = PipelineConfig(engine="fake_ar", second_opinion_engine="auto", check_duplicates=False, today="2026-06-30")
    return ReceiptPipeline(config), primary, second, third


def test_third_engine_fills_what_the_first_two_missed(monkeypatch):
    # Arabic model and Tesseract both miss the date; the general model reads it.
    shop = ["كارفور", "المجموع 100.00", "ضريبة القيمة المضافة 14% 14.00", "الإجمالي 114.00"]
    pipeline, _, second, third = _chain_setup(
        monkeypatch, shop, shop, ["Carrefour", "Date: 14/03/2026", "Total 114.00"],
    )
    pipeline._engine_cache.clear()
    result = pipeline.scan(np.full((300, 300, 3), 255, dtype=np.uint8))
    assert result.fields.date.value == "2026-03-14"
    assert result.fields.total.value == 114.00
    assert second.calls >= 1 and third.calls >= 1
    assert result.ocr.engine == "fake_ar+fake_tess+fake_general"


def test_third_engine_is_skipped_when_the_second_already_completed_everything(monkeypatch):
    shop = ["كارفور", "المجموع 100.00", "ضريبة القيمة المضافة 14% 14.00", "الإجمالي 114.00"]
    complete = shop + ["التاريخ 14/03/2026"]
    pipeline, _, second, third = _chain_setup(monkeypatch, shop, complete, ["Total 999.00"])
    result = pipeline.scan(np.full((300, 300, 3), 255, dtype=np.uint8))
    assert result.fields.date.value == "2026-03-14"
    assert third.calls == 0  # nothing left to fill: no extra time spent
    assert result.fields.total.value == 114.00


def test_general_model_goes_first_and_wins_on_english_receipts(monkeypatch):
    pipeline, _, second, third = _chain_setup(
        monkeypatch,
        ["Kazyon", "Milk 45.75", "Rice 480.84", "TOTAL 926.59"],             # Arabic model misread 5 -> 9
        ["Kazyon", "Milk 45.75", "Rice 480.84", "TOTAL 526.59"],
        ["Kazyon", "Date 21/09/2025", "Milk 45.75", "Rice 480.84", "Subtotal 526.59", "TOTAL 526.59"],
    )
    result = pipeline.scan(np.full((300, 300, 3), 255, dtype=np.uint8))
    assert result.language == "en"
    assert result.ocr.engine.startswith("fake_ar+fake_general")
    assert result.fields.total.value == 526.59
