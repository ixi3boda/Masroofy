"""Shared pytest fixtures. All tests run offline with no OCR engine installed."""

from __future__ import annotations

import datetime as dt
import os
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from receipt_pipeline.config import PipelineConfig  # noqa: E402

# Synthetic receipts are dated 2025-01-01 .. 2026-06-29, so this "today"
# keeps every generated date valid no matter when the tests run.
TEST_TODAY = dt.date(2026, 6, 30)


@pytest.fixture(autouse=True)
def no_cloud_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    """Never call Google from the test suite, even if your shell has API keys set."""
    for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "GOOGLE_VISION_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    # Your own RECEIPT_* settings (e.g. RECEIPT_DISABLED_ENGINES) must not change test results.
    for name in list(os.environ):
        if name.startswith("RECEIPT_"):
            monkeypatch.delenv(name, raising=False)


@pytest.fixture
def today() -> dt.date:
    return TEST_TODAY


@pytest.fixture
def sidecar_config(tmp_path: Path) -> PipelineConfig:
    """Config that uses the offline sidecar engine and a temporary history database."""
    return PipelineConfig(
        engine="sidecar",
        duplicate_db_path=str(tmp_path / "history.sqlite"),
        today=TEST_TODAY.isoformat(),
    )


@pytest.fixture(scope="session")
def demo_receipts(tmp_path_factory: pytest.TempPathFactory):
    """Six synthetic receipts: en/ar/mixed x clean/heavy (English only if no Arabic font)."""
    from synthetic.generator import generate_dataset

    out_dir = tmp_path_factory.mktemp("receipts")
    return generate_dataset(out_dir, 6, seed=7, noise_levels=("clean", "heavy"))


def _engine_available(name: str) -> bool:
    try:
        from receipt_pipeline.ocr.registry import create_engine

        return create_engine(name, PipelineConfig()).is_available()[0]
    except Exception:
        return False


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Skip tests marked requires_<engine> when that engine is not installed."""
    for marker, engine in (("requires_tesseract", "tesseract"), ("requires_easyocr", "easyocr"),
                           ("requires_paddleocr", "paddleocr")):
        if any(marker in item.keywords for item in items) and not _engine_available(engine):
            skip = pytest.mark.skip(reason=f"{engine} is not installed")
            for item in items:
                if marker in item.keywords:
                    item.add_marker(skip)
