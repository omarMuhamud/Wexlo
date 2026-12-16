"""Wexlo Shield: money in sorted into sales and money that isn't income, one question per
new sender, remembered answers, hand labels, the deposit explanation and turnover tax."""

from datetime import date, datetime

import pytest

from app import models
from app.business import ledger, shield
from app.imports.mpesa import MpesaTxn, Statement, classify

DAY = date(2026, 11, 3)
TODAY = str(date.today())


def txn(n: int, day: int, details: str, amount: int, hour: int = 10) -> MpesaTxn:
    kind, who, charge = classify(details)
    return MpesaTxn(receipt=f"TK{n:08d}", completed_at=datetime(2026, 11, day, hour, n % 60), details=details,
                    status="COMPLETED", amount_cents=amount * 100, balance_cents=None, kind=kind, counterparty=who,
                    is_charge=charge, source_ref=f"TK{n:08d}")


def import_rows(db, user, biz, rows):
    st = Statement(format="pdf", transactions=rows, skipped=0, file_hash=f"h{len(rows)}{rows[0].receipt}",
                   first=rows[0].completed_at, last=rows[-1].completed_at)
    return ledger.import_statement(db, user, biz, st)


@pytest.fixture
def shop(client, db_session, user):
    bid = client.post("/api/business", json={"name": "Halima Traders", "kra_pin": "P051234567X"}).json()["id"]
    biz = db_session.get(models.Business, bid)
    rows = [
        # small customer payments from many people: treated as sales, no questions
        *[txn(i, 3 + i % 5, f"Funds received from 0712***{i:03d} CUSTOMER NUMBER{i}", 300) for i in range(1, 9)],
        # a relative sending big round amounts: worth one question
        txn(20, 4, "Funds received from 0722***555 FATUMA ABDI", 10_000),
        txn(21, 18, "Funds received from 0722***555 FATUMA ABDI", 15_000),
        # chama payout from a person: also a question
        txn(22, 10, "Funds received from 0733***777 MAMA PENDO CHAMA TREASURER", 20_000),
        # the owner's own bank and a loan app: sorted automatically, no question
        txn(30, 6, "Business Payment from 222111 - EQUITY BANK via API. Original conversation ID", 30_000),
        txn(31, 7, "Business Payment from 334455 - TALA KENYA via API", 8_000),
        # till payments from customers and cash deposited at an agent
        txn(40, 8, "Merchant Payment Online from 0700***111 JOHN WAFULA", 1_200),
        txn(41, 9, "Deposit of Funds at Agent Till 12345 - MOMBASA RD SHOP", 5_000),
        # money out (not part of Shield)
        txn(50, 9, "Customer Transfer to 0711***222 SUPPLIER LTD", -4_000),
    ]
    import_rows(db_session, user, biz, rows)
    return bid, biz


def kinds(summary):
    return {k["kind"]: k["total_cents"] for k in summary["kinds"]}


def test_money_in_is_sorted_and_only_big_senders_are_asked(client, shop):
    bid, _ = shop
    s = client.get(f"/api/business/{bid}/shield").json()
    assert s["has_data"]
    k = kinds(s)
    assert k["own_transfer"] == 35_000_00  # bank 30,000 + agent deposit 5,000
    assert k["loan"] == 8_000_00  # Tala payout
    assert k["sale"] == 8 * 300_00 + 1_200_00 + 45_000_00  # Fatuma and the chama are assumed sales until named
    assert s["money_in_cents"] == 8 * 300_00 + 1_200_00 + 45_000_00 + 43_000_00
    asked = [q["sender"] for q in s["questions"]]
    assert asked == ["fatuma abdi", "mama pendo chama treasurer"]  # biggest total first: 25,000 vs 20,000
    assert s["small_senders"] == 8  # John paid to the till (a sale by nature), so he's no question
    assert s["unexplained_cents"] == 45_000_00
    assert any("Still to explain" in m for m in s["math"])


def test_one_answer_sorts_all_of_a_senders_money_and_is_remembered(client, shop, db_session, user):
    bid, biz = shop
    r = client.post(f"/api/business/{bid}/shield/senders",
                    json={"sender": "fatuma abdi", "type": "family", "name": "Fatuma (my sister)", "note": "Support from Nairobi"})
    assert r.status_code == 200 and r.json()["entries"] == 2 and r.json()["total_cents"] == 25_000_00
    client.post(f"/api/business/{bid}/shield/senders", json={"sender": "mama pendo chama treasurer", "type": "chama"})
    s = client.get(f"/api/business/{bid}/shield").json()
    k = kinds(s)
    assert k["family"] == 25_000_00 and k["chama"] == 20_000_00
    assert s["questions"] == [] and s["unexplained_cents"] == 0 and s["explained_pct"] == 100
    # family money is no longer counted as profit in the audit
    profit = next(i for i in client.get(f"/api/business/{bid}/audit").json()["insights"] if i["key"] == "profit")
    assert profit["data"]["sales_cents"] < 20_000_00

    # next month's statement: Fatuma's money goes straight to family, no question
    import_rows(db_session, user, biz, [txn(60, 25, "Funds received from 0722***555 FATUMA ABDI", 12_000)])
    s = client.get(f"/api/business/{bid}/shield").json()
    assert kinds(s)["family"] == 37_000_00 and s["questions"] == []


def test_hand_label_wins_and_report_keeps_the_statement_line(client, shop):
    bid, _ = shop
    report = client.get(f"/api/business/{bid}/shield/report").json()
    loan = next(ln for ln in report["lines"] if ln["kind"] == "loan")
    assert "TALA" in loan["details"] and loan["receipt"] == "TK00000031" and loan["how"] == "Wexlo"
    # the owner says the bank transfer was really a loan from the bank
    bank = next(ln for ln in report["lines"] if "EQUITY" in ln["details"])
    r = client.patch(f"/api/business/{bid}/shield/entries/{bank['id']}", json={"kind": "loan", "note": "Equity stock loan"})
    assert r.status_code == 200
    # a later sender answer doesn't override a hand label
    report = client.get(f"/api/business/{bid}/shield/report").json()
    bank = next(ln for ln in report["lines"] if ln["id"] == bank["id"])
    assert bank["kind"] == "loan" and bank["note"] == "Equity stock loan" and bank["how"] == "You"
    assert "EQUITY BANK" in bank["details"]  # original statement text kept beside the label
    assert report["kra_pin"] == "P051234567X" and "not tax advice" in report["note"]
    assert client.patch(f"/api/business/{bid}/shield/entries/{bank['id']}", json={"kind": "unsorted"}).status_code == 422


def test_turnover_tax_on_true_sales_only(client, shop):
    bid, _ = shop
    client.post(f"/api/business/{bid}/shield/senders", json={"sender": "fatuma abdi", "type": "family"})
    client.post(f"/api/business/{bid}/shield/senders", json={"sender": "mama pendo chama treasurer", "type": "chama"})
    nov = client.get(f"/api/business/{bid}/shield").json()["turnover"][0]
    assert nov["month"] == "2026-11" and nov["sales_cents"] == 3_600_00
    assert nov["tot_cents"] == 54_00 and nov["due"] == "2026-12-20"


def test_pos_and_cash_sales_count_as_recorded_sales(client, db_session, user):
    bid = client.post("/api/business", json={"name": "Duka"}).json()["id"]
    client.post(f"/api/business/{bid}/sales", json={"date": TODAY, "method": "mpesa", "lines": [{"name": "Sugar", "qty": 2, "price": 200}]})
    client.post(f"/api/business/{bid}/sales", json={"date": TODAY, "method": "cash", "lines": [{"name": "Rice", "qty": 1, "price": 150}]})
    s = client.get(f"/api/business/{bid}/shield").json()
    assert s["confirmed_sales_cents"] == 400_00 and s["cash_sales_cents"] == 150_00
    assert s["money_in_cents"] == 400_00 and s["questions"] == []


def test_shield_is_owner_only_and_validates(client, shop, anon_client):
    bid, _ = shop
    assert client.post(f"/api/business/{bid}/shield/senders", json={"sender": "x", "type": "boss"}).status_code == 422
    assert client.get(f"/api/business/{bid}/shield?start=2026-12-01&end=2026-11-01").status_code == 422
    anon_client.post("/api/auth/logout")
    assert anon_client.get(f"/api/business/{bid}/shield").status_code == 401
    anon_client.post("/api/auth/signup", json={"email": "x@example.com", "name": "X", "password": "stranger password"})
    assert anon_client.get(f"/api/business/{bid}/shield/report").status_code == 404


def test_auto_code_rules():
    assert shield.auto_code("Business Payment from 1 - KCB BANK", "4100") == "1020"
    assert shield.auto_code("Business Payment from 2 - BRANCH INTERNATIONAL", "4100") == "2100"
    assert shield.auto_code("Business Payment from 3 - SAFARICOM PROMO", "4100") == "4100"
    assert shield.sender_key("Funds received from 0722***555 FATUMA  ABDI") == "fatuma abdi"
    assert shield.sender_key("Pay Bill to 888880 - KPLC") is None


def test_regular_customers_are_not_asked_even_when_they_add_up(client, db_session, user):
    bid = client.post("/api/business", json={"name": "Regulars"}).json()["id"]
    biz = db_session.get(models.Business, bid)
    rows = [txn(100 + i, 1 + i % 27, "Funds received from 0712***001 JOHN KAMAU", 400) for i in range(20)]
    rows += [txn(200, 15, "Funds received from 0722***555 FATUMA ABDI", 3_000)]
    import_rows(db_session, user, biz, sorted(rows, key=lambda r: r.completed_at))
    s = client.get(f"/api/business/{bid}/shield").json()
    assert [q["sender"] for q in s["questions"]] == ["fatuma abdi"]  # John's 8,000 in 20 small payments isn't asked
    assert s["small_senders"] == 1 and s["assumed_sales_cents"] == 20 * 400_00 + 3_000_00
