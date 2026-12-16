"""Daily briefing: the evening close and the morning to-do."""

from datetime import date, timedelta

import pytest

TODAY = date.today()


@pytest.fixture
def biz(client):
    return client.post("/api/business", json={"name": "Juma Hardware"}).json()["id"]


def brief(client, biz, day=TODAY):
    r = client.get(f"/api/business/{biz}/briefing", params={"day": str(day)})
    assert r.status_code == 200, r.text
    return r.json()


def test_empty_day_points_to_sell(client, biz):
    b = brief(client, biz)
    assert [p["kind"] for p in b["evening"]["points"]] == ["till"]  # nothing sold, but the till can be counted
    assert b["morning"]["points"][0]["kind"] == "clear"


def test_evening_close(client, biz):
    t = str(TODAY)
    client.post(f"/api/business/{biz}/restocks", json={"date": t, "method": "cash", "lines": [{"name": "Cement", "qty": 10, "total": 6_500}]})
    item = client.get(f"/api/business/{biz}/items").json()[0]["id"]
    client.post(f"/api/business/{biz}/sales", json={"date": t, "method": "mpesa", "lines": [{"item_id": item, "qty": 4, "price": 800}]})
    cid = client.post(f"/api/business/{biz}/customers", json={"name": "Ali"}).json()["id"]
    client.post(f"/api/business/{biz}/sales", json={"date": t, "method": "credit", "customer_id": cid,
                                                    "lines": [{"item_id": item, "qty": 1, "price": 800}]})
    ev = {p["kind"]: p for p in brief(client, biz)["evening"]["points"]}
    assert ev["money"]["text"] == "Money in today KES 4,000, spent KES 6,500: down KES 2,500 on the day."
    assert ev["profit"]["cents"] == 5 * (80_000 - 65_000)  # KES 750 over cost
    assert ev["credit"]["cents"] == 80_000
    assert ev["till"]["to"] == "/cash"
    msg = brief(client, biz)["evening"]["message"]
    assert msg.startswith("*Juma Hardware*: Closing") and "- The items you sold made you KES 750" in msg


def test_morning_chases_old_debts_with_whatsapp(client, biz):
    cid = client.post(f"/api/business/{biz}/customers", json={"name": "Ali Builders", "phone": "0712345678"}).json()["id"]
    client.post(f"/api/business/{biz}/customers/{cid}/credit-sales",
                json={"amount": 5_000, "date": str(TODAY - timedelta(days=20))})
    client.post(f"/api/business/{biz}/restocks", json={"date": str(TODAY - timedelta(days=40)), "method": "unpaid",
                                                       "supplier": "Bamburi Depot", "lines": [{"name": "Cement", "qty": 10, "total": 6_500}]})
    mo = {p["kind"]: p for p in brief(client, biz)["morning"]["points"]}
    assert mo["chase"]["text"] == "Remind Ali Builders: KES 5,000, owing for 20 days."
    assert mo["chase"]["link"].startswith("https://wa.me/254712345678")
    assert mo["supplier"]["text"] == "You've owed Bamburi Depot KES 6,500 for 40 days."
