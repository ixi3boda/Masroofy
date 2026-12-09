# Voice service (FastAPI) as a production container.
#
#   docker build -t masroofy-voice .
#   docker run -p 8000:8000 -v voice-data:/data masroofy-voice
#
# Speech-to-text runs on the phone (its own speech recognizer); this service only
# turns the text into fields, so the image has no speech model.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DB_PATH=/data/expenses.db \
    LLM_CACHE_DIR=/data/llm-cache \
    LOG_LEVEL=INFO \
    PORT=8000

WORKDIR /app

COPY requirements.txt requirements-llm.txt ./
RUN pip install -r requirements.txt -r requirements-llm.txt

COPY voice_expense ./voice_expense
COPY scripts ./scripts

RUN useradd --system --uid 10001 --home /app app \
    && mkdir -p /data \
    && chown -R app:app /data
USER app

VOLUME ["/data"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import os,urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\",\"8000\")}/health', timeout=4)" || exit 1

# PORT is honoured so the image also runs on Render / Railway / Fly / Cloud Run.
CMD ["sh", "-c", "exec uvicorn voice_expense.api:app --host 0.0.0.0 --port ${PORT} --workers 1 --proxy-headers --forwarded-allow-ips='*'"]
