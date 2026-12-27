"""Common OCR interface shared by every engine.

To add a new engine, write a class with:

* ``name``: a short string such as ``"myengine"``
* ``is_available() -> (bool, reason)``: a *quick* check (imports, binaries)
* ``prepare() -> (bool, reason)``: optional heavy setup (loading models).
  Return ``(False, reason)`` instead of raising.
* ``recognize(image_bgr, source_path=None) -> OCRResult``

Optional class attribute ``uses_original_image = True`` tells the pipeline to
send the colour photo once instead of the preprocessed black-and-white
variants (cloud models are trained on raw photos and are billed per call).

then register it in ``registry.py``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Protocol, Sequence, runtime_checkable

import numpy as np

INSTALL_HINT = (
    "No OCR engine is available, so the receipt text could not be read.\n"
    "Install Tesseract with Arabic support (recommended, small and works offline):\n"
    "  - Google Colab:   !apt-get -qq install -y tesseract-ocr tesseract-ocr-ara && pip install pytesseract\n"
    "  - Ubuntu/Debian:  sudo apt-get install -y tesseract-ocr tesseract-ocr-ara && pip install pytesseract\n"
    "  - macOS:          brew install tesseract tesseract-lang && pip install pytesseract\n"
    "  - Windows:        install from https://github.com/UB-Mannheim/tesseract/wiki (tick 'Arabic' under\n"
    "                    Additional language data), then `pip install pytesseract` and set\n"
    "                    TESSERACT_CMD=C:\\Program Files\\Tesseract-OCR\\tesseract.exe\n"
    "Then run `python check_setup.py` to confirm."
)


@dataclass
class OCRLine:
    """One line of recognized text.

    Attributes:
        text: The text in logical (reading) order.
        confidence: 0-1, how sure the engine is.
        bbox: ``(x1, y1, x2, y2)`` in pixels of the image given to the engine,
            or ``(0, 0, 0, 0)`` when unknown.
    """

    text: str
    confidence: float
    bbox: tuple[int, int, int, int] = (0, 0, 0, 0)

    def to_dict(self) -> dict:
        return {"text": self.text, "confidence": float(self.confidence), "bbox": [int(v) for v in self.bbox]}


@dataclass
class OCRResult:
    """Everything an engine returns for one image."""

    lines: list[OCRLine] = field(default_factory=list)
    engine_name: str = "none"
    raw_text: str = ""
    elapsed_ms: float = 0.0
    warnings: list[str] = field(default_factory=list)
    error: Optional[str] = None
    # Optional fields read directly by a vision-language model (Gemini):
    # merchant, date, total, items ... The pipeline merges them with the
    # rule-based results (see receipt_pipeline/llm_fields.py).
    structured: Optional[dict] = None

    @property
    def mean_confidence(self) -> float:
        """Average line confidence (0 when there are no lines)."""
        if not self.lines:
            return 0.0
        return float(sum(line.confidence for line in self.lines) / len(self.lines))

    @property
    def texts(self) -> list[str]:
        return [line.text for line in self.lines]


@runtime_checkable
class OCREngine(Protocol):
    """Interface every OCR engine implements."""

    name: str

    def is_available(self) -> tuple[bool, str]:
        """Quick check: ``(available, human-readable reason)``."""

    def prepare(self) -> tuple[bool, str]:
        """Heavy setup such as loading models. Never raises."""

    def recognize(self, image_bgr: np.ndarray, source_path: Optional[Path] = None) -> OCRResult:
        """Read text from an image. Never raises; problems go into ``OCRResult.error``."""


def sort_lines(lines: Sequence[OCRLine]) -> list[OCRLine]:
    """Sort lines top-to-bottom (then left-to-right for lines at the same height)."""
    return sorted(lines, key=lambda line: (line.bbox[1] + line.bbox[3], line.bbox[0]))


def ensure_bgr(image: np.ndarray) -> np.ndarray:
    """Engines expect 3-channel images; preprocessing variants are 1-channel."""
    import cv2

    if image.ndim == 2:
        return cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
    return image


def merge_boxes_into_lines(
    boxes: Sequence[tuple[tuple[int, int, int, int], str, float]],
    overlap_ratio: float = 0.5,
) -> list[OCRLine]:
    """Group word/segment boxes into text lines by vertical overlap.

    Engines like EasyOCR and PaddleOCR return separate boxes for parts of a
    line ("Milk", "2 x 15.00", "30.00"). Two boxes belong to the same line when
    they overlap vertically by at least ``overlap_ratio`` of the shorter box.
    Within a line, Arabic-dominant lines are ordered right-to-left so the
    joined text is in reading order.
    """
    from ..text_normalize import count_scripts

    ordered = sorted(boxes, key=lambda b: (b[0][1] + b[0][3]) / 2.0)
    groups: list[list[tuple[tuple[int, int, int, int], str, float]]] = []
    for box in ordered:
        (x1, y1, x2, y2), _, _ = box
        placed = False
        for group in groups:
            gy1 = min(b[0][1] for b in group)
            gy2 = max(b[0][3] for b in group)
            overlap = min(y2, gy2) - max(y1, gy1)
            shorter = max(1, min(y2 - y1, gy2 - gy1))
            if overlap / shorter >= overlap_ratio:
                group.append(box)
                placed = True
                break
        if not placed:
            groups.append([box])

    lines: list[OCRLine] = []
    for group in groups:
        texts = " ".join(b[1] for b in group)
        arabic, latin = count_scripts(texts)
        right_to_left = arabic > latin
        group.sort(key=lambda b: b[0][0], reverse=right_to_left)
        text = " ".join(b[1].strip() for b in group if b[1].strip())
        if not text:
            continue
        confidence = sum(b[2] for b in group) / len(group)
        bbox = (
            min(b[0][0] for b in group), min(b[0][1] for b in group),
            max(b[0][2] for b in group), max(b[0][3] for b in group),
        )
        lines.append(OCRLine(text=text, confidence=float(confidence), bbox=bbox))
    return sort_lines(lines)
