"""Choose an OCR engine, with a fallback chain.

In ``auto`` mode the registry walks ``config.engine_preference``
(default: tesseract -> easyocr -> paddleocr -> sidecar) and returns the first
engine that works, recording why each skipped engine was skipped. When the
user asks for a specific engine (``--engine easyocr``) only that engine is
tried, so the sidecar can never silently replace a real engine.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from ..config import PipelineConfig
from ..schemas import EngineAttempt
from .base import INSTALL_HINT, OCREngine
from .easyocr_engine import EasyOCREngine
from .gemini_engine import GeminiEngine
from .google_vision_engine import GoogleVisionEngine
from .paddle_engine import PaddleOCREngine, PaddleOCRGeneralEngine
from .sidecar_engine import SidecarEngine, has_sidecar
from .tesseract_engine import TesseractEngine

ENGINE_CLASSES: dict[str, type] = {
    "gemini": GeminiEngine,
    "google_vision": GoogleVisionEngine,
    "tesseract": TesseractEngine,
    "easyocr": EasyOCREngine,
    "paddleocr": PaddleOCREngine,
    "paddleocr_general": PaddleOCRGeneralEngine,
    "sidecar": SidecarEngine,
}
REAL_ENGINES = ("gemini", "google_vision", "tesseract", "easyocr", "paddleocr")
CLOUD_ENGINES = ("gemini", "google_vision")


@dataclass
class EngineSelection:
    """The chosen engine (or None) and the record of what was tried."""

    engine: Optional[OCREngine] = None
    engines_tried: list[EngineAttempt] = field(default_factory=list)
    error: Optional[str] = None

    @property
    def name(self) -> str:
        return self.engine.name if self.engine is not None else "none"


def create_engine(name: str, config: Optional[PipelineConfig] = None) -> OCREngine:
    """Instantiate an engine by name. Raises ``KeyError`` for unknown names."""
    if name not in ENGINE_CLASSES:
        raise KeyError(f"Unknown OCR engine {name!r}. Choose from: {', '.join(ENGINE_CLASSES)}")
    return ENGINE_CLASSES[name](config or PipelineConfig())


def list_engines(config: Optional[PipelineConfig] = None) -> list[EngineAttempt]:
    """Quick availability status of every engine (no model loading)."""
    config = config or PipelineConfig.from_env()
    statuses = []
    for name in ENGINE_CLASSES:
        try:
            available, reason = create_engine(name, config).is_available()
        except Exception as exc:  # an engine's check must never crash the caller
            available, reason = False, f"check failed: {type(exc).__name__}: {exc}"
        statuses.append(EngineAttempt(name=name, available=available, reason=reason))
    return statuses


def get_engine(
    config: PipelineConfig,
    source_path: Optional[Path] = None,
    cache: Optional[dict[str, OCREngine]] = None,
    exclude: Optional[set[str]] = None,
) -> EngineSelection:
    """Return the first usable engine for this image.

    Args:
        config: Pipeline settings (``engine`` and ``engine_preference``).
        source_path: Path of the image, used to see if a sidecar ``.txt`` exists.
        cache: Optional dict to reuse engine objects between scans (keeps
            EasyOCR/PaddleOCR models loaded).
        exclude: Engine names to skip (used after an engine failed at scan
            time, e.g. Gemini without internet, to fall back to the next one).
    """
    selection = EngineSelection()
    explicit = config.engine.lower() != "auto"
    names = [config.engine.lower()] if explicit else [name.lower() for name in config.engine_preference]
    names = [name for name in names if name not in (exclude or set())]
    if not names:
        selection.error = "Every OCR engine failed for this image."
        return selection
    last_reason = ""
    for name in names:
        if name not in ENGINE_CLASSES:
            last_reason = f"unknown engine name '{name}' (choose from {', '.join(ENGINE_CLASSES)})"
            selection.engines_tried.append(EngineAttempt(name=name, available=False, reason=last_reason))
            continue
        try:
            engine = cache.get(name) if cache is not None else None
            if engine is None:
                engine = create_engine(name, config)
                if cache is not None:
                    cache[name] = engine
            available, reason = engine.is_available()
            if available and name == "sidecar" and not has_sidecar(source_path):
                available, reason = False, "no ground-truth .txt next to this image (sidecar works on generated samples only)"
            if available:
                available, prepared_reason = engine.prepare()
                reason = prepared_reason or reason
        except Exception as exc:
            available, reason = False, f"engine check crashed: {type(exc).__name__}: {exc}"
            engine = None
        last_reason = reason
        selection.engines_tried.append(EngineAttempt(name=name, available=available, reason=reason))
        if available and engine is not None:
            selection.engine = engine
            return selection

    if explicit:
        selection.error = f"The requested OCR engine '{names[0]}' is not available: {last_reason}\n\n{INSTALL_HINT}"
    else:
        selection.error = INSTALL_HINT
    return selection
