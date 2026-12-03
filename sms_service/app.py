"""FastAPI service for the SMS model (AraBERT classifier -> MARBERT extractor).

The weights are not in git: they are downloaded once from the Hugging Face Hub
(mirollawa2l/masroofy-sms) into the local HF cache, then reused on every start.

    uvicorn app:app --host 0.0.0.0 --port 8000

Environment variables (all optional):
    SMS_MODEL_DIR       use this local folder instead of downloading (must hold
                        arabert_classifier/ and marbert_extractor/), e.g. ../sms_model
    SMS_HF_REPO         Hugging Face repo id        (default mirollawa2l/masroofy-sms)
    SMS_HF_REVISION     branch / tag / commit sha   (default main)
    HF_TOKEN            only needed if the repo is made private
"""
import os
import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from huggingface_hub import snapshot_download
from pydantic import BaseModel, Field

HERE = os.path.dirname(os.path.abspath(__file__))
SMS_MODEL_CODE = os.path.abspath(os.path.join(HERE, "..", "sms_model"))  # test_sms.py (uses ../sms_v2)

HF_REPO = os.environ.get("SMS_HF_REPO", "mirollawa2l/masroofy-sms")
HF_REVISION = os.environ.get("SMS_HF_REVISION", "main")

state = {}


def model_dir():
    local = os.environ.get("SMS_MODEL_DIR")
    if local:
        return os.path.abspath(local)
    # download BEFORE importing test_sms: it switches Hugging Face to offline mode on import
    return snapshot_download(
        HF_REPO, revision=HF_REVISION, token=os.environ.get("HF_TOKEN"),
        allow_patterns=["arabert_classifier/*", "marbert_extractor/*"],
    )


@asynccontextmanager
async def lifespan(app):
    root = model_dir()
    sys.path.insert(0, SMS_MODEL_CODE)
    from test_sms import load_models, predict
    state["predict"] = predict
    state["models"] = load_models(os.path.join(root, "arabert_classifier"),
                                  os.path.join(root, "marbert_extractor"))
    yield
    state.clear()


app = FastAPI(title="Masroofy SMS model", lifespan=lifespan)


class SmsIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class SmsBatchIn(BaseModel):
    texts: list[str] = Field(min_length=1, max_length=100)


@app.get("/health")
def health():
    return {"status": "ok" if "models" in state else "loading"}


@app.post("/predict")
def predict_one(body: SmsIn):
    if "models" not in state:
        raise HTTPException(503, "models are still loading")
    return {"sms": body.text, **state["predict"](state["models"], body.text)}


@app.post("/predict/batch")
def predict_batch(body: SmsBatchIn):
    if "models" not in state:
        raise HTTPException(503, "models are still loading")
    return [{"sms": t, **state["predict"](state["models"], t)} for t in body.texts]
