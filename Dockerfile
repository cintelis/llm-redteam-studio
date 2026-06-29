# ── Stage 1: build the React/Vite frontend ───────────────────────────────────
FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ── Stage 2: runtime — Python + Node, with garak + promptfoo ─────────────────
FROM python:3.11-slim AS app
ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    LRTS_PROMPTFOO_CMD=promptfoo \
    PROMPTFOO_DISABLE_TELEMETRY=1 \
    PROMPTFOO_DISABLE_UPDATE=1 \
    PROMPTFOO_EMAIL=redteam@trilogycare.com.au

WORKDIR /app

# Python deps FIRST (garak pulls torch/transformers — slow). Kept ahead of the
# Node layer so changing Node/promptfoo doesn't invalidate this cache.
COPY backend/requirements.txt backend/requirements.txt
RUN pip install -r backend/requirements.txt

# Node 22 (for promptfoo) + build tooling some garak deps need.
RUN apt-get update && apt-get install -y --no-install-recommends \
        curl ca-certificates gnupg git build-essential \
    && curl -fsSL https://deb.nodesource.com/setup_22.x | bash - \
    && apt-get install -y --no-install-recommends nodejs \
    && npm install -g promptfoo@0.121.17 \
    && promptfoo config set email "$PROMPTFOO_EMAIL" \
    && apt-get purge -y --auto-remove gnupg \
    && rm -rf /var/lib/apt/lists/*

COPY backend/ backend/
COPY --from=web /web/dist frontend/dist

EXPOSE 8000
WORKDIR /app/backend
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
