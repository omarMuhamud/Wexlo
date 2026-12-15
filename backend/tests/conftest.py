"""Test fixtures: every test gets a fresh in-memory SQLite database and a
signed-in client."""

import os

os.environ["SECRET_KEY"] = "test-secret-key-that-is-long-enough-1234567890"
os.environ["BCRYPT_ROUNDS"] = "4"  # fast hashing in tests only
os.environ["WEXLO_SKIP_MIGRATIONS"] = "1"  # never touch the dev database from tests

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models
from app.database import Base, get_db
from app.main import app


TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")  # e.g. postgresql+psycopg://... to run on Postgres


@pytest.fixture
def db_session():
    if TEST_DATABASE_URL:
        engine = create_engine(TEST_DATABASE_URL)
        Base.metadata.drop_all(bind=engine)
    else:
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()
        if TEST_DATABASE_URL:
            Base.metadata.drop_all(bind=engine)
        engine.dispose()


PASSWORD = "correct horse battery"


@pytest.fixture
def anon_client(db_session):
    """A client with no session."""
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    from app import security
    security._failures.clear()
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def user(db_session):
    from app.security import hash_password

    u = models.User(email="test@example.com", name="Test User", password_hash=hash_password(PASSWORD))
    db_session.add(u)
    db_session.commit()
    db_session.refresh(u)
    return u


@pytest.fixture
def client(anon_client, user):
    """Signed in as `user` (session cookie)."""
    r = anon_client.post("/api/auth/login", json={"email": user.email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return anon_client


@pytest.fixture
def account(db_session, user):
    a = models.Account(user_id=user.id, currency="USD", name="Checking", type="checking", balance_cents=0)
    db_session.add(a)
    db_session.commit()
    db_session.refresh(a)
    return a


@pytest.fixture(autouse=True)
def _usd_display():
    """Most tests were written in dollars: show amounts as $ unless a test asks for KES."""
    from app import currency

    token = currency._working.set("USD")
    yield
    currency._working.reset(token)
