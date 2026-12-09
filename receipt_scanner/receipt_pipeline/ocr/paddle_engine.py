"""PaddleOCR engine (optional, heavy).

PaddleOCR is strong on printed text and has an Arabic recognition model
(``lang="ar"`` in 3.x, ``lang="arabic"`` in 2.x). That model's character set also contains Latin letters
and Western digits, so it reads mixed Arabic/English receipts and prices.

PaddleOCR changed its API between 2.x (``.ocr(img)``) and 3.x
(``.predict(img)``). This adapter detects which one is installed and parses
both result shapes. Every failure is turned into "engine unavailable".
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Optional

import numpy as np

from ..config import PipelineConfig
from ..logging_utils import get_logger
from .base import OCRResult, ensure_bgr, merge_boxes_into_lines
from .easyocr_engine import resolve_gpu

logger = get_logger(__name__)

_MODEL_CACHE: dict[tuple[str, bool], Any] = {}


def _points_to_box(points: Any) -> tuple[int, int, int, int]:
    """Convert a 4-point polygon or an [x1, y1, x2, y2] box to (x1, y1, x2, y2)."""
    array = np.asarray(points, dtype=np.float32).reshape(-1)
    if array.size == 4:
        x1, y1, x2, y2 = array.tolist()
        return int(x1), int(y1), int(x2), int(y2)
    xs = array[0::2]
    ys = array[1::2]
    return int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())


class PaddleOCREngine:
    """OCR with PaddleOCR (2.x or 3.x)."""

    name = "paddleocr"
    preferred_variants = ("gray_clahe",)  # one gray image, like EasyOCR

    def __init__(self, config: Optional[PipelineConfig] = None) -> None:
        self.config = config or PipelineConfig()
        self._prepare_status: Optional[tuple[bool, str]] = None
        self.api_version: Optional[str] = None

    def is_available(self) -> tuple[bool, str]:
        """Quick check: can ``paddleocr`` and ``paddle`` be imported?"""
        if self.name in self.config.disabled_engines:
            return False, "disabled by configuration (RECEIPT_DISABLED_ENGINES)"
        try:
            import paddleocr  # type: ignore[import-not-found]
        except ImportError:
            return False, "Python package 'paddleocr' is not installed (optional; see requirements-ocr.txt)."
        except Exception as exc:
            return False, f"paddleocr could not be imported: {type(exc).__name__}: {exc}"
        try:
            import paddle  # type: ignore[import-not-found]  # noqa: F401
        except Exception:
            return False, "PaddleOCR needs 'paddlepaddle' (pip install paddlepaddle) which is not installed."
        if self._prepare_status is not None and not self._prepare_status[0]:
            return self._prepare_status
        version = getattr(paddleocr, "__version__", "unknown")
        return True, f"paddleocr {version} installed (models download on first use)"

    def _create_v3(self, PaddleOCR: Any, gpu: bool) -> tuple[Any, str]:
        """Create a PaddleOCR 3.x object, trying the ways Arabic can be selected.

        PaddleOCR 3.x renamed the language code: it is ``"ar"`` (2.x used
        ``"arabic"``). If neither code works, we ask for the Arabic recognition
        model by name (``arabic_PP-OCRv5_mobile_rec``, then the v3 model).
        """
        common = {
            # Orientation and unwarping are already done by our preprocessing.
            "use_doc_orientation_classify": False,
            "use_doc_unwarping": False,
            "use_textline_orientation": False,
            "device": "gpu" if gpu else "cpu",
        }
        if not gpu:
            # PaddlePaddle 3.3 on CPU crashes at the first image with
            # "ConvertPirAttribute2RuntimeAttribute not support" when oneDNN
            # (MKLDNN) acceleration is on, so it is off by default.
            common["enable_mkldnn"] = self.config.paddle_enable_mkldnn
        attempts: list[tuple[str, dict[str, Any]]] = []
        for lang in dict.fromkeys([self.config.paddle_lang, "ar", "arabic"]):
            attempts.append((f"lang={lang}", {"lang": lang}))
        for model_name in ("arabic_PP-OCRv5_mobile_rec", "arabic_PP-OCRv3_mobile_rec"):
            attempts.append((model_name, {"text_recognition_model_name": model_name}))
        errors = []
        for label, options in attempts:
            try:
                return PaddleOCR(**options, **common), label
            except TypeError:
                # Older 3.x without some of the "common" options.
                try:
                    return PaddleOCR(**options), label
                except Exception as exc:
                    errors.append(f"{label}: {exc}")
            except Exception as exc:
                errors.append(f"{label}: {exc}")
        raise RuntimeError("no Arabic model could be loaded (" + " | ".join(errors) + ")")

    def prepare(self) -> tuple[bool, str]:
        """Create the PaddleOCR object once (downloads models the first time)."""
        if self._prepare_status is not None:
            return self._prepare_status
        available, reason = self.is_available()
        if not available:
            self._prepare_status = (False, reason)
            return self._prepare_status
        gpu = resolve_gpu(self.config.use_gpu)
        key = (self.config.paddle_lang, gpu)
        model_label = "cached"
        try:
            from paddleocr import PaddleOCR  # type: ignore[import-not-found]

            if key not in _MODEL_CACHE:
                if hasattr(PaddleOCR, "predict"):
                    model, model_label = self._create_v3(PaddleOCR, gpu)
                else:
                    # 2.x still uses lang="arabic".
                    lang = "arabic" if self.config.paddle_lang in ("ar", "arabic") else self.config.paddle_lang
                    try:
                        model = PaddleOCR(use_angle_cls=True, lang=lang, show_log=False, use_gpu=gpu)
                    except TypeError:
                        model = PaddleOCR(lang=lang)
                    model_label = f"lang={lang}"
                _MODEL_CACHE[key] = model
            self.api_version = "3.x" if hasattr(_MODEL_CACHE[key], "predict") else "2.x"
        except Exception as exc:
            self._prepare_status = (False, f"PaddleOCR could not start ({type(exc).__name__}: {exc}).")
            return self._prepare_status
        self._prepare_status = (True, f"PaddleOCR ready (API {self.api_version}, {model_label}, gpu={gpu})")
        return self._prepare_status

    @staticmethod
    def _parse_v3(output: Any) -> list[tuple[tuple[int, int, int, int], str, float]]:
        """Parse 3.x ``predict`` output: a list of dict-like page results."""
        boxes = []
        for page in output or []:
            data = page
            if not hasattr(data, "get") and hasattr(page, "json"):
                data = page.json.get("res", {})
            texts = list(data.get("rec_texts", []) or [])
            scores = list(data.get("rec_scores", []) or [])
            polys = data.get("rec_polys")
            if polys is None or len(polys) == 0:
                polys = data.get("rec_boxes", [])
            for i, text in enumerate(texts):
                if i >= len(polys):
                    break
                score = float(scores[i]) if i < len(scores) else 0.0
                boxes.append((_points_to_box(polys[i]), str(text), score))
        return boxes

    @staticmethod
    def _parse_v2(output: Any) -> list[tuple[tuple[int, int, int, int], str, float]]:
        """Parse 2.x ``ocr`` output: ``[[ [points, (text, score)], ... ]]``."""
        boxes = []
        for page in output or []:
            for entry in page or []:
                try:
                    points, (text, score) = entry[0], entry[1]
                except (TypeError, ValueError, IndexError):
                    continue
                boxes.append((_points_to_box(points), str(text), float(score)))
        return boxes

    def recognize(self, image_bgr: np.ndarray, source_path: Optional[Path] = None) -> OCRResult:
        """Run PaddleOCR and merge its text boxes into lines."""
        start = time.perf_counter()
        result = OCRResult(engine_name=self.name)
        ready, reason = self.prepare()
        if not ready:
            result.error = reason
            return result
        try:
            model = _MODEL_CACHE[(self.config.paddle_lang, resolve_gpu(self.config.use_gpu))]
            image = ensure_bgr(image_bgr)
            if self.api_version == "3.x":
                boxes = self._parse_v3(model.predict(image))
            else:
                boxes = self._parse_v2(model.ocr(image, cls=True))
            # Note: some PaddleOCR Arabic model versions output Arabic words in
            # visual (reversed) order. If you see reversed Arabic, compare with
            # Tesseract and report it in the evaluation; the parsers are
            # order-independent for numbers, but merchant matching is not.
            result.lines = merge_boxes_into_lines(boxes)
            result.raw_text = "\n".join(line.text for line in result.lines)
        except Exception as exc:
            result.error = f"PaddleOCR failed: {type(exc).__name__}: {exc}"
        result.elapsed_ms = (time.perf_counter() - start) * 1000.0
        return result
