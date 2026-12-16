# Severity Triage System - one image with the API server and the built web app.
#   docker compose up --build          (see docker-compose.yml)

# ---- 1. build the React front end
FROM node:22-slim AS web
WORKDIR /web
COPY app/frontend/package.json app/frontend/package-lock.json* ./
RUN npm ci --no-audit --no-fund || npm install --no-audit --no-fund
COPY app/frontend/ ./
RUN npm run build

# ---- 2. the server
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    TRIAGE_DATA_DIR=/data TRIAGE_ARTIFACTS=/data/artifacts
WORKDIR /app
COPY app/requirements.txt app/requirements.txt
RUN pip install -r app/requirements.txt "psycopg[binary]==3.3.10"
COPY ordtriage/ ordtriage/
COPY results/ results/
COPY app/backend/ app/backend/
COPY --from=web /web/dist app/frontend/dist
COPY docker/entrypoint.sh /entrypoint.sh
RUN rm -f app/backend/triage.db app/backend/.secret_key \
 && chmod +x /entrypoint.sh \
 && useradd --create-home --uid 10001 triage && mkdir -p /data && chown triage /data
USER triage
VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"
ENTRYPOINT ["/entrypoint.sh"]
