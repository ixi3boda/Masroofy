"""Holds the one SmsTxnModel of this process.

The model is loaded exactly once (at service startup) and then shared by every request. Loading is guarded by a
lock, so even concurrent callers never load it twice. `load_count` exists so tests and /health can prove it.
"""
import datetime as dt
import os
import threading
from pathlib import Path

import sms_model  # noqa: F401  the pickle refers to "sms_model.SmsTxnModel"; the module must be importable by that name
from sms_model import SmsTxnModel

DEFAULT_MODEL_PATH = Path(__file__).resolve().parent.parent / "sms_txn_model.joblib"


class ModelStore:
    def __init__(self, path=None):
        self.path = Path(path or os.environ.get("SMS_MODEL_PATH") or DEFAULT_MODEL_PATH)
        self._model = None
        self._lock = threading.Lock()
        self.load_count = 0
        self.loaded_at = None

    @property
    def loaded(self) -> bool:
        return self._model is not None

    def load(self) -> SmsTxnModel:
        """Load the model if it is not loaded yet; later calls return the same object."""
        if self._model is None:
            with self._lock:
                if self._model is None:
                    if not self.path.is_file():
                        raise FileNotFoundError(f"SMS model file not found: {self.path}")
                    self._model = SmsTxnModel.load(str(self.path))
                    self.load_count += 1
                    self.loaded_at = dt.datetime.now(dt.timezone.utc)
        return self._model

    def predict(self, sms: str) -> dict:
        if self._model is None:
            raise RuntimeError("The SMS model is not loaded yet")
        return self._model.predict(sms)
