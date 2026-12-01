"""Pipeline configuration.

All tunable settings live in one dataclass, ``PipelineConfig``. You can change
them in three ways (later ones win):

1. The defaults written below.
2. Environment variables with the prefix ``RECEIPT_`` (for example
   ``RECEIPT_ENGINE=easyocr`` or ``RECEIPT_TESSERACT_LANGS=eng``).
3. Keyword overrides in code: ``PipelineConfig.from_env(engine="tesseract")``.

List values in environment variables are comma-separated, for example
``RECEIPT_ENGINE_PREFERENCE=easyocr,tesseract,sidecar``.
"""

from __future__ import annotations

import dataclasses
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

# The folder that contains ``receipt_pipeline/``, ``demo.py`` and so on.
# Every default path is built relative to it so the project works no matter
# which folder you start Python from (important on Windows and Colab).
PROJECT_ROOT: Path = Path(__file__).resolve().parents[1]
OUTPUTS_DIR: Path = PROJECT_ROOT / "outputs"

ENV_PREFIX = "RECEIPT_"


def _default_tesseract_cmd() -> Optional[str]:
    """Return the Tesseract binary path from ``TESSERACT_CMD`` if it is set.

    Windows users usually need this because the installer does not always add
    Tesseract to PATH.
    """
    value = os.environ.get("TESSERACT_CMD", "").strip()
    return value or None


@dataclass
class PipelineConfig:
    """Every setting used by the receipt pipeline, with sensible defaults."""

    # ---- OCR engine selection -------------------------------------------
    engine: str = "auto"
    engine_preference: list[str] = field(
        default_factory=lambda: ["tesseract", "easyocr", "paddleocr", "sidecar"]
    )
    # Engines listed here are treated as unavailable (handy for testing the
    # fallback chain on a machine that has Tesseract installed).
    disabled_engines: list[str] = field(default_factory=list)
    tesseract_cmd: Optional[str] = field(default_factory=_default_tesseract_cmd)
    tesseract_langs: str = "ara+eng"
    tesseract_psm: int = 6
    tesseract_alt_psm: int = 4
    ocr_timeout_s: int = 60
    easyocr_langs: list[str] = field(default_factory=lambda: ["ar", "en"])
    paddle_lang: str = "arabic"
    use_gpu: str = "auto"  # "auto", "true" or "false"

    # ---- Image handling ------------------------------------------------
    max_file_mb: float = 15.0
    max_image_side: int = 2000
    min_image_width: int = 1000
    document_min_area_ratio: float = 0.40
    deskew_max_angle: float = 15.0
    denoise_method: str = "bilateral"  # "bilateral", "nlmeans" or "none"

    # ---- Preprocessing variants -----------------------------------------
    try_multiple_variants: bool = True
    # Tried in this order (until one cross-checks or the time budget ends).
    variants: list[str] = field(
        default_factory=lambda: ["gray_clahe", "otsu_binary", "adaptive_binary"]
    )
    max_variants: int = 3
    variant_time_budget_ms: int = 8000
    # Stop trying variants when one scores at least this much AND its amounts
    # cross-check (subtotal + tax = total). See pipeline.score_ocr_result.
    variant_early_stop_score: float = 0.70

    # ---- Parsing ---------------------------------------------------------
    default_currency: str = "EGP"
    date_order: str = "DMY"  # Egypt writes the day first.
    merchant_fuzzy_threshold: float = 0.80
    # ISO date used as "today" when validating dates. None means the real
    # date. Tests set it so results do not depend on the day they run.
    today: Optional[str] = None

    # ---- Review thresholds (field confidence below these => needs review) --
    merchant_review_threshold: float = 0.70
    date_review_threshold: float = 0.70
    total_review_threshold: float = 0.75
    currency_review_threshold: float = 0.60
    category_review_threshold: float = 0.50
    ocr_low_confidence_threshold: float = 0.50

    # ---- Duplicate detection ----------------------------------------------
    check_duplicates: bool = True
    duplicate_db_path: str = "outputs/history.sqlite"
    duplicate_date_window_days: int = 1
    duplicate_amount_tolerance: float = 0.01
    merchant_similarity_threshold: float = 0.85
    image_hash_max_distance: int = 6

    # ------------------------------------------------------------------
    @classmethod
    def from_env(cls, **overrides: Any) -> "PipelineConfig":
        """Build a config from defaults, then ``RECEIPT_*`` env vars, then ``overrides``.

        Unknown override names raise ``ValueError`` so typos are caught early.
        """
        config = cls()
        for item in dataclasses.fields(cls):
            env_name = ENV_PREFIX + item.name.upper()
            if env_name in os.environ:
                raw = os.environ[env_name]
                current = getattr(config, item.name)
                setattr(config, item.name, _coerce(raw, current))
        return config.with_overrides(**overrides)

    def with_overrides(self, **overrides: Any) -> "PipelineConfig":
        """Return a copy of this config with some fields replaced."""
        valid_names = {item.name for item in dataclasses.fields(self)}
        clean: dict[str, Any] = {}
        for name, value in overrides.items():
            if value is None and name not in ("tesseract_cmd", "today"):
                # ``None`` from argparse means "not given": keep the current value.
                continue
            if name not in valid_names:
                raise ValueError(f"Unknown config option: {name!r}")
            clean[name] = value
        return dataclasses.replace(self, **clean)

    def resolved_db_path(self) -> Path:
        """Absolute path of the duplicate-history SQLite file."""
        path = Path(self.duplicate_db_path)
        if not path.is_absolute():
            path = PROJECT_ROOT / path
        return path

    def to_dict(self) -> dict[str, Any]:
        """Plain-dict view (used in evaluation reports)."""
        return dataclasses.asdict(self)


def _coerce(raw: str, current: Any) -> Any:
    """Convert an environment-variable string to the type of the current value.

    We look at the *current value* rather than the type annotation because
    ``from __future__ import annotations`` turns annotations into strings.
    """
    raw = raw.strip()
    if isinstance(current, bool):
        return raw.lower() in ("1", "true", "yes", "on")
    if isinstance(current, int):
        return int(raw)
    if isinstance(current, float):
        return float(raw)
    if isinstance(current, list):
        return [part.strip() for part in raw.split(",") if part.strip()]
    if raw.lower() in ("", "none", "null"):
        return None
    return raw
