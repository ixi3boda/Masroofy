# Receipt scanner API (PaddleOCR + Tesseract) - CPU image.
# For a GPU image: start FROM an NVIDIA CUDA 12.6 runtime image with Python, replace
# "paddlepaddle" in requirements-ocr.txt by paddlepaddle-gpu (README "Run on a GPU"),
# and run with: docker run --gpus all ...
#
#   docker build -t masroofy-receipts .
#   docker run -p 8000:8000 -v receipts-data:/app/outputs masroofy-receipts
#   curl http://localhost:8000/health
#
# Note: written for deployment, but not built in our test environment
# (no Docker there). The same steps were tested on Colab/Ubuntu by hand.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    # PaddleOCR keeps downloaded models here; mount a volume to keep them between restarts.
    PADDLE_PDX_CACHE_HOME=/app/outputs/paddle_models

# Tesseract with Arabic + the shared libraries OpenCV/Paddle need.
RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-ara tesseract-ocr-eng libgomp1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements-core.txt requirements-ocr.txt requirements-api.txt ./
RUN pip install -r requirements-core.txt -r requirements-ocr.txt -r requirements-api.txt

COPY . .

# Download the PaddleOCR models at build time so the first request is fast.
RUN python -c "from receipt_pipeline import ReceiptPipeline, PipelineConfig; print(ReceiptPipeline(PipelineConfig.from_env(check_duplicates=False)).warm_up())" || true

EXPOSE 8000
# One worker: each worker loads its own OCR models (~1 GB RAM). Scale with containers.
CMD ["uvicorn", "receipt_pipeline.api:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
