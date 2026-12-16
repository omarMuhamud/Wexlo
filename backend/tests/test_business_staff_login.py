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


def test_till_results_side_by_side(client, shop):
    biz, sid = shop
    client.post(f"/api/business/{biz}/staff/{sid}/login", json={"phone": "0712345678", "pin": "482913"})
    d = [str(date.fromordinal(date.today().toordinal() - n)) for n in (3, 2, 1)]
    client.post(f"/api/business/{biz}/cashups", json={"date": d[0], "counted": 1000})
    with TestClient(app) as staff:
        staff.post("/api/auth/staff-login", json={"phone": "0712345678", "pin": "482913"})
        staff.post(f"/api/business/{biz}/cashups", json={"date": d[1], "cash_sales": 500, "counted": 1300})
        staff.post(f"/api/business/{biz}/sales", json={"date": TODAY, "method": "cash", "lines": [{"name": "Nails", "qty": 2, "price": 150}]})
        assert staff.get(f"/api/business/{biz}/cashups").status_code == 403
    client.post(f"/api/business/{biz}/cashups", json={"date": d[2], "counted": 1300})

    out = client.get(f"/api/business/{biz}/cashups").json()
    assert {x["date"]: x["by"] for x in out["days"]}[d[1]] == "Wanjiru"
    people = {p["name"]: p for p in out["by_person"]["people"]}
    w = people["Wanjiru"]
    assert (w["days_closed"], w["short_days"], w["short_cents"]) == (1, 1, 200_00)
    assert (w["sales_count"], w["sales_cents"], w["cash_sales_cents"]) == (1, 300_00, 300_00)
    owner = [p for n, p in people.items() if n != "Wanjiru"][0]
    assert (owner["days_closed"], owner["days_checked"], owner["short_days"]) == (2, 1, 0)
    assert "Wanjiru" in out["by_person"]["summary"] and "KES 200" in out["by_person"]["summary"]
