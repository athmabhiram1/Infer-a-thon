FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

# Secrets are never copied: SIE_API_KEY arrives at runtime via env_file/environment.
COPY rules.yaml ./
COPY policies/ ./policies/
COPY src/ ./src/
COPY scripts/ ./scripts/
COPY freezer/ ./freezer/
COPY evals/ ./evals/
COPY eval/ ./eval/
COPY fixtures/ ./fixtures/
COPY ui/ ./ui/

# Non-root user; runtime-writable dirs (bind-mounted by compose).
RUN useradd --create-home --uid 10001 baton \
    && mkdir -p /app/ledger /app/evidence /app/logs \
    && chown -R baton:baton /app
USER baton

EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=5s --start-period=20s --retries=6 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/healthz',timeout=4).status==200 else 1)"
CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--timeout-keep-alive", "75"]