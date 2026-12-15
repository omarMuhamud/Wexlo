import os

from dotenv import load_dotenv

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

load_dotenv()  # read backend/.env (never committed)

# SQLite for local dev; set DATABASE_URL to Postgres in production.
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./finance.db")
# Hosts hand out postgres:// or postgresql:// URLs; use the psycopg 3 driver.
for _prefix in ("postgres://", "postgresql://"):
    if DATABASE_URL.startswith(_prefix):
        DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL[len(_prefix):]
IS_SQLITE = DATABASE_URL.startswith("sqlite")

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if IS_SQLITE else {},
    pool_pre_ping=not IS_SQLITE,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ensure_dev_columns(eng) -> None:
    """create_all() adds new tables but not new columns. Until Alembic takes
    over, add the few columns introduced since M0 so existing local DBs keep working."""
    from sqlalchemy import inspect, text

    added = {"users": {"password_hash": "VARCHAR"}}
    insp = inspect(eng)
    with eng.begin() as conn:
        for table, cols in added.items():
            if not insp.has_table(table):
                continue
            have = {c["name"] for c in insp.get_columns(table)}
            for name, sqltype in cols.items():
                if name not in have:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {sqltype}"))
