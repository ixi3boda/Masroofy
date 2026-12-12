import json

import cv2
import numpy as np
import pytest

import synthetic.fonts as fonts
import synthetic.generator as generator
from synthetic.generator import generate_dataset, generate_receipt


def test_writes_png_json_txt(tmp_path):
    receipt = generate_receipt(tmp_path, "r0", "en", "clean", seed=1)
    assert receipt.image_path.exists() and receipt.json_path.exists() and receipt.txt_path.exists()
    image = cv2.imread(str(receipt.image_path))
    assert image is not None and image.shape[0] > 200
    truth = json.loads(receipt.json_path.read_text(encoding="utf-8"))
    for key in ("merchant", "date", "total", "currency", "category", "items", "language", "noise",
                "subtotal", "tax", "service", "discount"):
        assert key in truth


@pytest.mark.parametrize("seed", [1, 2, 3, 4, 5])
def test_total_equals_items_plus_tax_service_minus_discount(tmp_path, seed):
    truth = generate_receipt(tmp_path, f"r{seed}", "en", "clean", seed=seed).truth
    items_sum = round(sum(item["line_total"] for item in truth["items"]), 2)
    assert items_sum == pytest.approx(truth["subtotal"])
    expected = truth["subtotal"] + truth["tax"] + (truth["service"] or 0) - (truth["discount"] or 0)
    assert truth["total"] == pytest.approx(expected, abs=0.011)


def test_deterministic_with_seed(tmp_path):
    a = generate_dataset(tmp_path / "a", 3, seed=11)
    b = generate_dataset(tmp_path / "b", 3, seed=11)
    for first, second in zip(a, b):
        assert first.truth["total"] == second.truth["total"]
        assert first.txt_path.read_text(encoding="utf-8") == second.txt_path.read_text(encoding="utf-8")
        assert np.array_equal(cv2.imread(str(first.image_path)), cv2.imread(str(second.image_path)))


def test_skips_arabic_gracefully_without_font(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(fonts, "find_arabic_font", lambda: None)
    monkeypatch.setattr(generator, "_warned_no_arabic", False)
    receipts = generate_dataset(tmp_path, 3, seed=1, languages=("en", "ar", "mixed"))
    assert {r.truth["language"] for r in receipts} == {"en"}
    assert "Arabic" in capsys.readouterr().out


def test_noise_levels_change_the_image(tmp_path):
    clean = cv2.imread(str(generate_receipt(tmp_path, "c", "en", "clean", seed=3).image_path))
    heavy = cv2.imread(str(generate_receipt(tmp_path, "h", "en", "heavy", seed=3).image_path))
    assert clean.shape != heavy.shape or not np.array_equal(clean, heavy)
