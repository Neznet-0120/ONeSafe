# ONeSafe: API + static frontend in one image; the Telegram bot runs from the same image (`python -m bot`).
# Build context is the repo root:  docker build -f backend/Dockerfile .
FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DB_PATH=/data/onesafe.db \
    BOT_STATE_PATH=/data/bot_state.json \
    FRONTEND_DIR=/frontend \
    PITCH_DIR=/pitch

WORKDIR /app
COPY backend/requirements.txt .
RUN pip install -r requirements.txt

COPY backend/ /app/
COPY frontend/ /frontend/
COPY presentation/ /pitch/
RUN useradd --system --uid 10001 --home /app onesafe && mkdir -p /data && chown onesafe /data
USER onesafe

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import json,urllib.request,sys; sys.exit(0 if json.load(urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4))['db'] else 1)"
# One worker on purpose: one shared SQLite connection and an in-memory rate limiter.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-server-header"]
