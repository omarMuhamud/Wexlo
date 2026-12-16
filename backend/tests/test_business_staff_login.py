"""Staff logins: phone + PIN, and what staff can and can't see."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.main import app

TODAY = str(date.today())


@pytest.fixture
def shop(client):
    biz = client.post("/api/business", json={"name": "Juma Hardware"}).json()["id"]
    sid = client.post(f"/api/business/{biz}/staff", json={"name": "Wanjiru", "pay": 15000}).json()["id"]
    return biz, sid


def test_owner_gives_a_login_and_staff_sell(client, shop):
    biz, sid = shop
    assert client.post(f"/api/business/{biz}/staff/{sid}/login", json={"phone": "0712 345 678", "pin": "111111"}).status_code == 422
    r = client.post(f"/api/business/{biz}/staff/{sid}/login", json={"phone": "0712 345 678", "pin": "482913"})
    assert r.status_code == 200 and r.json()["login_phone"] == "254712345678"
    client.post(f"/api/business/{biz}/sales", json={"date": TODAY, "method": "cash", "lines": [{"name": "Cement", "qty": 1, "price": 800}]})

    with TestClient(app) as staff:
        assert staff.post("/api/auth/staff-login", json={"phone": "0712345678", "pin": "000000"}).status_code == 401
        assert staff.post("/api/auth/login", json={"email": "254712345678@staff.wexlo.invalid", "password": "482913"}).status_code == 401
        assert staff.post("/api/auth/staff-login", json={"phone": "+254 712 345 678", "pin": "482913"}).status_code == 200
        bizzes = staff.get("/api/business").json()
        assert bizzes[0]["role"] == "staff"
        sold = staff.post(f"/api/business/{biz}/sales", json={"date": TODAY, "method": "mpesa", "lines": [{"name": "Cement", "qty": 2}]})
        assert sold.status_code == 201
        day = sold.json()["day"]
        assert day["count"] == 1 and day["sales"][0]["by"] == "Wanjiru"  # only her own sale
        # no profit, audit, debts or books for staff
        for path in ("audit", "today", "briefing", "debtors", "entries?needs_review=true", "staff"):
            r = staff.get(f"/api/business/{biz}/{path}")
            assert r.status_code == 403, path
        # till: she can close it, but doesn't see the check
        r = staff.post(f"/api/business/{biz}/cashups", json={"date": TODAY, "counted": 1000})
        assert r.status_code == 201 and r.json()["gap_cents"] is None and "owner" in r.json()["math"][0]
        # can't undo the owner's sale
        owner_sale = client.get(f"/api/business/{biz}/sales").json()["sales"][-1]["id"]
        assert staff.delete(f"/api/business/{biz}/sales/{owner_sale}").status_code == 403

    # the owner sees who sold what
    names = {s["by"] for s in client.get(f"/api/business/{biz}/sales").json()["sales"]}
    assert "Wanjiru" in names

    # removing the login shuts her out
    assert client.delete(f"/api/business/{biz}/staff/{sid}/login").json()["login_phone"] is None
    with TestClient(app) as staff:
        assert staff.post("/api/auth/staff-login", json={"phone": "0712345678", "pin": "482913"}).status_code == 401
