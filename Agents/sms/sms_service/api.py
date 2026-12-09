"""FastAPI service for the SMS transaction model.

The model is loaded ONCE, when the service starts (lifespan below), and kept in memory for every request. Run it with
a single worker (see Dockerfile): each worker process would hold its own copy.

    uvicorn sms_service.api:app --port 8000          # Swagger UI at /docs
"""
import logging
import os
from contextlib import asynccontextmanager

import sklearn
from fastapi import FastAPI, HTTPException

from .model_store import ModelStore
from .schemas import SmsParseRequest, SmsParseResult

logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"),
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("sms_service")

store = ModelStore()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Fail fast: if the model cannot be loaded the service does not start (and /health never reports ok).
    store.load()
    log.info("SMS model loaded once from %s (scikit-learn %s)", store.path.name, sklearn.__version__)
    yield


app = FastAPI(title="Masroofy SMS model", version="3.0.0", lifespan=lifespan,
              description="Detects bank/wallet transaction SMS (Arabic, English, mixed) and extracts their fields.")


@app.get("/health")
def health():
    return {"status": "ok" if store.loaded else "loading", "model_loaded": store.loaded,
            "model_loads": store.load_count, "loaded_at": store.loaded_at.isoformat() if store.loaded_at else None,
            "model_file": store.path.name, "sklearn_version": sklearn.__version__}


@app.post("/v1/sms/parse", response_model=SmsParseResult)
def parse(request: SmsParseRequest) -> SmsParseResult:
    try:
        prediction = store.predict(request.sms)
    except Exception:  # never leak a stack trace or the SMS text to the caller
        log.exception("Prediction failed")
        raise HTTPException(status_code=500, detail="The SMS model could not read this message")
    return SmsParseResult.from_prediction(prediction)
