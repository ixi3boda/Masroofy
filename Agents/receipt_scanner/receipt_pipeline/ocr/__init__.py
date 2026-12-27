"""OCR engines and the engine registry."""

from .base import INSTALL_HINT, OCREngine, OCRLine, OCRResult
from .registry import ENGINE_CLASSES, EngineSelection, create_engine, get_engine, list_engines
from .sidecar_engine import SIDECAR_WARNING, has_sidecar

__all__ = [
    "ENGINE_CLASSES",
    "EngineSelection",
    "INSTALL_HINT",
    "OCREngine",
    "OCRLine",
    "OCRResult",
    "SIDECAR_WARNING",
    "create_engine",
    "get_engine",
    "has_sidecar",
    "list_engines",
]
