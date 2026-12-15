"""Run Alembic migrations at startup so the schema always matches the code.

Databases made before Alembic (created by create_all, like the SQLite file on
Omar's Mac) have tables but no alembic_version row. Those get their missing
columns and tables added the old way once, are stamped at the baseline, and
from then on change only through migrations in migrations/versions/.
"""

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect
from sqlalchemy.engine import Engine

BACKEND = Path(__file__).resolve().parent.parent
BASELINE = "307ab6732119"
# Tables that existed at the baseline. A pre-Alembic database gets only these
# from create_all; everything newer comes from the migrations after it.
BASELINE_TABLES = ("users", "accounts", "transactions", "goals", "budgets", "investment_holdings",
                   "plaid_items", "goal_contributions", "chat_messages")


def _config(connection) -> Config:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "migrations"))
    cfg.attributes["connection"] = connection
    cfg.attributes["configure_logging"] = False
    return cfg


def run_migrations(engine: Engine) -> None:
    from app.database import Base, ensure_dev_columns
    from app import models  # noqa: F401

    insp = inspect(engine)
    legacy = insp.has_table("users") and not insp.has_table("alembic_version")
    if legacy:
        ensure_dev_columns(engine)
        Base.metadata.create_all(bind=engine, tables=[Base.metadata.tables[t] for t in BASELINE_TABLES])
        with engine.begin() as conn:
            command.stamp(_config(conn), BASELINE)
    with engine.begin() as conn:
        command.upgrade(_config(conn), "head")
