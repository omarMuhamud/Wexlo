# One container: FastAPI serves the API and the built React app (same origin,
# so the session cookie works without CORS).

# ---- build the frontend ----
FROM node:22-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ---- run the API ----
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    WEXLO_ENV=production FRONTEND_DIST=/app/frontend/dist PORT=8000
WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY --from=web /web/dist /app/frontend/dist
RUN useradd --create-home wexlo && chown -R wexlo /app
USER wexlo
EXPOSE 8000
# Migrations run at startup (app/migrate.py). One worker: the login lockout
# counter lives in memory, which is fine for a single instance.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
