"""Tesseract OCR engine (via ``pytesseract``).

Tesseract is the default engine: it is small, free, runs offline on CPU, and
installs in one command on Colab/Linux/macOS/Windows. Its Arabic accuracy is
lower than its English accuracy, especially on low-quality photos.
"""

from __future__ import annotations

import os
import shutil
import time
from pathlib import Path
from typing import Any, Optional

import cv2
import numpy as np

from ..config import PipelineConfig
from ..logging_utils import get_logger
from .base import OCRLine, OCRResult, sort_lines

logger = get_logger(__name__)

ARABIC_HELP = (
    "Tesseract's Arabic data (ara) is missing, so only English will be read. Install it with: "
    "Colab/Ubuntu `sudo apt-get install -y tesseract-ocr-ara`; macOS `brew install tesseract-lang`; "
    "Windows: re-run the UB Mannheim installer and tick 'Arabic' under 'Additional language data'."
)

WINDOWS_DEFAULT_PATHS = [
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
]


class TesseractEngine:
    """OCR with the Tesseract command-line program."""

    name = "tesseract"

    def __init__(self, config: Optional[PipelineConfig] = None) -> None:
        self.config = config or PipelineConfig()
        self._status: Optional[tuple[bool, str]] = None
        self._langs: str = "eng"
        self._warnings: list[str] = []
        self.version: Optional[str] = None
        self.languages: set[str] = set()

    # ------------------------------------------------------------------
    def _find_binary(self) -> Optional[str]:
        """Locate the tesseract executable (config/env first, then PATH, then Windows defaults)."""
        configured = self.config.tesseract_cmd
        if configured:
            if Path(configured).exists():
                return configured
            found = shutil.which(configured)
            if found:
                return found
            return None
        found = shutil.which("tesseract")
        if found:
            return found
        if os.name == "nt":
            for candidate in WINDOWS_DEFAULT_PATHS:
                if Path(candidate).exists():
                    return candidate
        return None

    def is_available(self) -> tuple[bool, str]:
        """Check pytesseract, the binary, its version and the language data."""
        if self._status is not None:
            return self._status
        if self.name in self.config.disabled_engines:
            self._status = (False, "disabled by configuration (RECEIPT_DISABLED_ENGINES)")
            return self._status
        try:
            import pytesseract  # type: ignore[import-not-found]
        except ImportError:
            self._status = (False, "Python package 'pytesseract' is not installed (pip install pytesseract).")
            return self._status
        binary = self._find_binary()
        if binary is None:
            where = f" at TESSERACT_CMD={self.config.tesseract_cmd}" if self.config.tesseract_cmd else " on PATH"
            self._status = (False, f"Tesseract program not found{where}. See README 'Install real OCR'.")
            return self._status
        pytesseract.pytesseract.tesseract_cmd = binary
        try:
            self.version = str(pytesseract.get_tesseract_version())
        except Exception as exc:
            self._status = (False, f"Tesseract found at {binary} but could not run: {exc}")
            return self._status
        try:
            self.languages = set(pytesseract.get_languages(config=""))
        except Exception as exc:
            logger.debug("Could not list Tesseract languages: %s", exc)
            self.languages = set()
        requested = [lang for lang in self.config.tesseract_langs.split("+") if lang]
        usable = [lang for lang in requested if lang in self.languages]
        if "ara" in requested and "ara" not in self.languages:
            self._warnings.append(ARABIC_HELP)
        if not usable:
            if "eng" in self.languages:
                usable = ["eng"]
            else:
                self._status = (False, f"Tesseract {self.version} has none of the languages {requested}. {ARABIC_HELP}")
                return self._status
        self._langs = "+".join(usable)
        note = " (Arabic data missing!)" if self._warnings else ""
        self._status = (True, f"Tesseract {self.version}, languages {self._langs}{note}")
        return self._status

    def prepare(self) -> tuple[bool, str]:
        """Tesseract has no models to load; availability is enough."""
        return self.is_available()

    # ------------------------------------------------------------------
    def _image_to_data(self, image: np.ndarray, psm: int) -> dict[str, list[Any]]:
        import pytesseract  # type: ignore[import-not-found]

        config = f"--oem 1 --psm {psm}"
        try:
            return pytesseract.image_to_data(
                image, lang=self._langs, config=config,
                output_type=pytesseract.Output.DICT, timeout=self.config.ocr_timeout_s,
            )
        except pytesseract.TesseractError as exc:
            # Some language packs only ship legacy models; retry without --oem 1.
            logger.debug("Tesseract with --oem 1 failed (%s); retrying with default OEM", exc)
            return pytesseract.image_to_data(
                image, lang=self._langs, config=f"--psm {psm}",
                output_type=pytesseract.Output.DICT, timeout=self.config.ocr_timeout_s,
            )

    @staticmethod
    def _group_lines(data: dict[str, list[Any]]) -> list[OCRLine]:
        """Group Tesseract's word rows into lines by (block, paragraph, line)."""
        groups: dict[tuple[int, int, int], list[tuple[str, float, tuple[int, int, int, int]]]] = {}
        order: list[tuple[int, int, int]] = []
        for i, word in enumerate(data.get("text", [])):
            word = (word or "").strip()
            try:
                confidence = float(data["conf"][i])
            except (TypeError, ValueError):
                confidence = -1.0
            if not word or confidence < 0:
                continue  # conf -1 marks layout rows (blocks/lines), not words
            key = (int(data["block_num"][i]), int(data["par_num"][i]), int(data["line_num"][i]))
            box = (
                int(data["left"][i]), int(data["top"][i]),
                int(data["left"][i]) + int(data["width"][i]), int(data["top"][i]) + int(data["height"][i]),
            )
            if key not in groups:
                groups[key] = []
                order.append(key)
            groups[key].append((word, confidence / 100.0, box))
        lines = []
        for key in order:
            words = groups[key]
            text = " ".join(w[0] for w in words)
            confidence = sum(w[1] for w in words) / len(words)
            bbox = (
                min(w[2][0] for w in words), min(w[2][1] for w in words),
                max(w[2][2] for w in words), max(w[2][3] for w in words),
            )
            lines.append(OCRLine(text=text, confidence=confidence, bbox=bbox))
        return sort_lines(lines)

    def recognize(self, image_bgr: np.ndarray, source_path: Optional[Path] = None) -> OCRResult:
        """Run Tesseract (``--psm 6``; ``--psm 4`` if the first pass looks poor)."""
        start = time.perf_counter()
        result = OCRResult(engine_name=self.name)
        available, reason = self.is_available()
        if not available:
            result.error = reason
            return result
        result.warnings.extend(self._warnings)
        try:
            image = image_bgr if image_bgr.ndim == 2 else cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
            lines = self._group_lines(self._image_to_data(image, self.config.tesseract_psm))
            mean = sum(l.confidence for l in lines) / len(lines) if lines else 0.0
            if len(lines) < 3 or mean < 0.4:
                # psm 6 assumes one uniform block; psm 4 (single column of
                # variable-size text) sometimes does better on odd layouts.
                alt = self._group_lines(self._image_to_data(image, self.config.tesseract_alt_psm))
                alt_mean = sum(l.confidence for l in alt) / len(alt) if alt else 0.0
                if len(alt) * alt_mean > len(lines) * mean:
                    lines = alt
            result.lines = lines
            result.raw_text = "\n".join(line.text for line in lines)
        except RuntimeError as exc:  # pytesseract raises RuntimeError on timeout
            result.error = f"Tesseract timed out or failed: {exc}"
        except Exception as exc:
            result.error = f"Tesseract failed: {type(exc).__name__}: {exc}"
        result.elapsed_ms = (time.perf_counter() - start) * 1000.0
        return result
