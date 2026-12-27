"""Sidecar "engine" for offline testing ONLY.

The synthetic generator writes ``X.txt`` (the true text lines) next to each
``X.png``. This engine returns those lines as if they were OCR output, with
confidence 1.0. It lets you test the parsing logic, the pipeline and the
evaluation on a machine with no OCR installed.

Results from this engine say nothing about OCR accuracy, and every result
carries a warning saying so.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Optional

import numpy as np

from ..config import PipelineConfig
from .base import OCRLine, OCRResult

SIDECAR_WARNING = "No real OCR engine was used. Results test the parsing logic only, not OCR accuracy."


def sidecar_path(source_path: Optional[Path]) -> Optional[Path]:
    """Path of the ``.txt`` file that belongs to an image, if it exists."""
    if source_path is None:
        return None
    candidate = Path(source_path).with_suffix(".txt")
    return candidate if candidate.is_file() else None


def has_sidecar(source_path: Optional[Path]) -> bool:
    """True if the image has ground-truth text next to it."""
    return sidecar_path(source_path) is not None


class SidecarEngine:
    """Reads ground-truth text written by the synthetic generator."""

    name = "sidecar"

    def __init__(self, config: Optional[PipelineConfig] = None) -> None:
        self.config = config or PipelineConfig()

    def is_available(self) -> tuple[bool, str]:
        if self.name in self.config.disabled_engines:
            return False, "disabled by configuration (RECEIPT_DISABLED_ENGINES)"
        return True, "testing only: reads the .txt ground truth next to synthetic images"

    def prepare(self) -> tuple[bool, str]:
        return self.is_available()

    def recognize(self, image_bgr: np.ndarray, source_path: Optional[Path] = None) -> OCRResult:
        """Return the sidecar lines (confidence 1.0, unknown boxes)."""
        start = time.perf_counter()
        result = OCRResult(engine_name=self.name, warnings=[SIDECAR_WARNING])
        path = sidecar_path(source_path)
        if path is None:
            result.error = "No sidecar .txt file next to this image (the sidecar engine only works on generated samples)."
            return result
        text = path.read_text(encoding="utf-8")
        result.lines = [OCRLine(text=line.strip(), confidence=1.0) for line in text.splitlines() if line.strip()]
        result.raw_text = "\n".join(line.text for line in result.lines)
        result.elapsed_ms = (time.perf_counter() - start) * 1000.0
        return result
