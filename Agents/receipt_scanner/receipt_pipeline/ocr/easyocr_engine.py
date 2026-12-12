"""EasyOCR engine.

EasyOCR (deep learning, PyTorch) is usually more accurate than Tesseract on
Arabic and on blurry or curved text, but it is a large install (~1-2 GB with
PyTorch), downloads its models from the internet on first use, and is slow on
CPU. The reader is created lazily and cached because loading it takes seconds.
"""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any, Optional

import numpy as np

from ..config import PipelineConfig
from ..logging_utils import get_logger
from .base import OCRResult, ensure_bgr, merge_boxes_into_lines

logger = get_logger(__name__)

# Cache of loaded readers keyed by (languages, gpu). Shared by all instances.
_READER_CACHE: dict[tuple[tuple[str, ...], bool], Any] = {}


def gpu_available() -> bool:
    """True if PyTorch sees a CUDA GPU (False if torch is missing)."""
    try:
        import torch  # type: ignore[import-not-found]

        return bool(torch.cuda.is_available())
    except Exception:
        return False


def resolve_gpu(setting: str) -> bool:
    """Turn the ``use_gpu`` setting ("auto"/"true"/"false") into a bool."""
    setting = str(setting).lower()
    if setting in ("true", "1", "yes"):
        return True
    if setting in ("false", "0", "no"):
        return False
    return gpu_available()


# EasyOCR sometimes drops the small decimal point of prices and returns
# "70 00" instead of "70.00". A number followed by a space and exactly two
# digits inside ONE detected box is treated as a price. (Colons are left
# alone: "14:32" is a time.)
_SPLIT_DECIMAL_RE = re.compile(r"^(\d{1,6}) (\d{2})$")


def repair_decimal(text: str) -> str:
    """Fix ``"70 00"`` -> ``"70.00"`` for a single EasyOCR box (only whole-box matches)."""
    match = _SPLIT_DECIMAL_RE.match(text.strip())
    return f"{match.group(1)}.{match.group(2)}" if match else text


class EasyOCREngine:
    """OCR with EasyOCR (Arabic + English)."""

    name = "easyocr"
    # Deep-learning OCR reads gray photos better than black-and-white
    # versions, and each extra variant costs seconds, so use one image.
    preferred_variants = ("gray_clahe",)

    def __init__(self, config: Optional[PipelineConfig] = None) -> None:
        self.config = config or PipelineConfig()
        self._prepare_status: Optional[tuple[bool, str]] = None

    def is_available(self) -> tuple[bool, str]:
        """Quick check: is the package importable? (Models are checked in ``prepare``.)"""
        if self.name in self.config.disabled_engines:
            return False, "disabled by configuration (RECEIPT_DISABLED_ENGINES)"
        try:
            import easyocr  # type: ignore[import-not-found]  # noqa: F401
        except ImportError:
            return False, "Python package 'easyocr' is not installed (pip install easyocr; needs PyTorch)."
        except Exception as exc:  # e.g. a broken torch install
            return False, f"easyocr could not be imported: {type(exc).__name__}: {exc}"
        if self._prepare_status is not None and not self._prepare_status[0]:
            return self._prepare_status
        return True, "easyocr installed (models download on first use; needs internet once)"

    def _key(self) -> tuple[tuple[str, ...], bool]:
        return tuple(self.config.easyocr_langs), resolve_gpu(self.config.use_gpu)

    def prepare(self) -> tuple[bool, str]:
        """Load (and if needed download) the models once. Never raises."""
        if self._prepare_status is not None:
            return self._prepare_status
        available, reason = self.is_available()
        if not available:
            self._prepare_status = (False, reason)
            return self._prepare_status
        key = self._key()
        if key not in _READER_CACHE:
            try:
                import easyocr  # type: ignore[import-not-found]

                _READER_CACHE[key] = easyocr.Reader(list(key[0]), gpu=key[1], verbose=False)
            except Exception as exc:
                # Typical causes: no internet for the first model download, or torch problems.
                self._prepare_status = (
                    False,
                    f"EasyOCR could not load its models ({type(exc).__name__}: {exc}). "
                    "The first run needs internet to download them.",
                )
                return self._prepare_status
        self._prepare_status = (True, f"EasyOCR ready (languages {list(key[0])}, gpu={key[1]})")
        return self._prepare_status

    def recognize(self, image_bgr: np.ndarray, source_path: Optional[Path] = None) -> OCRResult:
        """Detect text boxes, then merge them into lines by vertical overlap."""
        start = time.perf_counter()
        result = OCRResult(engine_name=self.name)
        ready, reason = self.prepare()
        if not ready:
            result.error = reason
            return result
        try:
            reader = _READER_CACHE[self._key()]
            detections = reader.readtext(ensure_bgr(image_bgr), detail=1, paragraph=False)
            boxes = []
            for points, text, confidence in detections:
                xs = [int(p[0]) for p in points]
                ys = [int(p[1]) for p in points]
                boxes.append(((min(xs), min(ys), max(xs), max(ys)), repair_decimal(str(text)), float(confidence)))
            result.lines = merge_boxes_into_lines(boxes)
            result.raw_text = "\n".join(line.text for line in result.lines)
        except Exception as exc:
            result.error = f"EasyOCR failed: {type(exc).__name__}: {exc}"
        result.elapsed_ms = (time.perf_counter() - start) * 1000.0
        return result
