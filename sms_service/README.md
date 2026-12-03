# sms_service — HTTP API for the SMS model

Wraps `../sms_model/test_sms.py` in FastAPI. The weights (~1.2 GB) are not in git: on the first
start they are downloaded from https://huggingface.co/mirollawa2l/masroofy-sms into the Hugging Face
cache (`~/.cache/huggingface`) and reused afterwards. Needs `../sms_model` and `../sms_v2` (the code).

```
pip install -r requirements.txt
uvicorn app:app --host 0.0.0.0 --port 8000
```

Already have the weights locally? Skip the download: `SMS_MODEL_DIR=../sms_model uvicorn app:app --port 8000`
(PowerShell: `$env:SMS_MODEL_DIR="../sms_model"; uvicorn app:app --port 8000`).

| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/health` | | `{"status": "ok"}` once the models are loaded |
| POST | `/predict` | `{"text": "تم خصم 250 جنيه ..."}` | the `predict()` dict from `sms_model/README.md` |
| POST | `/predict/batch` | `{"texts": ["...", "..."]}` (max 100) | a list of those dicts |

Interactive docs: http://localhost:8000/docs

The Spring backend calls this service through `POST /api/sms/parse` (see `SmsClient.java`);
set its address with `SMS_URL` (default `http://localhost:8000`).
