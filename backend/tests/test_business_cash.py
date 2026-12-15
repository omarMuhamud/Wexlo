"""Daily cash-up and the cash-leak check (till vs books)."""

from datetime import date

import pytest

from app.business import ledger
from tests.test_business_audit import _book


@pytest.fixture
def biz(client):
    return client.post("/api/business", json={"name": "Mama Mboga"}).json()["id"]


def cashup(client, biz, day, **kw):
    body = {"date": day, "cash_sales": 0, "paid_out": [], "deposited_to_bank": 0, "counted": 0, **kw}
    return client.post(f"/api/business/{biz}/cashups", json=body)


def test_till_checked_against_the_books(client, biz, db_session):
    first = cashup(client, biz, "2026-12-01", counted=2000)  # opening float
    assert first.status_code == 201, first.text
    assert first.json()["gap_cents"] is None

    # Dec 2: 12,000 cash sales, 300 boda + 1,500 stock in cash, 5,000 to the bank, counted 7,200
    r = cashup(client, biz, "2026-12-02", cash_sales=12000, deposited_to_bank=5000, counted=7200,
               paid_out=[{"amount": 300, "account_code": "6200", "note": "boda"}, {"amount": 1500, "account_code": "5000"}]).json()
    assert r["expected_cents"] == 720_000 and r["gap_cents"] == 0 and r["level"] == "good"
    assert (r["cash_sales_cents"], r["cash_spent_cents"], r["deposited_cents"]) == (1_200_000, 180_000, 500_000)

    # Dec 3: an M-Pesa withdrawal to cash (from a statement) counts as cash in; 1,000 missing
    _book(db_session, biz, date(2026, 12, 3), "1000", -400_000, "Customer Withdrawal At Agent Till 33445")
    db_session.commit()
    r = cashup(client, biz, "2026-12-03", cash_sales=8000, counted=18200).json()
    assert r["expected_cents"] == 720_000 + 800_000 + 400_000 and r["gap_cents"] == -100_000 and r["level"] == "watch"
    assert r["math"][-1] == "Difference = KES 18,200 - KES 19,200 = -KES 1,000"

    h = client.get(f"/api/business/{biz}/cashups").json()
    assert (h["short_days"], h["checked_days"], h["short_total_cents"]) == (1, 2, 100_000)
    assert "short on 1 of 2 days" in h["summary"] and "accus" not in h["summary"]

    bal = ledger.balances(db_session, biz)
    assert bal["4000"] == 2_000_000 and bal["1020"] == 500_000 and bal["6200"] == 30_000


def test_redoing_a_day_replaces_it(client, biz, db_session):
    cashup(client, biz, "2026-12-01", counted=1000)
    cashup(client, biz, "2026-12-02", cash_sales=5000, counted=6000)
    again = cashup(client, biz, "2026-12-02", cash_sales=4000, counted=5000).json()
    assert again["gap_cents"] == 0
    assert ledger.balances(db_session, biz)["4000"] == 400_000  # not 900,000


def test_bad_cash_payment(client, biz):
    assert cashup(client, biz, "2026-12-01", counted=0, paid_out=[{"amount": 100, "account_code": "1010"}]).status_code == 422
    assert cashup(client, biz, "2026-12-01", counted=0, paid_out=[{"amount": 100, "account_code": "9999"}]).status_code == 422
