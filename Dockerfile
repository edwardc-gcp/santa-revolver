FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080 \
    SANTA_DB_PATH=/app/data/santa_revolver.db \
    SANTA_EXPORT_DIR=/app/data/exports

WORKDIR /app

RUN groupadd --system appuser && useradd --system --gid appuser --home /app appuser

COPY pyproject.toml README.md ./
COPY app ./app

RUN pip install --no-cache-dir . \
    && mkdir -p /app/data/exports \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8080

CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
