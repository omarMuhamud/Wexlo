"""Debtors book: credit sales, payments, aging and WhatsApp reminder drafts."""

from datetime import date, timedelta

import pytest

from app import models
from app.business import debtors, ledger
from tests.test_business_audit import _book


@pytest.fixture
def biz(client):
    return client.post("/api/business", json={"name": "Juma Hardware"}).json()["id"]


def customer(client, biz, name, phone=None):
    r = client.post(f"/api/business/{biz}/customers", json={"name": name, "phone": phone})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_kenyan_phone():
    assert debtors.kenyan_phone("0712 345 678") == "254712345678"
    assert debtors.kenyan_phone("+254 112 345 678") == "254112345678"
    assert debtors.kenyan_phone("712345678") == "254712345678"
    assert debtors.kenyan_phone("12345") is None
    assert debtors.kenyan_phone(None) is None


def test_credit_sales_payments_and_aging(client, biz, db_session):
    today = date.today()
    ali = customer(client, biz, "Ali Builders", "0712 345 678")
    customer(client, biz, "Mama Zawadi")  # owes nothing
    sale = lambda days, amt: client.post(f"/api/business/{biz}/customers/{ali}/credit-sales",
                                         json={"amount": amt, "date": str(today - timedelta(days=days))})
    assert sale(70, 10_000).status_code == 201
    assert sale(40, 6_000).status_code == 201
    assert sale(5, 4_000).status_code == 201
    # pays 12,000 by M-Pesa: clears the 70-day sale and 2,000 of the 40-day one
    r = client.post(f"/api/business/{biz}/customers/{ali}/payments",
                    json={"amount": 12_000, "date": str(today - timedelta(days=2)), "method": "mpesa"})
    assert r.status_code == 201, r.text
    row = r.json()
    assert row["owed_cents"] == 800_000 and row["days_outstanding"] == 40 and row["level"] == "watch"
    assert row["buckets"] == {"0-30 days": 400_000, "31-60 days": 400_000, "61-90 days": 0, "Over 90 days": 0}
    assert row["reminder"]["whatsapp_en"].startswith("https://wa.me/254712345678?text=")
    assert "KES 8,000" in row["reminder"]["en"] and "deni lako ni KES 8,000" in row["reminder"]["sw"]

    book = client.get(f"/api/business/{biz}/debtors").json()
    assert book["total_cents"] == 800_000
    assert book["summary"] == "1 customer owes KES 8,000. KES 4,000 of it is over 30 days old."
    assert [c["name"] for c in book["customers"]] == ["Ali Builders", "Mama Zawadi"]
    assert book["customers"][1]["reminder"]["whatsapp_en"] is None  # owes nothing, no phone

    bal = ledger.balances(db_session, biz)
    assert bal["1100"] == 800_000 and bal["4000"] == 2_000_000 and bal["1010"] == 1_200_000


def test_payment_already_in_a_statement_is_not_a_second_sale(client, biz, db_session):
    ali = customer(client, biz, "Ali Builders")
    client.post(f"/api/business/{biz}/customers/{ali}/credit-sales", json={"amount": 5_000, "date": "2026-11-01"})
    _book(db_session, biz, date(2026, 11, 20), "4000", 500_000, "Funds received from 0712***678 - ALI BUILDERS")
    _book(db_session, biz, date(2026, 11, 21), "4000", 300_000, "Funds received from 0700***111 - WALK IN")
    db_session.commit()

    found = client.get(f"/api/business/{biz}/receipts").json()
    assert [r["amount_cents"] for r in found] == [300_000, 500_000]
    rid = found[1]["id"]
    bad = client.post(f"/api/business/{biz}/customers/{ali}/payments",
                      json={"amount": 4_000, "date": "2026-11-20", "method": "statement", "statement_entry_id": rid})
    assert bad.status_code == 422  # amount must match the receipt
    ok = client.post(f"/api/business/{biz}/customers/{ali}/payments",
                     json={"amount": 5_000, "date": "2026-11-20", "method": "statement", "statement_entry_id": rid})
    assert ok.status_code == 201 and ok.json()["owed_cents"] == 0
    again = client.post(f"/api/business/{biz}/customers/{ali}/payments",
                        json={"amount": 5_000, "date": "2026-11-20", "method": "statement", "statement_entry_id": rid})
    assert again.status_code == 422
    assert [r["amount_cents"] for r in client.get(f"/api/business/{biz}/receipts").json()] == [300_000]

    bal = ledger.balances(db_session, biz)
    assert bal["4000"] == 500_000 + 300_000  # the credit sale + the walk-in, not the repayment
    assert bal.get("1100", 0) == 0


def test_cash_payment_goes_into_the_till(client, biz, db_session):
    ali = customer(client, biz, "Ali Builders")
    client.post(f"/api/business/{biz}/customers/{ali}/credit-sales", json={"amount": 3_000, "date": "2026-12-01"})
    client.post(f"/api/business/{biz}/customers/{ali}/payments", json={"amount": 1_000, "date": "2026-12-02", "method": "cash"})
    bal = ledger.balances(db_session, biz)
    assert bal["1000"] == 100_000 and bal["1100"] == 200_000


def test_customer_rules(client, biz, db_session):
    customer(client, biz, "Ali Builders")
    assert client.post(f"/api/business/{biz}/customers", json={"name": "ali builders"}).status_code == 409
    assert client.post(f"/api/business/{biz}/customers", json={"name": "X", "phone": "12345"}).status_code == 422
    other = models.Counterparty(business_id=biz, name="Supplier Co", kind="supplier")
    db_session.add(other)
    db_session.commit()
    r = client.post(f"/api/business/{biz}/customers/{other.id}/credit-sales", json={"amount": 100, "date": "2026-12-01"})
    assert r.status_code == 404
    assert client.get(f"/api/business/{biz}/debtors").json()["summary"] == "Nobody owes the business money right now."
