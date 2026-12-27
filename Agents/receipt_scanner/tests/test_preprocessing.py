import cv2
import numpy as np
import pytest

from receipt_pipeline.config import PipelineConfig
from receipt_pipeline.preprocessing import VARIANT_NAMES, estimate_skew_angle, preprocess, resize_for_ocr, rotate_image


def _text_image() -> np.ndarray:
    """White page with several lines of black text."""
    image = np.full((700, 600), 255, dtype=np.uint8)
    for row in range(12):
        cv2.putText(image, f"Item {row} 2 x 15.00 30.00", (30, 50 + row * 52),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.9, 0, 2, cv2.LINE_AA)
    return image


def test_every_variant_is_valid_uint8_image():
    bgr = cv2.cvtColor(_text_image(), cv2.COLOR_GRAY2BGR)
    result = preprocess(bgr, PipelineConfig())
    assert set(VARIANT_NAMES) <= set(result.variants)
    for name in VARIANT_NAMES:
        variant = result.variants[name]
        assert variant.dtype == np.uint8
        assert variant.ndim == 2
        assert variant.shape[1] >= 1000  # upscaled for OCR


def test_binary_variants_are_black_and_white():
    result = preprocess(cv2.cvtColor(_text_image(), cv2.COLOR_GRAY2BGR), PipelineConfig())
    for name in ("adaptive_binary", "otsu_binary"):
        assert set(np.unique(result.variants[name])) <= {0, 255}


def test_resize_limits():
    small = np.zeros((100, 300, 3), dtype=np.uint8)
    resized, scale = resize_for_ocr(small, min_width=1000, max_side=2000)
    assert resized.shape[1] == 1000 and scale > 1
    big = np.zeros((5000, 3000, 3), dtype=np.uint8)
    resized, _ = resize_for_ocr(big, min_width=1000, max_side=2000)
    assert max(resized.shape[:2]) == 2000


@pytest.mark.parametrize("tilt", [7.0, -5.0])
def test_deskew_corrects_rotation_within_two_degrees(tilt):
    rotated = rotate_image(_text_image(), tilt)
    estimated = estimate_skew_angle(rotated, max_angle=15)
    # Rotating back by the estimate should leave less than 2 degrees of tilt.
    assert abs(tilt + estimated) <= 2.0
    straightened = rotate_image(rotated, estimated)
    assert abs(estimate_skew_angle(straightened)) <= 2.0


def test_preprocess_never_fails_on_blank_image():
    result = preprocess(np.full((300, 300, 3), 255, dtype=np.uint8), PipelineConfig())
    assert "gray_clahe" in result.variants
