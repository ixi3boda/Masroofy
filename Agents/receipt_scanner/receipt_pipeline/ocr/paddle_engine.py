"""PaddleOCR engine (optional, heavy).

PaddleOCR is strong on printed text and has an Arabic recognition model
(``lang="ar"`` in 3.x, ``lang="arabic"`` in 2.x). That model's character set also contains Latin letters
and Western digits, so it reads mixed Arabic/English receipts and prices.

PaddleOCR changed its API between 2.x (``.ocr(img)``) and 3.x
(``.predict(img)``). This adapter detects which one is installed and parses
both result shapes. Every failure is turned into "engine unavailable".
"""

from __future__ import annotations

import os
import re
import time
from pathlib import Path
from typing import Any, Optional

import numpy as np

from ..config import PipelineConfig
from ..logging_utils import get_logger
from .base import OCRResult, ensure_bgr, merge_boxes_into_lines

logger = get_logger(__name__)

_MODEL_CACHE: dict[tuple[str, bool, str, str], Any] = {}
_UNKNOWN_KWARG_RE = re.compile(r"unexpected keyword argument '([^']+)'")
_ONEDNN_ERROR_MARKERS = ("ConvertPirAttribute2RuntimeAttribute", "onednn", "mkldnn")


def paddle_version() -> Optional[tuple[int, int]]:
    """(major, minor) of the installed paddlepaddle, or None."""
    try:
        import paddle  # type: ignore[import-not-found]

        match = re.match(r"(\d+)\.(\d+)", getattr(paddle, "__version__", ""))
        return (int(match.group(1)), int(match.group(2))) if match else None
    except Exception:
        return None


def paddle_gpu_available() -> bool:
    """True if the installed paddlepaddle is the GPU build AND sees a CUDA GPU.

    Checked with Paddle itself, not PyTorch: a machine can have a GPU and
    torch, but the CPU-only paddlepaddle, and asking that build for
    device="gpu" fails.
    """
    try:
        import paddle  # type: ignore[import-not-found]

        return bool(paddle.device.is_compiled_with_cuda()) and paddle.device.cuda.device_count() > 0
    except Exception:
        return False


def resolve_paddle_gpu(setting: Any) -> bool:
    """``use_gpu`` for PaddleOCR: "auto" = use the GPU when Paddle can; "true" only if Paddle can."""
    text = str(setting).strip().lower()
    if text in ("false", "0", "no", "off"):
        return False
    available = paddle_gpu_available()
    if text in ("true", "1", "yes", "on") and not available:
        logger.warning(
            "use_gpu=true but paddlepaddle has no usable GPU (CPU build installed, or no CUDA device); "
            "running PaddleOCR on CPU. Install paddlepaddle-gpu, see README 'Run on a GPU'."
        )
    return available


def resolve_mkldnn(setting: Any, version: Optional[tuple[int, int]]) -> bool:
    """Decide whether to turn oneDNN on. ``auto``: on unless paddlepaddle is 3.3 or newer."""
    text = str(setting).strip().lower()
    if text in ("1", "true", "yes", "on"):
        return True
    if text in ("0", "false", "no", "off"):
        return False
    if version is None:
        return False
    # 0.0 is a development build; treat it like the newest (unsafe) release.
    return version != (0, 0) and version < (3, 3)


def construct_with_fallback(factory: Any, options: dict[str, Any], optional: dict[str, Any]) -> Any:
    """Call ``factory(**options, **optional)``, dropping optional arguments this version does not know.

    PaddleOCR 3.0, 3.1 and 3.2 accept different keyword arguments. Instead of
    dropping every speed option at the first ``TypeError``, drop only the
    one named in the error message and try again.
    """
    remaining = dict(optional)
    while True:
        try:
            return factory(**options, **remaining)
        except TypeError as exc:
            match = _UNKNOWN_KWARG_RE.search(str(exc))
            if match and match.group(1) in remaining:
                logger.info("PaddleOCR does not accept %r; retrying without it", match.group(1))
                remaining.pop(match.group(1))
                continue
            if remaining:
                remaining = {}  # unknown cause: last try with the bare options
                continue
            raise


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
        self.mkldnn_enabled = False
        self._mkldnn_failed = False
        self._use_gpu: Optional[bool] = None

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
        """Create a PaddleOCR 3.x object with the Arabic recognition model.

        Careful: as soon as ANY model is given by name (here the fast
        detection model), PaddleOCR 3.x ignores ``lang`` and silently loads its
        general recognition model, which cannot read Arabic. So the Arabic
        recognition model is always named explicitly. Only if no named model
        can be loaded do we fall back to ``lang="ar"`` with no model names
        (which PaddleOCR then honours, with its default detection model).

        ``paddle_rec_model="general"`` deliberately uses the general model
        (better on English-only receipts, cannot read Arabic).
        """
        common: dict[str, Any] = {
            # Orientation and unwarping are already done by our preprocessing.
            "use_doc_orientation_classify": False,
            "use_doc_unwarping": False,
            "use_textline_orientation": False,
            "device": "gpu" if gpu else "cpu",
            "text_recognition_batch_size": max(1, int(self.config.paddle_rec_batch_size)),
        }
        detection = {"text_detection_model_name": self.config.paddle_det_model} if self.config.paddle_det_model else {}
        if not gpu:
            # PaddlePaddle 3.3 on CPU crashes at the first image with
            # "ConvertPirAttribute2RuntimeAttribute not support" when oneDNN
            # is on, so "auto" only enables it for older versions.
            mkldnn = False if self._mkldnn_failed else resolve_mkldnn(self.config.paddle_enable_mkldnn, paddle_version())
            common["enable_mkldnn"] = mkldnn
            threads = int(self.config.paddle_cpu_threads) or min(8, os.cpu_count() or 1)
            common["cpu_threads"] = max(1, threads)
            self.mkldnn_enabled = mkldnn
        attempts: list[tuple[str, dict[str, Any]]] = []
        recognition = (self.config.paddle_rec_model or "").strip()
        if recognition.lower() == "general":
            attempts.append(("general recognition model", dict(detection)))
        else:
            names = [recognition] if recognition else []
            names += [name for name in ("arabic_PP-OCRv5_mobile_rec", "arabic_PP-OCRv3_mobile_rec") if name not in names]
            for model_name in names:
                attempts.append((model_name, {**detection, "text_recognition_model_name": model_name}))
        # Last resort: the language code alone (no model names, so it is honoured).
        for lang in dict.fromkeys([self.config.paddle_lang, "ar", "arabic"]):
            attempts.append((f"lang={lang}", {"lang": lang}))
        errors = []
        for label, options in attempts:
            try:
                return construct_with_fallback(PaddleOCR, options, common), label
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
        gpu = self._gpu()
        key = self._cache_key()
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
        self._prepare_status = (
            True,
            f"PaddleOCR ready (API {self.api_version}, {model_label}, gpu={gpu}, oneDNN={'on' if self.mkldnn_enabled else 'off'})",
        )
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

    def _gpu(self) -> bool:
        if self._use_gpu is None:
            self._use_gpu = resolve_paddle_gpu(self.config.use_gpu)
        return self._use_gpu

    def _cache_key(self) -> tuple[str, bool, str, str]:
        return (self.config.paddle_lang, self._gpu(), self.config.paddle_det_model, self.config.paddle_rec_model)

    def _predict(self, image: np.ndarray) -> list[tuple[tuple[int, int, int, int], str, float]]:
        model = _MODEL_CACHE[self._cache_key()]
        if self.api_version == "3.x":
            return self._parse_v3(model.predict(image))
        return self._parse_v2(model.ocr(image, cls=True))

    def recognize(self, image_bgr: np.ndarray, source_path: Optional[Path] = None) -> OCRResult:
        """Run PaddleOCR and merge its text boxes into lines."""
        start = time.perf_counter()
        result = OCRResult(engine_name=self.name)
        ready, reason = self.prepare()
        if not ready:
            result.error = reason
            return result
        try:
            image = ensure_bgr(image_bgr)
            try:
                boxes = self._predict(image)
            except Exception as exc:
                if not self.mkldnn_enabled or not any(m.lower() in str(exc).lower() for m in _ONEDNN_ERROR_MARKERS):
                    raise
                # oneDNN crashed on this PaddlePaddle build: rebuild without it, once.
                logger.warning("PaddleOCR oneDNN failed (%s); rebuilding with oneDNN off", exc)
                self._mkldnn_failed = True
                self.mkldnn_enabled = False
                _MODEL_CACHE.pop(self._cache_key(), None)
                self._prepare_status = None
                ready, reason = self.prepare()
                if not ready:
                    raise RuntimeError(reason) from exc
                boxes = self._predict(image)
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


class PaddleOCRGeneralEngine(PaddleOCREngine):
    """PaddleOCR with its general (English/Chinese) recognition model.

    Cannot read Arabic, but reads Latin text and some digit layouts better
    than the Arabic model (5 points more totals on 200 English receipts, and
    it found dates the Arabic model missed). Used as an extra opinion after
    the Arabic model, never alone in the default setup.
    """

    name = "paddleocr_general"

    def __init__(self, config: Optional[PipelineConfig] = None) -> None:
        import dataclasses

        base = config or PipelineConfig()
        super().__init__(dataclasses.replace(base, paddle_rec_model="general"))
