import numpy as np

from receipt_pipeline.config import PipelineConfig
from receipt_pipeline.duplicates import DuplicateStore, dhash, hamming_distance
from receipt_pipeline.schemas import ScanResult


def _result(merchant, date, total, image_hash=None, receipt_id="r1"):
    result = ScanResult(receipt_id=receipt_id)
    result.fields.merchant.value = merchant
    result.fields.date.value = date
    result.fields.total.value = total
    result.image_hash = image_hash
    return result


def _store(tmp_path):
    return DuplicateStore(tmp_path / "history.sqlite", PipelineConfig())


def test_dhash_identical_and_different_images():
    rng = np.random.default_rng(0)
    image = (rng.random((200, 120, 3)) * 255).astype(np.uint8)
    other = (rng.random((200, 120, 3)) * 255).astype(np.uint8)
    assert hamming_distance(dhash(image), dhash(image.copy())) == 0
    assert hamming_distance(dhash(image), dhash(other)) > 6


def test_same_image_hash_is_strong_duplicate(tmp_path):
    store = _store(tmp_path)
    store.confirm_transaction(_result("Carrefour", "2026-03-14", 250.0, image_hash="ff00ff00ff00ff00"))
    check = store.check_duplicate(_result(None, None, None, image_hash="ff00ff00ff00ff01", receipt_id="r2"))
    assert check.is_possible_duplicate
    assert check.matches[0].strength == "strong"
    assert any(reason.startswith("same_image") for reason in check.matches[0].reasons)


def test_same_total_near_date_similar_merchant(tmp_path):
    store = _store(tmp_path)
    store.confirm_transaction(_result("Carrefour", "2026-03-14", 250.0))
    check = store.check_duplicate(_result("CARREFOUR", "2026-03-15", 250.0, receipt_id="r2"))
    assert check.is_possible_duplicate
    assert check.matches[0].strength == "strong"


def test_same_total_same_date_unknown_merchant_is_weak(tmp_path):
    store = _store(tmp_path)
    store.confirm_transaction(_result("Carrefour", "2026-03-14", 250.0))
    check = store.check_duplicate(_result(None, "2026-03-14", 250.0, receipt_id="r2"))
    assert check.is_possible_duplicate
    assert check.matches[0].strength == "weak"


def test_different_total_is_not_duplicate(tmp_path):
    store = _store(tmp_path)
    store.confirm_transaction(_result("Carrefour", "2026-03-14", 250.0))
    assert not store.check_duplicate(_result("Carrefour", "2026-03-14", 99.0, receipt_id="r2")).is_possible_duplicate


def test_scan_never_saves_and_confirm_uses_corrections(tmp_path):
    store = _store(tmp_path)
    scanned = _result("Carefour", "2026-03-14", 250.0)
    store.remember_scan(scanned)
    assert store.list_transactions() == []  # remembering a scan is not saving a transaction
    transaction_id = store.confirm_transaction("r1", {"merchant": "Carrefour"})
    saved = store.list_transactions()
    assert saved[0]["id"] == transaction_id
    assert saved[0]["merchant"] == "Carrefour"
    assert saved[0]["total"] == 250.0
