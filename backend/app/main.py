from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database import Base, engine, ensure_dev_columns
from app.routers import accounts, assistant, auth, budgets, goals, plaid, reports, transactions

# Create tables on startup (dev only — Alembic migrations take over later)
Base.metadata.create_all(bind=engine)
ensure_dev_columns(engine)

app = FastAPI(title="Wexlo API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(goals.router, prefix="/api/goals", tags=["goals"])
app.include_router(transactions.router, prefix="/api/transactions", tags=["transactions"])
app.include_router(budgets.router, prefix="/api/budgets", tags=["budgets"])
app.include_router(reports.router, prefix="/api/reports", tags=["reports"])
app.include_router(accounts.router, prefix="/api/accounts", tags=["accounts"])
app.include_router(plaid.router, prefix="/api/plaid", tags=["plaid"])
app.include_router(assistant.router, prefix="/api/assistant", tags=["assistant"])


@app.get("/api/health")
def health():
    return {"status": "ok"}
