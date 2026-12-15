"""Production hardening: unsafe settings refuse to start, headers are set,
and the built frontend is served with client-side routes."""

import importlib

import pytest


def test_production_refuses_unsafe_settings(monkeypatch):
    from app import settings
    monkeypatch.setenv("WEXLO_ENV", "production")
    monkeypatch.setenv("SECRET_KEY", "short")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///x.db")
    monkeypatch.delenv("COOKIE_SECURE", raising=False)
    s = importlib.reload(settings)
    try:
        assert s.COOKIE_SECURE is True  # secure cookies by default in production
        with pytest.raises(RuntimeError) as e:
            s.check_production()
        assert "SECRET_KEY" in str(e.value) and "Postgres" in str(e.value)
        monkeypatch.setenv("SECRET_KEY", "x" * 40)
        monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@db/wexlo")
        s.check_production()  # ok now
    finally:
        monkeypatch.undo()
        importlib.reload(settings)


def test_security_headers(client):
    r = client.get("/api/auth/me")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["cache-control"] == "no-store"


def test_spa_fallback(tmp_path, monkeypatch):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<!doctype html><title>Wexlo</title>")
    (tmp_path / "manifest.webmanifest").write_text("{}")
    monkeypatch.setenv("FRONTEND_DIST", str(tmp_path))
    from app import main, settings
    importlib.reload(settings)
    m = importlib.reload(main)
    from fastapi.testclient import TestClient
    try:
        with TestClient(m.app) as c:
            assert "Wexlo" in c.get("/goals").text  # client-side route
            assert c.get("/manifest.webmanifest").text == "{}"
            assert c.get("/api/nope").status_code == 404
            assert c.get("/../../etc/passwd").status_code in (200, 404) and "root:" not in c.get("/../../etc/passwd").text
    finally:
        monkeypatch.undo()
        importlib.reload(settings)
        importlib.reload(main)
