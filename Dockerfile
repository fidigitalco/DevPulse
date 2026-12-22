# DevPulse: one image that builds the React app and serves it together with the FastAPI backend.
# Build:  docker build -t devpulse .
# Run:    docker run -p 8000:8000 -v devpulse-data:/data devpulse

FROM node:22-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
# Same-origin API: the browser calls /api on the host that served the page.
ENV VITE_API_BASE_URL=
# Telegram support bot username: read from frontend/.env.production; --build-arg VITE_TELEGRAM_BOT_USERNAME=... overrides it.
ARG VITE_TELEGRAM_BOT_USERNAME
RUN npm run build

FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATABASE_URL=sqlite:////data/devpulse.db \
    STATIC_DIR=/app/static \
    SEED_DEMO_DATA=true \
    SECRET_KEY_FILE=/data/secret.key \
    CORS_ORIGINS=
WORKDIR /app
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
COPY backend/migrations ./migrations
COPY backend/alembic.ini ./
COPY --from=web /web/dist ./static
RUN useradd --create-home --uid 10001 devpulse && mkdir -p /data && chown devpulse /data
USER devpulse
VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
