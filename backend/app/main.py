import os
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app import settings
from app.currency import use_currency
from app.database import engine
from app.migrate import run_migrations
from app.routers import accounts, assistant, auth, budgets, business, goals, plaid, reports, transactions

settings.check_production()

# Bring the database schema up to date (Alembic; see app/migrate.py).
# Tests build their own throwaway databases and skip this.
if os.getenv("WEXLO_SKIP_MIGRATIONS") != "1":
    run_migrations(engine)

app = FastAPI(
    title="Wexlo API",
    version="0.1.0",
    # Interactive API docs only in development
    docs_url=None if settings.PRODUCTION else "/docs",
    redoc_url=None,
    openapi_url=None if settings.PRODUCTION else "/openapi.json",
)


class SecurityHeaders(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        response = await call_next(request)
        h = response.headers
        h.setdefault("X-Content-Type-Options", "nosniff")
        h.setdefault("X-Frame-Options", "DENY")
        h.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        h.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if request.url.path.startswith("/api/"):
            h.setdefault("Cache-Control", "no-store")  # financial data never cached
        if settings.PRODUCTION:
            h.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
            h.setdefault("Content-Security-Policy", settings.CSP)
        return response


app.add_middleware(SecurityHeaders)
if settings.ALLOWED_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "Authorization"],
    )

# personal-app routes work in one currency per request (see app/currency.py)
PERSONAL = [Depends(use_currency)]
app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(goals.router, prefix="/api/goals", tags=["goals"], dependencies=PERSONAL)
app.include_router(transactions.router, prefix="/api/transactions", tags=["transactions"], dependencies=PERSONAL)
app.include_router(budgets.router, prefix="/api/budgets", tags=["budgets"], dependencies=PERSONAL)
app.include_router(reports.router, prefix="/api/reports", tags=["reports"], dependencies=PERSONAL)
app.include_router(accounts.router, prefix="/api/accounts", tags=["accounts"], dependencies=PERSONAL)
app.include_router(plaid.router, prefix="/api/plaid", tags=["plaid"])
app.include_router(assistant.router, prefix="/api/assistant", tags=["assistant"], dependencies=PERSONAL)
app.include_router(business.router, prefix="/api/business", tags=["business"])


@app.get("/api/health")
def health():
    return {"status": "ok"}


# ---- the built frontend (production / Docker) ------------------------------
def _dist(p: str) -> Path | None:
    d = Path(p) if p else None
    return d.resolve() if d and (d / "index.html").is_file() else None


personal_dist = _dist(settings.FRONTEND_DIST)
business_dist = _dist(settings.BUSINESS_DIST)
if personal_dist or business_dist:

    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def spa(path: str, request: Request):
        """Wexlo Business on BUSINESS_HOSTS, the personal app on PERSONAL_HOSTS, DEFAULT_APP elsewhere."""
        if path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        host = (request.headers.get("host") or "").split(":")[0].lower()
        if host in settings.BUSINESS_HOSTS:
            want_business = True
        elif host in settings.PERSONAL_HOSTS:
            want_business = False
        else:
            want_business = settings.DEFAULT_APP == "business"
        dist = (business_dist or personal_dist) if want_business else (personal_dist or business_dist)
        file = (dist / path).resolve()
        if path and file.is_file() and file.is_relative_to(dist):
            # hashed assets never change; the service worker must always be fresh
            fresh = file.name in ("sw.js", "manifest.webmanifest")
            return FileResponse(file, headers={"Cache-Control": "no-cache"} if fresh else
                                {"Cache-Control": "public, max-age=31536000, immutable"} if "assets" in file.parts else None)
        return FileResponse(dist / "index.html", headers={"Cache-Control": "no-cache"})  # client-side routes
