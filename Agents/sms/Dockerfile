# SMS model service (FastAPI + scikit-learn) as a container.
#
#   docker build -t masroofy-sms-model .
#   docker run -p 8001:8000 masroofy-sms-model          # Swagger UI: http://localhost:8001/docs
#
# The model is loaded ONCE when the container starts and stays in memory for every request.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    SMS_MODEL_PATH=/app/sms_txn_model.joblib \
    LOG_LEVEL=INFO \
    PORT=8000

WORKDIR /app

COPY requirements.txt ./
RUN pip install -r requirements.txt

COPY sms_model.py sms_txn_model.joblib ./
COPY sms_service ./sms_service

# Build-time check: the image is only produced if the model loads with these library versions and reads a sample.
RUN python -c "from sms_service.model_store import ModelStore; s = ModelStore(); s.load(); \
p = s.predict('CIB: Purchase of EGP 100.00 at CARREFOUR using card **1234 on 25 Sep 2026 07:58'); \
assert p['is_transaction'] and p['amount'] == 100.0, p; print('model check ok:', p['type'], p['amount'])"

RUN useradd --system --uid 10001 --home /app app
USER app

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=5 \
    CMD python -c "import os,urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\",\"8000\")}/health', timeout=4)" || exit 1

# ONE worker = the model is loaded once and held once in memory (each extra worker would load its own copy).
CMD ["sh", "-c", "exec uvicorn sms_service.api:app --host 0.0.0.0 --port ${PORT} --workers 1"]
