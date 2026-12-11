"""Plaid flow with a fake client: no keys or network needed."""

from datetime import date

import pytest

from app import models
from app.crypto import decrypt
from app.plaid_client import get_plaid_client
from app.main import app


class FakePlaid:
    def __init__(self):
        self.sync_calls = 0
        self.pages = [
            {
                "added": [
                    {"transaction_id": "t1", "account_id": "chk", "amount": 12.34, "date": date(2027, 1, 5),
                     "merchant_name": "Starbucks", "name": "STARBUCKS 123",
                     "personal_finance_category": {"primary": "FOOD_AND_DRINK", "detailed": "FOOD_AND_DRINK_COFFEE"}},
                    {"transaction_id": "t2", "account_id": "chk", "amount": -2500.00, "date": date(2027, 1, 1),
                     "merchant_name": None, "name": "ACME PAYROLL",
                     "personal_finance_category": {"primary": "INCOME", "detailed": "INCOME_WAGES"}},
                ],
                "modified": [], "removed": [], "next_cursor": "c1", "has_more": True,
            },
            {
                "added": [
                    {"transaction_id": "t3", "account_id": "card", "amount": 89.10, "date": date(2027, 1, 7),
                     "merchant_name": "Whole Foods", "name": "WHOLE FOODS",
                     "personal_finance_category": {"primary": "FOOD_AND_DRINK", "detailed": "FOOD_AND_DRINK_GROCERIES"}},
                ],
                "modified": [], "removed": [], "next_cursor": "c2", "has_more": False,
            },
        ]

    def link_token_create(self, req):
        return {"link_token": "link-sandbox-abc"}

    def sandbox_public_token_create(self, req):
        return {"public_token": "public-sandbox-xyz"}

    def item_public_token_exchange(self, req):
        assert req.public_token.startswith("public-")
        return {"access_token": "access-sandbox-secret", "item_id": "item-1"}

    def accounts_get(self, req):
        assert req.access_token == "access-sandbox-secret"
        return {"accounts": [
            {"account_id": "chk", "name": "Plaid Checking", "official_name": None, "type": "depository",
             "subtype": "checking", "balances": {"current": 110.0}},
            {"account_id": "card", "name": "Plaid Credit Card", "official_name": None, "type": "credit",
             "subtype": "credit card", "balances": {"current": 410.55}},
        ]}

    def transactions_sync(self, req):
        page = self.pages[min(self.sync_calls, len(self.pages) - 1)] if self.sync_calls < len(self.pages) else \
            {"added": [], "modified": [], "removed": [{"transaction_id": "t1"}], "next_cursor": "c3", "has_more": False}
        self.sync_calls += 1
        return page


@pytest.fixture
def fake(client):
    f = FakePlaid()
    app.dependency_overrides[get_plaid_client] = lambda: f
    yield f
    app.dependency_overrides.pop(get_plaid_client, None)


def test_link_token(client, user, fake):
    r = client.post("/api/plaid/link-token", json={"user_id": user.id})
    assert r.status_code == 200
    assert r.json()["link_token"] == "link-sandbox-abc"


def test_exchange_syncs_accounts_and_transactions(client, user, fake, db_session):
    r = client.post("/api/plaid/exchange", json={"user_id": user.id, "public_token": "public-x", "institution_name": "First Platypus"})
    assert r.status_code == 200, r.text
    assert r.json() == {"items": 1, "accounts": 2, "added": 3, "modified": 0, "removed": 0}

    item = db_session.query(models.PlaidItem).one()
    assert item.access_token_encrypted != "access-sandbox-secret"  # encrypted at rest
    assert decrypt(item.access_token_encrypted) == "access-sandbox-secret"
    assert item.transactions_cursor == "c2"

    accts = {a.plaid_account_id: a for a in db_session.query(models.Account).all()}
    assert accts["chk"].balance_cents == 11000 and accts["chk"].type == "checking"
    assert accts["card"].balance_cents == -41055 and accts["card"].type == "credit"

    txs = {t.plaid_transaction_id: t for t in db_session.query(models.Transaction).all()}
    assert txs["t1"].amount_cents == -1234 and txs["t1"].category == "dining" and txs["t1"].merchant == "Starbucks"
    assert txs["t2"].amount_cents == 250000 and txs["t2"].category == "income" and txs["t2"].merchant == "ACME PAYROLL"
    assert txs["t3"].category == "groceries"

    # Synced data shows up in the M1 endpoints.
    rep = client.get("/api/reports/monthly", params={"user_id": user.id, "month": "2027-01"}).json()
    assert rep["income_amount"] == 2500.0
    assert rep["spent_amount"] == 101.44


def test_resync_uses_cursor_and_applies_removals(client, user, fake, db_session):
    client.post("/api/plaid/exchange", json={"user_id": user.id, "public_token": "public-x"})
    r = client.post("/api/plaid/sync", json={"user_id": user.id})
    assert r.status_code == 200
    assert r.json()["removed"] == 1
    ids = {t.plaid_transaction_id for t in db_session.query(models.Transaction).all()}
    assert ids == {"t2", "t3"}
    status = client.get("/api/plaid/status", params={"user_id": user.id}).json()
    assert status[0]["accounts"] == 2 and status[0]["last_synced_at"]


def test_sandbox_link(client, user, fake):
    r = client.post("/api/plaid/sandbox-link", json={"user_id": user.id})
    assert r.status_code == 200 and r.json()["added"] == 3


def test_missing_keys_is_clear_503(client, user, monkeypatch):
    monkeypatch.delenv("PLAID_CLIENT_ID", raising=False)
    monkeypatch.delenv("PLAID_SECRET", raising=False)
    r = client.post("/api/plaid/link-token", json={"user_id": user.id})
    assert r.status_code == 503
    assert "PLAID_CLIENT_ID" in r.json()["detail"]


def test_production_env_refused(client, user, monkeypatch):
    monkeypatch.setenv("PLAID_CLIENT_ID", "x")
    monkeypatch.setenv("PLAID_SECRET", "y")
    monkeypatch.setenv("PLAID_ENV", "production")
    r = client.post("/api/plaid/link-token", json={"user_id": user.id})
    assert r.status_code == 503


def test_accounts_endpoint_after_link(client, user, fake):
    client.post("/api/plaid/exchange", json={"user_id": user.id, "public_token": "public-x"})
    accts = client.get("/api/accounts/", params={"user_id": user.id}).json()
    assert {a["type"]: a["balance"] for a in accts} == {"checking": 110.0, "credit": -410.55}
    assert all(a["linked"] for a in accts)
