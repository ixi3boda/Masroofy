"""Logging helpers and a tiny timer used to measure each pipeline stage."""

from __future__ import annotations

import logging
import os
import time
from types import TracebackType
from typing import Optional

_CONFIGURED = False


def get_logger(name: str = "receipt_pipeline") -> logging.Logger:
    """Return a logger with one consistent format.

    The level comes from ``RECEIPT_LOG_LEVEL`` (default ``WARNING`` so the demo
    output stays readable). Set ``RECEIPT_LOG_LEVEL=DEBUG`` to see every step.
    """
    global _CONFIGURED
    root = logging.getLogger("receipt_pipeline")
    if not _CONFIGURED:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("[%(levelname)s] %(name)s: %(message)s"))
        root.addHandler(handler)
        level_name = os.environ.get("RECEIPT_LOG_LEVEL", "WARNING").upper()
        root.setLevel(getattr(logging, level_name, logging.WARNING))
        # Do not pass messages to the root logger too, otherwise they print twice.
        root.propagate = False
        _CONFIGURED = True
    if name == "receipt_pipeline" or name.startswith("receipt_pipeline."):
        return logging.getLogger(name)
    return logging.getLogger(f"receipt_pipeline.{name}")


class Timer:
    """Context manager that measures elapsed wall-clock time in milliseconds.

    Example::

        with Timer() as t:
            do_work()
        print(t.ms)
    """

    def __init__(self) -> None:
        self._start: float = 0.0
        self.ms: float = 0.0

    def __enter__(self) -> "Timer":
        self._start = time.perf_counter()
        return self

    def __exit__(
        self,
        exc_type: Optional[type[BaseException]],
        exc: Optional[BaseException],
        tb: Optional[TracebackType],
    ) -> None:
        # We record the time even if the block raised, so failed stages still
        # show how long they took. Returning None lets the exception continue.
        self.ms = (time.perf_counter() - self._start) * 1000.0

    def elapsed_ms(self) -> float:
        """Milliseconds since the timer started (usable inside the ``with`` block)."""
        return (time.perf_counter() - self._start) * 1000.0
