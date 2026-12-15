"""Wexlo Business ledger: balanced entries, statement import into the books,
de-duplication, recategorising with learned rules, and access control."""

from datetime import date

import pytest

from app import models
from app.business import ledger
from tests.test_mpesa_import import ROWS, _pdf


@pytest.fixture
def biz(client):
    r = client.post("/api/business", json={"name": "Mama Amina Shop", "kra_pin": "p051234567x"})
    assert r.status_code == 201, r.text
    return r.json()


def upload(client, biz_id, data, password="482913", name="statement.pdf"):
    files = {"file": (name, data, "application/pdf")}
    return client.post(f"/api/business/{biz_id}/imports", files=files, data={"password": password} if password else {})


def test_create_business_seeds_chart(client, biz):
    assert biz["role"] == "owner" and biz["kra_pin"] == "P051234567X" and biz["currency"] == "KES"
    codes = {a["code"] for a in client.get(f"/api/business/{biz['id']}/accounts").json()}
    assert {"1010", "4000", "6400", "6900", "3100"} <= codes
    assert client.get("/api/business").json()[0]["name"] == "Mama Amina Shop"


def test_unbalanced_entry_refused(db_session, user):
    b = models.Business(owner_id=user.id, name="X")
    db_session.add(b)
    db_session.flush()
    ledger.seed_chart(db_session, b)
    a = ledger.accounts_by_code(db_session, b.id)
    with pytest.raises(ledger.LedgerError):
        ledger.post_entry(db_session, b.id, date(2027, 1, 1),
                          [ledger.Line(a["1000"].id, debit_cents=500), ledger.Line(a["4000"].id, credit_cents=400)])
    with pytest.raises(ledger.LedgerError):
        ledger.post_entry(db_session, b.id, date(2027, 1, 1), [ledger.Line(a["1000"].id, debit_cents=500)])


def test_statement_import_builds_the_books(client, biz):
    r = upload(client, biz["id"], _pdf(ROWS, password="482913"))
    assert r.status_code == 201, r.text
    imp = r.json()
    assert (imp["imported_count"], imp["skipped_count"], imp["duplicate_count"]) == (6, 1, 0)
    bal = {a["code"]: a["balance"] for a in client.get(f"/api/business/{biz['id']}/accounts").json()}
    assert bal["1010"] == 6733.00  # M-Pesa account equals the statement's closing balance
    assert bal["4000"] == 5000.00  # customer payment received -> sales
    assert bal["4100"] == 5986.00  # business payment from ACME -> other income
    assert bal["6300"] == 1000.00  # KPLC prepaid -> utilities
    assert bal["6400"] == 13.00  # M-Pesa charge
    assert bal["6900"] == 3240.00  # Naivas + send money wait for the owner's review

    again = upload(client, biz["id"], _pdf(ROWS, password="482913")).json()
    assert (again["imported_count"], again["duplicate_count"]) == (0, 6)  # same statement twice = no double counting


def test_wrong_code_and_bad_file(client, biz):
    r = upload(client, biz["id"], _pdf(ROWS, password="482913"), password="111111")
    assert r.status_code == 422 and "code" in r.json()["detail"]
    assert upload(client, biz["id"], b"not a statement", password=None, name="x.csv").status_code == 422


def test_recategorize_and_remember(client, biz):
    upload(client, biz["id"], _pdf(ROWS, password="482913"))
    review = client.get(f"/api/business/{biz['id']}/entries", params={"needs_review": True}).json()
    naivas = next(e for e in review if "NAIVAS" in e["memo"])
    assert naivas["amount"] == -1240.00 and naivas["needs_review"]
    r = client.patch(f"/api/business/{biz['id']}/entries/{naivas['id']}",
                     json={"account_code": "5000", "remember": "NAIVAS"})
    assert r.status_code == 200 and r.json()["account_code"] == "5000" and not r.json()["needs_review"]
    bal = {a["code"]: a["balance"] for a in client.get(f"/api/business/{biz['id']}/accounts").json()}
    assert bal["5000"] == 1240.00 and bal["6900"] == 2000.00
    assert client.patch(f"/api/business/{biz['id']}/entries/{naivas['id']}",
                        json={"account_code": "1010"}).status_code == 422  # can't move it onto M-Pesa itself


def test_rules_apply_to_future_imports(client, biz, db_session):
    a = ledger.accounts_by_code(db_session, biz["id"])
    db_session.add(models.CategoryRule(business_id=biz["id"], match_text="amina hassan", account_id=a["6100"].id))
    db_session.commit()
    upload(client, biz["id"], _pdf(ROWS, password="482913"))
    bal = {x["code"]: x["balance"] for x in client.get(f"/api/business/{biz['id']}/accounts").json()}
    assert bal["6100"] == 2000.00  # the send-money to Amina is wages, as the owner taught it


def test_other_users_and_staff(client, anon_client, biz, db_session, user):
    # staff can read but not change the books
    from app.security import hash_password
    staff = models.User(email="staff@example.com", name="Staff", password_hash=hash_password("staff password 1"))
    db_session.add(staff)
    db_session.flush()
    db_session.add(models.BusinessMember(business_id=biz["id"], user_id=staff.id, role="staff"))
    db_session.commit()
    anon_client.post("/api/auth/logout")
    assert anon_client.post("/api/auth/login", json={"email": "staff@example.com", "password": "staff password 1"}).status_code == 200
    assert anon_client.get(f"/api/business/{biz['id']}/accounts").status_code == 200
    assert upload(anon_client, biz["id"], _pdf(ROWS, password="482913")).status_code == 403

    # a stranger can't even see it
    anon_client.post("/api/auth/logout")
    anon_client.post("/api/auth/signup", json={"email": "x@example.com", "name": "X", "password": "stranger password"})
    assert anon_client.get(f"/api/business/{biz['id']}/accounts").status_code == 404
    assert anon_client.get("/api/business").json() == []
