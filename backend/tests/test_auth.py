from app import models
from app.security import verify_password

from .conftest import PASSWORD


def test_signup_sets_session_and_hashes_password(anon_client, db_session):
    r = anon_client.post("/api/auth/signup", json={"name": "Omar", "email": "Omar@Example.com", "password": "a-long-password"})
    assert r.status_code == 201, r.text
    assert r.json()["user"]["email"] == "omar@example.com"
    assert "wexlo_session" in r.cookies
    u = db_session.query(models.User).filter_by(email="omar@example.com").one()
    assert u.password_hash != "a-long-password" and u.password_hash.startswith("$2")
    assert verify_password("a-long-password", u.password_hash)
    me = anon_client.get("/api/auth/me")
    assert me.status_code == 200 and me.json()["name"] == "Omar"


def test_signup_validation_and_duplicates(anon_client, user):
    assert anon_client.post("/api/auth/signup", json={"name": "x", "email": "x@y.co", "password": "short"}).status_code == 422
    assert anon_client.post("/api/auth/signup", json={"name": "x", "email": "not-an-email", "password": "long-enough-pw"}).status_code == 422
    dup = anon_client.post("/api/auth/signup", json={"name": "x", "email": "TEST@example.com", "password": "long-enough-pw"})
    assert dup.status_code == 409


def test_login_logout(anon_client, user):
    bad = anon_client.post("/api/auth/login", json={"email": user.email, "password": "wrong-password"})
    assert bad.status_code == 401
    ok = anon_client.post("/api/auth/login", json={"email": user.email.upper(), "password": PASSWORD})
    assert ok.status_code == 200
    assert anon_client.get("/api/auth/me").status_code == 200
    anon_client.post("/api/auth/logout")
    assert anon_client.get("/api/auth/me").status_code == 401


def test_bearer_token_works(anon_client, user):
    token = anon_client.post("/api/auth/login", json={"email": user.email, "password": PASSWORD}).json()["token"]
    anon_client.cookies.clear()
    r = anon_client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200


def test_tampered_token_rejected(anon_client):
    anon_client.cookies.set("wexlo_session", "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.bad")
    assert anon_client.get("/api/auth/me").status_code == 401


def test_lockout_after_repeated_failures(anon_client, user):
    for _ in range(5):
        assert anon_client.post("/api/auth/login", json={"email": user.email, "password": "nope-nope-nope"}).status_code == 401
    r = anon_client.post("/api/auth/login", json={"email": user.email, "password": PASSWORD})
    assert r.status_code == 429


def test_every_data_endpoint_requires_sign_in(anon_client):
    for method, path in [
        ("get", "/api/transactions/"), ("get", "/api/transactions/categories"), ("get", "/api/accounts/"),
        ("get", "/api/budgets/?month=2027-01"), ("get", "/api/reports/monthly?month=2027-01"),
        ("get", "/api/goals/"), ("get", "/api/plaid/status"), ("post", "/api/plaid/sync"),
    ]:
        assert getattr(anon_client, method)(path).status_code == 401, path


def test_users_cannot_see_each_others_data(client, account, anon_client, db_session):
    client.post("/api/transactions/", json={"account_id": account.id, "amount": -42, "date": "2027-01-02", "merchant": "Mine"})
    client.post("/api/budgets/", json={"category": "dining", "month": "2027-01", "limit_amount": 100})
    budget_id = client.get("/api/budgets/?month=2027-01").json()[0]["id"]

    # Sign in as someone else on the same client.
    client.post("/api/auth/logout")
    client.post("/api/auth/signup", json={"name": "Eve", "email": "eve@example.com", "password": "eve-password-1"})
    assert client.get("/api/transactions/").json() == []
    assert client.get("/api/accounts/").json() == []
    assert client.get("/api/budgets/?month=2027-01").json() == []
    assert client.get("/api/reports/monthly?month=2027-01").json()["spent_amount"] == 0
    # Can't write into or edit someone else's things.
    r = client.post("/api/transactions/", json={"account_id": account.id, "amount": -1, "date": "2027-01-02"})
    assert r.status_code == 404
    assert client.patch(f"/api/budgets/{budget_id}", json={"limit_amount": 1}).status_code == 404
