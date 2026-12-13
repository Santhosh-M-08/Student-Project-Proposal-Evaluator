FROM python:3.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
RUN groupadd --gid 10001 evaluator \
    && useradd --uid 10001 --gid 10001 --create-home evaluator \
    && mkdir -p /app/database /app/logs /app/chroma_db \
    && chown evaluator:evaluator /app/database /app/logs /app/chroma_db

COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt

COPY --chown=evaluator:evaluator . .
USER evaluator
