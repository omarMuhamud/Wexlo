"""Migrations build exactly the schema the models describe, and an old
create_all database (from before Alembic) is adopted without losing data."""

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text

from app.database import Base
from app.migrate import run_migrations


def test_fresh_database_matches_models(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'fresh.db'}")
    run_migrations(engine)
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == []
    run_migrations(engine)  # running again is a no-op


def test_legacy_database_is_adopted(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    with engine.begin() as conn:  # an M0-era DB: users without password_hash, no newer tables
        conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR NOT NULL, name VARCHAR NOT NULL, "
                          "currency VARCHAR, created_at DATETIME)"))
        conn.execute(text("INSERT INTO users (email, name) VALUES ('omar@example.com', 'Omar')"))
    run_migrations(engine)
    insp = inspect(engine)
    assert "password_hash" in {c["name"] for c in insp.get_columns("users")}
    assert insp.has_table("chat_messages") and insp.has_table("alembic_version")
    with engine.connect() as conn:
        assert conn.execute(text("SELECT name FROM users")).scalar() == "Omar"
