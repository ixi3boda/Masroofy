# Voice service (FastAPI + faster-whisper) as a production container.
#
#   docker build -t masroofy-voice .
#   docker run -p 8000:8000 -v voice-data:/data masroofy-voice
#
# The Whisper model is downloaded at BUILD time and baked into the image, so the
# container starts without internet access and the first recording is not slow.
# Change the size with:  docker build --build-arg WHISPER_MODEL=medium .
FROM python:3.12-slim

ARG WHISPER_MODEL=small

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HF_HOME=/models \
    WHISPER_MODEL=${WHISPER_MODEL} \
    ASR_BACKEND=faster_whisper \
    WHISPER_DEVICE=cpu \
    DB_PATH=/data/expenses.db \
    LLM_CACHE_DIR=/data/llm-cache \
    LOG_LEVEL=INFO \
    PORT=8000

WORKDIR /app

COPY requirements.txt requirements-asr.txt requirements-llm.txt ./
RUN pip install -r requirements.txt -r requirements-asr.txt -r requirements-llm.txt

# Download the model once into /models (HF_HOME).
RUN python -c "import os; from faster_whisper import WhisperModel; WhisperModel(os.environ['WHISPER_MODEL'], device='cpu', compute_type='int8')"

COPY voice_expense ./voice_expense
COPY scripts ./scripts

RUN useradd --system --uid 10001 --home /app app \
    && mkdir -p /data \
    && chown -R app:app /data /models
USER app

VOLUME ["/data"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD python -c "import os,urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\",\"8000\")}/health', timeout=4)" || exit 1

# One worker: each worker holds its own copy of the Whisper model in memory.
# PORT is honoured so the image also runs on Render / Railway / Fly / Cloud Run.
CMD ["sh", "-c", "exec uvicorn voice_expense.api:app --host 0.0.0.0 --port ${PORT} --workers 1 --proxy-headers --forwarded-allow-ips='*'"]
