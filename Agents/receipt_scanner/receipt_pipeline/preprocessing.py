"""Image preprocessing with OpenCV.

OCR engines read clean, dark-on-white, horizontal text best. Phone photos of
thermal receipts are rarely like that: they are small or huge, tilted, shot on
a table, shadowed and faded. Each function below fixes one of those problems
and explains *why* it helps.

``preprocess()`` runs the steps in order and returns several named variants
(``gray_clahe``, ``adaptive_binary``, ``otsu_binary``). The pipeline OCRs one
or more of them and keeps whichever gives the most useful text.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import cv2
import numpy as np

from .config import PipelineConfig
from .logging_utils import get_logger

logger = get_logger(__name__)

VARIANT_NAMES = ("gray_clahe", "adaptive_binary", "otsu_binary")


@dataclass
class PreprocessResult:
    """All variants produced from one photo, plus notes about what was done."""

    variants: dict[str, np.ndarray] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    skew_angle: float = 0.0
    document_cropped: bool = False
    scale: float = 1.0
    steps: list[str] = field(default_factory=list)


# --------------------------------------------------------------------------
# 1. Resize
# --------------------------------------------------------------------------
def resize_for_ocr(image: np.ndarray, min_width: int = 1000, max_side: int = 2000) -> tuple[np.ndarray, float]:
    """Scale the image so text is big enough to read but not wastefully huge.

    Why: OCR models are trained on text roughly 20-40 px tall. A small photo
    has tiny letters that blur into each other, so we upscale it. A 4000 px
    photo makes OCR slow without adding accuracy, so we downscale it.

    Returns:
        The resized image and the scale factor that was applied.
    """
    height, width = image.shape[:2]
    scale = 1.0
    if width < min_width:
        scale = min_width / float(width)
    # Never let the longest side exceed max_side, even after upscaling.
    if max(height, width) * scale > max_side:
        scale = max_side / float(max(height, width))
    if abs(scale - 1.0) < 0.02:
        return image, 1.0
    # INTER_CUBIC keeps letter edges sharp when enlarging; INTER_AREA avoids
    # moire patterns when shrinking.
    interpolation = cv2.INTER_CUBIC if scale > 1.0 else cv2.INTER_AREA
    resized = cv2.resize(image, (max(1, int(round(width * scale))), max(1, int(round(height * scale)))), interpolation=interpolation)
    return resized, scale


# --------------------------------------------------------------------------
# 2. Document (receipt edge) detection and perspective correction
# --------------------------------------------------------------------------
def _order_corners(points: np.ndarray) -> np.ndarray:
    """Return 4 corners ordered top-left, top-right, bottom-right, bottom-left."""
    points = points.reshape(4, 2).astype(np.float32)
    sums = points.sum(axis=1)
    diffs = np.diff(points, axis=1).ravel()
    ordered = np.zeros((4, 2), dtype=np.float32)
    ordered[0] = points[np.argmin(sums)]   # top-left has the smallest x + y
    ordered[2] = points[np.argmax(sums)]   # bottom-right has the largest x + y
    ordered[1] = points[np.argmin(diffs)]  # top-right has the smallest y - x
    ordered[3] = points[np.argmax(diffs)]  # bottom-left has the largest y - x
    return ordered


def _four_point_contour(contour: np.ndarray) -> Optional[np.ndarray]:
    """Simplify a contour to 4 corners if possible (paper may be slightly bent)."""
    hull = cv2.convexHull(contour)
    perimeter = cv2.arcLength(hull, True)
    # Try increasingly coarse simplification until we get exactly 4 corners.
    for epsilon_ratio in (0.02, 0.03, 0.04, 0.05, 0.06):
        approx = cv2.approxPolyDP(hull, epsilon_ratio * perimeter, True)
        if len(approx) == 4:
            return approx
    return None


def detect_document(image: np.ndarray, min_area_ratio: float = 0.40) -> tuple[Optional[np.ndarray], str]:
    """Find the receipt paper in the photo and flatten it with a perspective warp.

    Why: when a receipt is photographed on a table at an angle, text lines are
    slanted and shrink towards the far edge. Warping the paper to a rectangle
    makes lines straight and evenly sized again.

    The warp is applied only when the detected 4-corner shape is convex and
    covers at least ``min_area_ratio`` of the photo. Otherwise we would risk
    "flattening" a random rectangle (a logo box, a table edge).

    Returns:
        ``(warped_image, note)``; ``warped_image`` is None when skipped.
    """
    height, width = image.shape[:2]
    # Work on a small copy: edge detection is faster and less noisy there.
    small_scale = 600.0 / max(height, width)
    small_scale = min(1.0, small_scale)
    small = cv2.resize(image, (int(width * small_scale), int(height * small_scale)), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY) if small.ndim == 3 else small
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    image_area = float(small.shape[0] * small.shape[1])

    candidate_masks = []
    # (a) Paper is usually brighter than the table: Otsu separates the two.
    _, bright = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    bright = cv2.morphologyEx(bright, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    candidate_masks.append(bright)
    # (b) Edges, for cases where paper and table have similar brightness.
    edges = cv2.Canny(blurred, 50, 150)
    edges = cv2.dilate(edges, np.ones((5, 5), np.uint8), iterations=2)
    candidate_masks.append(edges)

    for mask in candidate_masks:
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for contour in sorted(contours, key=cv2.contourArea, reverse=True)[:3]:
            area_ratio = cv2.contourArea(contour) / image_area
            if area_ratio < min_area_ratio:
                break  # Sorted by area, so the rest are smaller still.
            if area_ratio > 0.97:
                continue  # The "contour" is just the photo border: nothing to crop.
            corners = _four_point_contour(contour)
            if corners is None or not cv2.isContourConvex(corners):
                continue
            ordered = _order_corners(corners) / small_scale
            top_left, top_right, bottom_right, bottom_left = ordered
            out_width = int(max(np.linalg.norm(top_right - top_left), np.linalg.norm(bottom_right - bottom_left)))
            out_height = int(max(np.linalg.norm(bottom_left - top_left), np.linalg.norm(bottom_right - top_right)))
            if out_width < 100 or out_height < 100:
                continue
            target = np.array([[0, 0], [out_width - 1, 0], [out_width - 1, out_height - 1], [0, out_height - 1]], dtype=np.float32)
            matrix = cv2.getPerspectiveTransform(ordered.astype(np.float32), target)
            warped = cv2.warpPerspective(image, matrix, (out_width, out_height), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
            return warped, f"Receipt edges detected (covers {area_ratio:.0%} of photo); perspective corrected."
    return None, "Receipt edges not detected clearly; using the whole photo."


# --------------------------------------------------------------------------
# 3. Grayscale and denoise
# --------------------------------------------------------------------------
def to_gray(image: np.ndarray) -> np.ndarray:
    """Convert to a single channel.

    Why: receipt text carries no colour information, and every later step
    (thresholds, deskew) works on one brightness channel.
    """
    if image.ndim == 2:
        return image
    return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)


def denoise(gray: np.ndarray, method: str = "bilateral") -> np.ndarray:
    """Reduce camera sensor noise and JPEG speckles while keeping letter edges.

    Why: noise dots become fake characters ("." or ",") after binarization,
    which is especially harmful around prices. A bilateral filter smooths flat
    areas but preserves strong edges such as strokes; Non-Local Means is
    stronger but slower.
    """
    if method == "none":
        return gray
    if method == "nlmeans":
        return cv2.fastNlMeansDenoising(gray, None, h=10, templateWindowSize=7, searchWindowSize=21)
    return cv2.bilateralFilter(gray, 7, 50, 50)


# --------------------------------------------------------------------------
# 4. Shadow removal
# --------------------------------------------------------------------------
def remove_shadows(gray: np.ndarray) -> np.ndarray:
    """Flatten uneven lighting (hand or phone shadows, a lamp on one side).

    How: dilating with a 7x7 kernel erases thin dark strokes (the text), and
    a big median blur turns what is left into a smooth estimate of the paper
    brightness. Subtracting that background leaves only the text, on evenly
    white paper.
    """
    dilated = cv2.dilate(gray, np.ones((7, 7), np.uint8))
    background = cv2.medianBlur(dilated, 21)
    difference = cv2.absdiff(gray, background)
    flattened = 255 - difference
    return cv2.normalize(flattened, None, 0, 255, cv2.NORM_MINMAX)


# --------------------------------------------------------------------------
# 5. Contrast (CLAHE)
# --------------------------------------------------------------------------
def apply_clahe(gray: np.ndarray, clip_limit: float = 1.2, tile: int = 8) -> np.ndarray:
    """Boost local contrast with CLAHE.

    Why: thermal paper fades unevenly, so some letters are light gray on light
    gray. CLAHE (Contrast Limited Adaptive Histogram Equalization) stretches
    contrast tile by tile, and the clip limit stops it from amplifying noise.
    We use a gentle clip limit (1.2): stronger values also darken the blur
    halo around letters, which closes the holes in 0, 6, 8 and 9.
    """
    clahe = cv2.createCLAHE(clipLimit=clip_limit, tileGridSize=(tile, tile))
    return clahe.apply(gray)


# --------------------------------------------------------------------------
# 6. Deskew
# --------------------------------------------------------------------------
def rotate_image(gray: np.ndarray, angle: float, border_value: int = 255) -> np.ndarray:
    """Rotate counter-clockwise by ``angle`` degrees, enlarging the canvas so nothing is cut off."""
    if abs(angle) < 0.01:
        return gray
    height, width = gray.shape[:2]
    center = (width / 2.0, height / 2.0)
    matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
    cos, sin = abs(matrix[0, 0]), abs(matrix[0, 1])
    new_width = int(height * sin + width * cos)
    new_height = int(height * cos + width * sin)
    # Shift so the rotated image is centred in the bigger canvas.
    matrix[0, 2] += new_width / 2.0 - center[0]
    matrix[1, 2] += new_height / 2.0 - center[1]
    border = (border_value, border_value, border_value) if gray.ndim == 3 else border_value
    return cv2.warpAffine(gray, matrix, (new_width, new_height), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=border)


def _profile_score(text_mask: np.ndarray, angle: float) -> float:
    """How "line-like" the text looks after rotating by ``angle``.

    When text lines are horizontal, the row sums alternate sharply between
    full rows (text) and empty rows (gaps), so the squared differences between
    neighbouring rows are large. Tilted text smears rows together.
    """
    rotated = rotate_image(text_mask, angle, border_value=0)
    row_sums = rotated.sum(axis=1, dtype=np.float64)
    return float(np.sum(np.diff(row_sums) ** 2))


def estimate_skew_angle(gray: np.ndarray, max_angle: float = 15.0) -> float:
    """Estimate the rotation (degrees, counter-clockwise) that makes text horizontal.

    Method: a projection-profile search (coarse 1° steps, then 0.1° steps)
    on a small binarized copy. If the image has almost no text pixels we fall
    back to ``minAreaRect`` over the text pixels. The result is clamped to
    ±``max_angle`` because larger values are more likely to be mistakes than
    real tilt (and 90° rotations are handled by EXIF).
    """
    height, width = gray.shape[:2]
    scale = min(1.0, 500.0 / max(height, width))
    small = cv2.resize(gray, (max(1, int(width * scale)), max(1, int(height * scale))), interpolation=cv2.INTER_AREA)
    # Text becomes white (255) on black so row sums count text pixels.
    _, text_mask = cv2.threshold(small, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    text_fraction = float(np.count_nonzero(text_mask)) / text_mask.size
    if text_fraction < 0.002:
        return 0.0
    if text_fraction > 0.6:
        # Mostly dark image (unlikely to be text); minAreaRect is safer here.
        points = cv2.findNonZero(255 - text_mask)
        if points is None:
            return 0.0
        angle = cv2.minAreaRect(points)[-1]
        if angle > 45:
            angle -= 90
        return float(np.clip(angle, -max_angle, max_angle))

    coarse_angles = np.arange(-max_angle, max_angle + 0.001, 1.0)
    coarse_scores = [_profile_score(text_mask, float(a)) for a in coarse_angles]
    best = float(coarse_angles[int(np.argmax(coarse_scores))])
    fine_angles = np.arange(best - 1.0, best + 1.0001, 0.1)
    fine_scores = [_profile_score(text_mask, float(a)) for a in fine_angles]
    best = float(fine_angles[int(np.argmax(fine_scores))])
    return float(np.clip(best, -max_angle, max_angle))


def deskew(gray: np.ndarray, max_angle: float = 15.0) -> tuple[np.ndarray, float]:
    """Rotate the image so text lines are horizontal.

    Why: Tesseract reads line by line; even 3-5° of tilt makes it merge
    neighbouring lines or split one line into two.

    Returns:
        The straightened image and the rotation applied (degrees).
    """
    angle = estimate_skew_angle(gray, max_angle)
    if abs(angle) < 0.3:
        return gray, 0.0  # Too small to matter; rotating would only blur.
    return rotate_image(gray, angle), angle


# --------------------------------------------------------------------------
# 7. Binarization
# --------------------------------------------------------------------------
def adaptive_binarize(gray: np.ndarray, block_size: int = 31, c: int = 15) -> np.ndarray:
    """Black text on white using a *local* threshold per neighbourhood.

    Why: a single global threshold fails when one end of the receipt is
    darker than the other. The Gaussian-weighted local mean adapts to that.
    ``block_size`` must be odd and larger than a letter; ``c`` is how much
    darker than its surroundings a pixel must be to count as ink.
    """
    return cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, block_size, c)


def otsu_binarize(gray: np.ndarray) -> np.ndarray:
    """Black text on white using Otsu's automatic global threshold.

    Why: on evenly lit receipts Otsu gives cleaner, unbroken letters than the
    adaptive method. A light blur first removes speckles that would otherwise
    survive as dots.
    """
    blurred = cv2.GaussianBlur(gray, (3, 3), 0)
    _, binary = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return binary


# --------------------------------------------------------------------------
# Full preprocessing
# --------------------------------------------------------------------------
def preprocess(image: np.ndarray, config: Optional[PipelineConfig] = None) -> PreprocessResult:
    """Run all preprocessing steps and return the named variants.

    Args:
        image: BGR (or gray) uint8 image.
        config: Pipeline settings (sizes, thresholds).

    Returns:
        ``PreprocessResult`` whose ``variants`` maps a name to a 2-D uint8 image.
    """
    config = config or PipelineConfig()
    result = PreprocessResult()

    working, scale = resize_for_ocr(image, config.min_image_width, config.max_image_side)
    result.scale = scale
    result.steps.append(f"resize x{scale:.2f}")

    warped, note = detect_document(working, config.document_min_area_ratio)
    if warped is not None:
        result.document_cropped = True
        # The crop is smaller than the photo, so make sure text is still big enough.
        working, _ = resize_for_ocr(warped, config.min_image_width, config.max_image_side)
        result.steps.append("document_crop")
    else:
        result.warnings.append(note)

    gray = to_gray(working)
    gray = denoise(gray, config.denoise_method)
    result.steps.append(f"denoise:{config.denoise_method}")
    gray = remove_shadows(gray)
    result.steps.append("shadow_removal")
    gray, angle = deskew(gray, config.deskew_max_angle)
    result.skew_angle = angle
    result.steps.append(f"deskew {angle:+.1f}deg")

    # Binarize the shadow-free gray image directly: running CLAHE first makes
    # strokes thicker and Tesseract then confuses 0 with 6/8 on blurry photos.
    result.variants["gray_clahe"] = apply_clahe(gray)
    result.steps.append("clahe")
    result.variants["otsu_binary"] = otsu_binarize(gray)
    result.variants["adaptive_binary"] = adaptive_binarize(gray)
    return result
