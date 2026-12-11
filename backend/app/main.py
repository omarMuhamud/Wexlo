from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database import Base, engine
from app.routers import goals

# Create tables on startup (dev only — Alembic migrations take over later)
Base.metadata.create_all(bind=engine)

app = FastAPI(title="Wexlo API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(goals.router, prefix="/api/goals", tags=["goals"])


@app.get("/api/health")
def health():
    return {"status": "ok"}
