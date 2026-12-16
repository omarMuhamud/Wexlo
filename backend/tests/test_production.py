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


def test_business_app_served_on_its_own_host(tmp_path, monkeypatch):
    personal, biz = tmp_path / "personal", tmp_path / "business"
    for d, title in ((personal, "Wexlo"), (biz, "Wexlo Business")):
        (d / "assets").mkdir(parents=True)
        (d / "index.html").write_text(f"<!doctype html><title>{title}</title>")
        (d / "assets" / "app.js").write_text(f"// {title}")
    monkeypatch.setenv("FRONTEND_DIST", str(personal))
    monkeypatch.setenv("BUSINESS_DIST", str(biz))
    monkeypatch.setenv("BUSINESS_HOSTS", "business.wexlo.test")
    from app import main, settings
    importlib.reload(settings)
    m = importlib.reload(main)
    from fastapi.testclient import TestClient
    try:
        with TestClient(m.app) as c:
            assert "<title>Wexlo</title>" in c.get("/").text
            assert "Wexlo Business" in c.get("/sort", headers={"host": "business.wexlo.test"}).text
            assert c.get("/assets/app.js", headers={"host": "business.wexlo.test:443"}).text == "// Wexlo Business"
            assert c.get("/assets/app.js").text == "// Wexlo"
    finally:
        monkeypatch.undo()
        importlib.reload(settings)
        importlib.reload(main)


def test_default_app_business_for_pilot_host(tmp_path, monkeypatch):
    personal, biz = tmp_path / "personal", tmp_path / "business"
    for d, title in ((personal, "Wexlo"), (biz, "Wexlo Business")):
        (d / "assets").mkdir(parents=True)
        (d / "index.html").write_text(f"<!doctype html><title>{title}</title>")
        (d / "sw.js").write_text("// sw")
    monkeypatch.setenv("FRONTEND_DIST", str(personal))
    monkeypatch.setenv("BUSINESS_DIST", str(biz))
    monkeypatch.setenv("DEFAULT_APP", "business")
    monkeypatch.setenv("PERSONAL_HOSTS", "app.wexlo.test")
    from app import main, settings
    importlib.reload(settings)
    m = importlib.reload(main)
    from fastapi.testclient import TestClient
    try:
        with TestClient(m.app) as c:
            r = c.get("/sell", headers={"host": "wexlo.onrender.com"})
            assert "Wexlo Business" in r.text and r.headers["cache-control"] == "no-cache"
            assert "<title>Wexlo</title>" in c.get("/", headers={"host": "app.wexlo.test"}).text
            assert c.get("/sw.js", headers={"host": "wexlo.onrender.com"}).headers["cache-control"] == "no-cache"
    finally:
        monkeypatch.undo()
        importlib.reload(settings)
        importlib.reload(main)


def test_phone_app_calls_api_with_token(client):
    """The Capacitor apps send a bearer token from capacitor://localhost (iPhone) or https://localhost (Android)."""
    r = client.post("/api/auth/signup", json={"name": "Amina", "email": "amina@example.com", "password": "pilot-pass-123456"})
    token = r.json()["token"]
    client.cookies.clear()
    for origin in ("capacitor://localhost", "https://localhost"):
        pre = client.options("/api/business", headers={"Origin": origin, "Access-Control-Request-Method": "POST",
                                                        "Access-Control-Request-Headers": "authorization,content-type"})
        assert pre.status_code == 200 and pre.headers["access-control-allow-origin"] == origin
        r = client.get("/api/auth/me", headers={"Origin": origin, "Authorization": f"Bearer {token}"})
        assert r.status_code == 200 and r.json()["name"] == "Amina"
    assert client.options("/api/business", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"}).status_code == 400
