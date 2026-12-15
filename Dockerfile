# One container: FastAPI serves the API and both built React apps (same origin,
# so the session cookie works without CORS). Wexlo Business is served on the
# host names in BUSINESS_HOSTS (e.g. business.example.com); everything else
# gets the personal app.

# ---- build the frontend ----
FROM node:22-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ---- build Wexlo Business (its own app, same API) ----
FROM node:22-alpine AS biz
WORKDIR /biz
COPY business/package.json business/package-lock.json ./
RUN npm ci
COPY business/ ./
RUN npm run build

# ---- run the API ----
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    WEXLO_ENV=production FRONTEND_DIST=/app/frontend/dist BUSINESS_DIST=/app/business/dist PORT=8000
WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY --from=web /web/dist /app/frontend/dist
COPY --from=biz /biz/dist /app/business/dist
RUN useradd --create-home wexlo && chown -R wexlo /app
USER wexlo
EXPOSE 8000
# Migrations run at startup (app/migrate.py). One worker: the login lockout
# counter lives in memory, which is fine for a single instance.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
