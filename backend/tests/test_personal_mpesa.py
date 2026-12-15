"""M-Pesa statements in the personal app, and keeping KES and USD apart."""

from datetime import date

from app import currency, models
from app.assistant import intent
from tests.test_mpesa_import import ROWS, _pdf


def upload(client, data, password="482913"):
    return client.post("/api/accounts/mpesa", files={"file": ("statement.pdf", data, "application/pdf")},
                       data={"password": password})


def test_import_makes_a_kes_account(client):
    r = upload(client, _pdf(ROWS, password="482913"))
    assert r.status_code == 201, r.text
    assert (r.json()["imported_count"], r.json()["skipped_count"]) == (6, 1)
    accts = client.get("/api/accounts/").json()
    assert accts == [{"id": accts[0]["id"], "name": "M-Pesa", "type": "mobile_money", "balance": 6733.0,
                      "linked": False, "currency": "KES"}]  # balance straight from the statement
    assert client.get("/api/accounts/currency").json() == {"currency": "KES", "available": ["KES"]}

    tx = {t["description"].split(" (M-Pesa")[0]: t for t in client.get("/api/transactions/?limit=50").json()}
    assert tx["Customer Transfer of Funds Charge"]["category"] == "fees"
    assert tx["Pay Bill to 888880 - KPLC PREPAID Acc. 54321"]["category"] == "utilities"
    assert tx["Funds received from 0722***111 - ABDI MOHAMED"]["category"] == "income"
    assert tx["Merchant Payment to 512345 - NAIVAS WESTLANDS"]["category"] is None  # the user sorts this

    again = upload(client, _pdf(ROWS, password="482913")).json()
    assert (again["imported_count"], again["duplicate_count"]) == (0, 6)

    rep = client.get("/api/reports/monthly", params={"month": "2026-12"}).json()
    assert rep["income_amount"] == 10986.0 and rep["spent_amount"] == 4253.0


def test_wrong_password_is_a_clear_error(client):
    r = upload(client, _pdf(ROWS, password="482913"), password="000000")
    assert r.status_code == 422 and "code" in r.json()["detail"].lower()


def test_currencies_never_mix(client, db_session, user, account):
    db_session.add(models.Transaction(account_id=account.id, amount_cents=-5_000, category="dining",
                                      date=date(2026, 12, 3), description="lunch"))
    db_session.commit()
    upload(client, _pdf(ROWS, password="482913"))  # 6 KES rows beat 1 USD row: KES shows first

    assert client.get("/api/accounts/currency").json() == {"currency": "KES", "available": ["KES", "USD"]}
    kes = client.get("/api/reports/monthly", params={"month": "2026-12"}).json()
    usd = client.get("/api/reports/monthly", params={"month": "2026-12"}, headers={"X-Wexlo-Currency": "USD"}).json()
    assert kes["spent_amount"] == 4253.0 and kes["transaction_count"] == 6
    assert usd["spent_amount"] == 50.0 and usd["transaction_count"] == 1
    assert [a["currency"] for a in client.get("/api/accounts/", headers={"X-Wexlo-Currency": "USD"}).json()] == ["USD"]
    # asking for a currency the user doesn't have falls back to their main one
    assert client.get("/api/accounts/currency", headers={"X-Wexlo-Currency": "EUR"}).json()["currency"] == "KES"


def test_new_user_defaults_to_kes(client):
    assert client.get("/api/accounts/currency").json() == {"currency": "KES", "available": []}


def test_kes_wording_and_amounts():
    token = currency._working.set("KES")
    try:
        assert currency.money(145_000) == "KES 1,450" and currency.money(-1_350) == "-KES 13.50"
        assert currency.money(145_049, whole=True) == "KES 1,450"
    finally:
        currency._working.reset(token)
    assert intent.find_amount("can I afford a phone for KES 9,000") == 9000
    assert intent.find_amount("ksh 2500 a month") == 2500
    assert intent.find_amount("a 12,000 sofa") == 12000
    assert intent.find_amount("invest 3000 shillings a month for 10 years") == 3000
    assert intent.find_amount("what did I spend in 2026") is None
    assert intent.find_amount("save for 10 years") is None
