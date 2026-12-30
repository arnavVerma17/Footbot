# Prepared-artifact historical demo. Build locally after the documented training pipeline.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 \
    FOOTBOT_MODE=demo FOOTBOT_HOST=0.0.0.0 \
    OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MKL_NUM_THREADS=2

RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 footbot

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# The context allowlist excludes secrets, private caches, training inputs, and local environments.
COPY --chown=footbot:footbot app.py config.yaml ./
COPY --chown=footbot:footbot src/ ./src/
COPY --chown=footbot:footbot web/ ./web/
COPY --chown=footbot:footbot data/processed/ ./data/processed/
COPY --chown=footbot:footbot data/ucl/raw/ ./data/ucl/raw/
COPY --chown=footbot:footbot models/ ./models/

USER footbot
RUN python -m src.release_check
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD python -c "import os; from urllib.request import urlopen; port=int(os.environ.get('FOOTBOT_PORT',os.environ.get('PORT','8000'))); urlopen(f'http://127.0.0.1:{port}/readyz', timeout=4).close()"
CMD ["python", "app.py"]
