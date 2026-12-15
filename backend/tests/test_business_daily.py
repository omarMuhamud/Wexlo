"""B2 daily advisor: statement balances, 30-day forecast, safe-to-take, restock fund, pay and advances."""

from datetime import date, timedelta

import pytest

from app import models
from app.business import ledger
from tests.test_business_audit import _book
from tests.test_mpesa_import import ROWS, _pdf


@pytest.fixture
def shop(client, db_session):
    """56 days to Nov 30: sales KES 10,000 a day, KES 28,000 transport, KES 140,000 stock, rent KES 30,000 on the 1st."""
    biz_id = client.post("/api/business", json={"name": "Duka la Juma"}).json()["id"]
    d = date(2026, 10, 6)
    while d <= date(2026, 11, 30):
        _book(db_session, biz_id, d, "4000", 1_000_000, "Funds received from 0722***111 - WALK IN")
        d += timedelta(days=1)
    _book(db_session, biz_id, date(2026, 10, 20), "6200", -2_800_000, "Customer Transfer to 0711***222 BODA JOE")
    _book(db_session, biz_id, date(2026, 10, 10), "5000", -7_000_000, "Merchant Payment to 512345 - JUMA WHOLESALE")
    _book(db_session, biz_id, date(2026, 11, 10), "5000", -7_000_000, "Merchant Payment to 512345 - JUMA WHOLESALE")
    _book(db_session, biz_id, date(2026, 11, 1), "6000", -3_000_000, "Pay Bill to 400200 - LANDLORD")
    db_session.add(models.StatementImport(user_id=1, business_id=biz_id, provider="mpesa", format="pdf", file_hash="x",
                                          period_start=date(2026, 10, 6), period_end=date(2026, 11, 30),
                                          opening_balance_cents=0, closing_balance_cents=5_000_000))
    db_session.commit()
    return biz_id


def test_statement_balances_are_kept(client, db_session):
    biz = client.post("/api/business", json={"name": "B"}).json()["id"]
    files = {"file": ("s.pdf", _pdf(ROWS, password="482913"), "application/pdf")}
    assert client.post(f"/api/business/{biz}/imports", files=files, data={"password": "482913"}).status_code == 201
    imp = db_session.query(models.StatementImport).filter_by(business_id=biz).one()
    # before the first row (ACME pays 5,986 into an empty wallet) and after the last (Naivas)
    assert (imp.opening_balance_cents, imp.closing_balance_cents) == (0, 673_300)


def test_forecast_safe_to_take_and_restock(client, shop):
    r = client.get(f"/api/business/{shop}/today")
    assert r.status_code == 200, r.text
    t = r.json()
    assert t["cash_cents"] == 5_000_000 and t["as_of"] == "2026-11-30"
    day1 = t["forecast"][0]  # Dec 1: +10,000 sales, -500 running, -2,500 stock, -30,000 rent
    assert day1 == {"date": "2026-12-01", "balance_cents": 2_700_000, "in_cents": 1_000_000, "out_cents": 3_300_000}
    assert (t["low_cents"], t["low_date"]) == (2_700_000, "2026-12-01")
    assert {"date": "2026-12-20", "name": "Turnover tax", "cents": 450_000} in t["bills"]  # 1.5% of KES 300,000
    assert t["buffer_cents"] == 350_000 and t["safe_to_take_cents"] == 2_350_000
    assert t["restock_cents"] == 3_500_000
    assert t["math"]["safe"][2] == "Safe to take = KES 27,000 - KES 3,500 = KES 23,500"
    # 30 days: +7,000 a day, minus rent and tax
    assert t["end_cents"] == 5_000_000 + 30 * 700_000 - 3_000_000 - 450_000


def test_nothing_safe_when_cash_runs_low(client, shop, db_session):
    imp = db_session.query(models.StatementImport).filter_by(business_id=shop).one()
    imp.closing_balance_cents = 1_000_000  # KES 10,000: rent day takes it below zero
    db_session.commit()
    t = client.get(f"/api/business/{shop}/today").json()
    assert t["low_cents"] == -1_300_000 and t["safe_to_take_cents"] == 0


def test_too_little_history(client):
    biz = client.post("/api/business", json={"name": "New"}).json()["id"]
    assert client.get(f"/api/business/{biz}/today").json()["has_data"] is False


def test_salary_advance_then_salary(client, shop, db_session):
    s = client.post(f"/api/business/{shop}/staff", json={"name": "Wanjiru", "pay": 15000, "pay_day": 30}).json()
    adv = client.post(f"/api/business/{shop}/staff/{s['id']}/pay",
                      json={"kind": "advance", "amount": 3000, "date": "2026-12-10", "method": "cash"})
    assert adv.status_code == 201, adv.text
    assert client.get(f"/api/business/{shop}/staff").json()[0]["advances_owed"] == 3000.0

    too_much = client.post(f"/api/business/{shop}/staff/{s['id']}/pay",
                           json={"kind": "salary", "amount": 15000, "date": "2026-12-30", "deduct_advance": 5000})
    assert too_much.status_code == 422

    sal = client.post(f"/api/business/{shop}/staff/{s['id']}/pay",
                      json={"kind": "salary", "amount": 15000, "date": "2026-12-30", "method": "mpesa"}).json()
    assert (sal["advance_deducted"], sal["paid_out"]) == (3000.0, 12000.0)
    staff = client.get(f"/api/business/{shop}/staff").json()[0]
    assert staff["advances_owed"] == 0.0 and staff["last_paid"] == "2026-12-30"
    bal = ledger.balances(db_session, shop, start=date(2026, 12, 1))
    assert bal["6100"] == 1_500_000 and bal.get("1150", 0) == 0 and bal["1000"] == -300_000 and bal["1010"] == -1_200_000

    # the forecast now pays her on the 30th instead of guessing wages
    t = client.get(f"/api/business/{shop}/today").json()
    assert {"date": "2026-12-30", "name": "Wages", "cents": 1_500_000} in t["bills"]


def test_salary_already_in_a_statement(client, shop, db_session):
    s = client.post(f"/api/business/{shop}/staff", json={"name": "Otieno", "pay": 12000}).json()
    client.post(f"/api/business/{shop}/staff/{s['id']}/pay", json={"kind": "advance", "amount": 2000, "date": "2026-11-15"})
    _book(db_session, shop, date(2026, 11, 30), "6900", -1_000_000, "Customer Transfer to 0733***444 OTIENO")
    db_session.commit()
    entry = db_session.query(models.JournalEntry).filter(models.JournalEntry.memo.contains("OTIENO"), models.JournalEntry.source == "statement").one()

    wrong = client.post(f"/api/business/{shop}/staff/{s['id']}/pay", json={
        "kind": "salary", "amount": 12000, "date": "2026-11-30", "method": "statement", "statement_entry_id": entry.id,
        "deduct_advance": 0})
    assert wrong.status_code == 422  # the M-Pesa payment was 10,000, not 12,000
    ok = client.post(f"/api/business/{shop}/staff/{s['id']}/pay", json={
        "kind": "salary", "amount": 12000, "date": "2026-11-30", "method": "statement", "statement_entry_id": entry.id})
    assert ok.status_code == 201, ok.text
    db_session.expire_all()
    a = ledger.accounts_by_code(db_session, shop)
    lines = {(ln.account_id, ln.debit_cents, ln.credit_cents) for ln in db_session.get(models.JournalEntry, entry.id).lines}
    assert lines == {(a["6100"].id, 1_200_000, 0), (a["1150"].id, 0, 200_000), (a["1010"].id, 0, 1_000_000)}
    again = client.post(f"/api/business/{shop}/staff/{s['id']}/pay", json={
        "kind": "salary", "amount": 10000, "date": "2026-11-30", "method": "statement", "statement_entry_id": entry.id,
        "deduct_advance": 0})
    assert again.status_code == 422  # never counted twice


def test_till_cash_adds_to_cash_now(client, shop):
    client.post(f"/api/business/{shop}/cashups", json={"date": "2026-11-30", "counted": 8000})
    t = client.get(f"/api/business/{shop}/today").json()
    assert (t["mpesa_cents"], t["till_cents"], t["cash_cents"]) == (5_000_000, 800_000, 5_800_000)
    assert t["math"]["cash"][-1] == "Total = KES 58,000"
