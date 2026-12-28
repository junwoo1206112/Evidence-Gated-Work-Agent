FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    EGWA_DB_PATH=/app/data/evidence_gated.db \
    EGWA_REPO_ROOT=/app

WORKDIR /app

# Install the app package exactly once into site-packages from a throwaway
# source copy. The runtime image must not carry a second, shadowing copy of
# the package; repo-relative resources are addressed via EGWA_REPO_ROOT.
COPY pyproject.toml README.md /tmp/src/
COPY app /tmp/src/app
RUN pip install /tmp/src \
    && rm -rf /tmp/src

# Only the files the app actually reads at runtime: the corpus, the served
# verification record, and the fixed-evaluation artifacts behind /evaluation.
COPY data/public_corpus ./data/public_corpus
COPY docs/verification.md docs/retrieval-ablation.md ./docs/
COPY evals/results.json ./evals/

RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /app/data \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"

CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
