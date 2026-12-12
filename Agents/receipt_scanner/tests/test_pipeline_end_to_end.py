import json

from receipt_pipeline import PipelineConfig, ReceiptPipeline, scan_receipt
from receipt_pipeline.schemas import (
    CONTRACT_CONSISTENCY_KEYS,
    CONTRACT_FIELD_KEYS,
    CONTRACT_ITEM_KEYS,
    CONTRACT_OCR_KEYS,
    CONTRACT_TOP_KEYS,
    TIMING_STAGES,
)


def _scan_all(receipts, config):
    pipeline = ReceiptPipeline(config)
    return [(receipt, pipeline.scan(receipt.image_path, image_id=receipt.receipt_id)) for receipt in receipts]


def test_clean_receipts_are_parsed_perfectly_with_sidecar(demo_receipts, sidecar_config):
    clean = [r for r in demo_receipts if r.truth["noise"] == "clean"]
    assert clean
    for receipt, result in _scan_all(clean, sidecar_config):
        assert result.ocr.engine == "sidecar"
        assert result.fields.merchant.value in receipt.truth["merchant_aliases"] + [receipt.truth["merchant"]]
        assert result.fields.date.value == receipt.truth["date"]
        assert abs(result.fields.total.value - receipt.truth["total"]) <= 0.01
        assert any("not OCR accuracy" in warning for warning in result.warnings)


def test_json_matches_contract_exactly(demo_receipts, sidecar_config):
    result = ReceiptPipeline(sidecar_config).scan(demo_receipts[0].image_path)
    data = json.loads(result.to_json())
    assert list(data.keys()) == CONTRACT_TOP_KEYS
    for name, keys in CONTRACT_FIELD_KEYS.items():
        assert list(data["fields"][name].keys()) == keys
    assert list(data["fields"].keys()) == list(CONTRACT_FIELD_KEYS.keys())
    assert all(list(item.keys()) == CONTRACT_ITEM_KEYS for item in data["items"])
    assert list(data["consistency"].keys()) == CONTRACT_CONSISTENCY_KEYS
    assert list(data["ocr"].keys()) == CONTRACT_OCR_KEYS
    assert list(data["duplicate_check"].keys()) == ["is_possible_duplicate", "matches"]
    assert data["status"] in ("ok", "partial", "failed")


def test_arabic_stays_readable_in_json(demo_receipts, sidecar_config):
    result = ReceiptPipeline(sidecar_config).scan(demo_receipts[0].image_path)
    assert "\\u06" not in result.to_json()  # ensure_ascii=False


def test_timings_exist(demo_receipts, sidecar_config):
    result = ReceiptPipeline(sidecar_config).scan(demo_receipts[0].image_path)
    assert list(result.timings_ms.keys()) == TIMING_STAGES
    assert result.timings_ms["total"] > 0


def test_corrupted_image_returns_failed_with_readable_error(tmp_path, sidecar_config):
    broken = tmp_path / "broken.jpg"
    broken.write_bytes(b"this is not an image at all")
    result = ReceiptPipeline(sidecar_config).scan(broken)
    assert result.status == "failed"
    assert result.errors and "not a readable image" in result.errors[0]


def test_missing_file_and_empty_bytes(tmp_path, sidecar_config):
    pipeline = ReceiptPipeline(sidecar_config)
    assert pipeline.scan(tmp_path / "nope.png").status == "failed"
    assert pipeline.scan(b"").status == "failed"


def test_rescanning_same_receipt_flags_duplicate(demo_receipts, sidecar_config):
    pipeline = ReceiptPipeline(sidecar_config)
    first = pipeline.scan(demo_receipts[0].image_path, image_id="first")
    assert not first.duplicate_check.is_possible_duplicate
    pipeline.store.confirm_transaction(first, {})
    again = pipeline.scan(demo_receipts[0].image_path, image_id="again")
    assert again.duplicate_check.is_possible_duplicate
    assert any(reason.field == "duplicate" for reason in again.review_reasons)
    assert len(pipeline.store.list_transactions()) == 1  # nothing auto-saved


def test_progress_callback_and_convenience_function(demo_receipts, tmp_path):
    stages = []
    pipeline = ReceiptPipeline(PipelineConfig(engine="sidecar", check_duplicates=False, today="2026-06-30"))
    pipeline.scan(demo_receipts[1].image_path, progress_callback=lambda stage, pct: stages.append((stage, pct)))
    assert stages[0][0] == "load" and stages[-1] == ("done", 100)
    result = scan_receipt(demo_receipts[1].image_path, engine="sidecar", check_duplicates=False)
    assert result.status in ("ok", "partial")


def test_item_failure_does_not_lose_other_fields(demo_receipts, sidecar_config, monkeypatch):
    import receipt_pipeline.pipeline as pipeline_module

    def broken(*args, **kwargs):
        raise RuntimeError("simulated items bug")

    monkeypatch.setattr(pipeline_module, "extract_items", broken)
    result = ReceiptPipeline(sidecar_config).scan(demo_receipts[0].image_path)
    assert result.fields.total.value is not None
    assert any("items step failed" in error for error in result.errors)
