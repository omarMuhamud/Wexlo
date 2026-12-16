"""Runtime settings. Development is the default; set WEXLO_ENV=production on
the host. Production refuses to start with unsafe settings instead of
running insecurely."""

import os

ENV = os.getenv("WEXLO_ENV", "development").lower()
PRODUCTION = ENV == "production"

# Browsers only send the session cookie over HTTPS when this is on.
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "true" if PRODUCTION else "false").lower() == "true"

# Extra origins allowed to call the API with cookies (the Vite dev server in
# development). In production the frontend is served by the API itself, same origin.
ALLOWED_ORIGINS = [o.strip() for o in os.getenv(
    "ALLOWED_ORIGINS", "" if PRODUCTION else "http://localhost:5173,http://localhost:5174").split(",") if o.strip()]

# The Android and iPhone apps (Capacitor) load their pages from these local origins and
# call the hosted API with a bearer token (no cookies), so they are always allowed.
NATIVE_APP_ORIGINS = ["capacitor://localhost", "https://localhost"]
CORS_ORIGINS = list(dict.fromkeys(ALLOWED_ORIGINS + NATIVE_APP_ORIGINS))

# Built frontend to serve (frontend/dist). Set by the Dockerfile.
FRONTEND_DIST = os.getenv("FRONTEND_DIST", "")
# Wexlo Business is its own app (business/dist) on its own address, served by the same API.
BUSINESS_DIST = os.getenv("BUSINESS_DIST", "")
BUSINESS_HOSTS = {h.strip().lower() for h in os.getenv("BUSINESS_HOSTS", "").split(",") if h.strip()}
PERSONAL_HOSTS = {h.strip().lower() for h in os.getenv("PERSONAL_HOSTS", "").split(",") if h.strip()}
# Which app any other host name gets. "business" lets pilot shops use the host's own
# address (e.g. wexlo.onrender.com) before Wexlo has a domain of its own.
DEFAULT_APP = "business" if os.getenv("DEFAULT_APP", "personal").strip().lower() == "business" else "personal"

# Plaid Link and Google Fonts are the only third parties the page loads.
CSP = "; ".join([
    "default-src 'self'",
    "script-src 'self' https://cdn.plaid.com",
    "frame-src https://cdn.plaid.com https://*.plaid.com",
    "connect-src 'self' https://*.plaid.com",
    "img-src 'self' data: https:",
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
    "font-src 'self' data: https://fonts.gstatic.com",
    "manifest-src 'self'",
    "frame-ancestors 'none'",
    "base-uri 'self'",
    "form-action 'self'",
])


def check_production() -> None:
    """Fail fast on a misconfigured production deploy."""
    if not PRODUCTION:
        return
    problems = []
    key = os.getenv("SECRET_KEY", "")
    if len(key) < 32 or key == "change-me-to-a-long-random-string":
        problems.append("SECRET_KEY must be a random string of 32+ characters")
    if not COOKIE_SECURE:
        problems.append("COOKIE_SECURE must be true (the site must use HTTPS)")
    if os.getenv("DATABASE_URL", "sqlite").startswith("sqlite"):
        problems.append("DATABASE_URL must point at Postgres, not SQLite")
    if problems:
        raise RuntimeError("Refusing to start in production: " + "; ".join(problems))
