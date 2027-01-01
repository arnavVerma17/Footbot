# Prepared-artifact historical demo. Build locally after the documented training pipeline.
FROM python:3.12-slim-trixie

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 \
    FOOTBOT_MODE=demo FOOTBOT_HOST=0.0.0.0 \
    OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MKL_NUM_THREADS=2

RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 footbot

WORKDIR /app
COPY requirements.txt requirements-bootstrap.txt ./
RUN python -m pip install --no-cache-dir --upgrade -r requirements-bootstrap.txt \
    && python -m pip install --no-cache-dir -r requirements.txt \
    && python -m pip check \
    && python -c "import importlib.util; assert importlib.util.find_spec('pytest') is None"

# Packaging tools are build-only. Remove the actual tool code (including
# pip's bundled libraries), not just its vulnerability-scanner metadata.
# This also removes the stdlib's bundled pip bootstrap wheel from runtime.
RUN python -m pip uninstall -y setuptools \
    && python -m pip check \
    && python -m pip uninstall -y pip \
    && python -c "import shutil, sysconfig; from pathlib import Path; shutil.rmtree(Path(sysconfig.get_path('stdlib')) / 'ensurepip')" \
    && python -c "from importlib.util import find_spec; from importlib.metadata import distributions; names={d.metadata.get('Name', '').lower() for d in distributions()}; assert not names.intersection({'pip', 'setuptools', 'pytest'}); assert all(find_spec(name) is None for name in ('pip', 'setuptools', 'pkg_resources', 'ensurepip', 'pytest'))"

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
