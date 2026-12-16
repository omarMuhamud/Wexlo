"""POS: learned items and prices, sales into the books, restocks, stock and spot counts."""

from datetime import date

import pytest

from app import models
from app.business import ledger, pos
from app.imports.mpesa import MpesaTxn, Statement

TODAY = str(date.today())


@pytest.fixture
def biz(client):
    return client.post("/api/business", json={"name": "Juma Hardware"}).json()["id"]


def sell(client, biz, method, lines, **kw):
    return client.post(f"/api/business/{biz}/sales", json={"date": TODAY, "method": method, "lines": lines, **kw})


def test_sales_learn_items_and_prices(client, biz, db_session):
    r = sell(client, biz, "cash", [{"name": "Cement 50kg", "qty": 2, "price": 780}, {"name": "nails 1kg", "qty": 0.5, "price": 250}])
    assert r.status_code == 201, r.text
    assert r.json()["total_cents"] == 2 * 78_000 + 12_500
    # second time: the price is remembered, and the name matches whatever the case
    r = sell(client, biz, "mpesa", [{"name": "cement 50KG", "qty": 1}])
    assert r.status_code == 201 and r.json()["total_cents"] == 78_000
    day = r.json()["day"]
    assert day["by_method_cents"]["cash"] == 168_500 and day["by_method_cents"]["mpesa"] == 78_000 and day["count"] == 2
    cat = client.get(f"/api/business/{biz}/items").json()
    assert [c["name"] for c in cat] == ["Cement 50kg", "nails 1kg"]  # most sold first
    assert cat[0]["times_sold"] == 2 and cat[0]["ask_count"] is True
    bal = ledger.balances(db_session, biz)
    assert bal["4000"] == 246_500 and bal["1000"] == 168_500 and bal["1010"] == 78_000

    assert sell(client, biz, "cash", [{"name": "Brand new thing", "qty": 1}]).status_code == 422  # no price known


def test_credit_sale_goes_to_debtors(client, biz):
    cid = client.post(f"/api/business/{biz}/customers", json={"name": "Ali Builders"}).json()["id"]
    assert sell(client, biz, "credit", [{"name": "Cement", "qty": 1, "price": 800}]).status_code == 422  # who?
    assert sell(client, biz, "credit", [{"name": "Cement", "qty": 3, "price": 800}], customer_id=cid).status_code == 201
    book = client.get(f"/api/business/{biz}/debtors").json()
    assert book["total_cents"] == 240_000


def test_restock_tracks_stock_and_cost(client, biz, db_session):
    r = client.post(f"/api/business/{biz}/restocks", json={
        "date": TODAY, "method": "mpesa", "supplier": "Mabati Wholesalers",
        "lines": [{"name": "Cement 50kg", "qty": 20, "total": 13_000}]})
    assert r.status_code == 201, r.text
    item = r.json()[0]
    assert item["stock_milli"] == 20_000 and item["cost_cents"] == 65_000 and item["track_stock"] is True
    sell(client, biz, "cash", [{"item_id": item["id"], "qty": 3, "price": 780}])
    row = next(c for c in client.get(f"/api/business/{biz}/items").json() if c["id"] == item["id"])
    assert row["stock_milli"] == 17_000 and row["margin_cents"] == 13_000
    # spot count: 15 on the shelf -> a correction of -2
    r = client.post(f"/api/business/{biz}/items/{item['id']}/count", json={"qty": 15, "date": TODAY})
    assert r.json()["stock_milli"] == 15_000
    bal = ledger.balances(db_session, biz)
    assert bal["5000"] == 1_300_000 and bal["1010"] == -1_300_000
    sup = db_session.query(models.Counterparty).filter_by(business_id=biz, kind="supplier").one()
    assert sup.name == "Mabati Wholesalers"


def test_void_sale_removes_money_and_stock(client, biz, db_session):
    r = client.post(f"/api/business/{biz}/restocks", json={
        "date": TODAY, "method": "cash", "lines": [{"name": "Paint 4L", "qty": 4, "total": 6_000}]})
    iid = r.json()[0]["id"]
    sid = sell(client, biz, "cash", [{"item_id": iid, "qty": 1, "price": 2_000}]).json()["id"]
    assert client.delete(f"/api/business/{biz}/sales/{sid}").status_code == 204
    row = next(c for c in client.get(f"/api/business/{biz}/items").json() if c["id"] == iid)
    assert row["stock_milli"] == 4_000
    assert ledger.balances(db_session, biz).get("4000", 0) == 0


def test_statement_does_not_count_a_pos_mpesa_sale_twice(client, biz, db_session):
    from datetime import datetime
    sell(client, biz, "mpesa", [{"name": "Cement", "qty": 1, "price": 800}])
    user = db_session.query(models.User).first()
    business = db_session.get(models.Business, biz)
    now = datetime.combine(date.today(), datetime.min.time())
    st = Statement(transactions=[
        MpesaTxn(receipt="QAB1", source_ref="QAB1", completed_at=now, details="Funds received from 0712***678 - ALI",
                 status="Completed", amount_cents=80_000, balance_cents=80_000, kind="receive_money"),
        MpesaTxn(receipt="QAB2", source_ref="QAB2", completed_at=now, details="Funds received from 0700***111 - WALK IN",
                 status="Completed", amount_cents=50_000, balance_cents=130_000, kind="receive_money")],
        format="pdf", file_hash="x", skipped=0, first=now, last=now)
    imp = ledger.import_statement(db_session, user, business, st)
    assert (imp.imported_count, imp.duplicate_count) == (1, 1)
    assert ledger.balances(db_session, biz)["4000"] == 130_000  # 800 POS + 500 new, not 2,100


def test_sales_mode_setting(client, biz):
    assert client.get("/api/business").json()[0]["sales_mode"] == "close"
    r = client.patch(f"/api/business/{biz}", json={"sales_mode": "quick"})
    assert r.status_code == 200 and r.json()["sales_mode"] == "quick"
    assert client.patch(f"/api/business/{biz}", json={"sales_mode": "everything"}).status_code == 422


def test_unpaid_delivery_goes_to_what_you_owe(client, biz, db_session):
    bad = client.post(f"/api/business/{biz}/restocks", json={
        "date": TODAY, "method": "unpaid", "lines": [{"name": "Cement", "qty": 10, "total": 6_500}]})
    assert bad.status_code == 422  # needs the supplier's name
    client.post(f"/api/business/{biz}/restocks", json={
        "date": TODAY, "method": "unpaid", "supplier": "Mabati Wholesalers",
        "lines": [{"name": "Cement", "qty": 10, "total": 6_500}]})
    book = client.get(f"/api/business/{biz}/creditors").json()
    assert book["total_cents"] == 650_000 and book["summary"] == "You owe 1 supplier KES 6,500."
    sid = book["suppliers"][0]["id"]
    r = client.post(f"/api/business/{biz}/suppliers/{sid}/payments", json={"amount": 4_000, "date": TODAY, "method": "mpesa"})
    assert r.status_code == 201 and r.json()["total_cents"] == 250_000
    bal = ledger.balances(db_session, biz)
    assert bal["2000"] == 250_000 and bal["5000"] == 650_000 and bal["1010"] == -400_000


def test_offline_sale_sent_twice_is_rung_up_once(client, biz, db_session):
    body = {"date": TODAY, "method": "cash", "lines": [{"name": "Cement", "qty": 1, "price": 800}],
            "client_ref": "c0ffee00-1234-4abc-9def-000000000001"}
    a = client.post(f"/api/business/{biz}/sales", json=body).json()
    b = client.post(f"/api/business/{biz}/sales", json=body).json()
    assert a["id"] == b["id"] and b["day"]["count"] == 1
    assert ledger.balances(db_session, biz)["4000"] == 80_000


def test_item_advice_in_the_audit(client, biz):
    from datetime import timedelta
    d = lambda n: str(date.today() - timedelta(days=n))
    restock = lambda day, name, qty, total: client.post(f"/api/business/{biz}/restocks", json={
        "date": day, "method": "cash", "lines": [{"name": name, "qty": qty, "total": total}]})
    restock(d(40), "Cement", 100, 60_000)  # 600 each
    restock(d(10), "Cement", 100, 65_000)  # 650 each: +8%
    restock(d(40), "Wheelbarrow", 5, 20_000)  # never sells
    restock(d(40), "Nails", 100, 15_000)
    restock(d(40), "Paint", 50, 95_000)  # 1,900 each, sold at 2,000: thin
    for i in range(1, 21):
        client.post(f"/api/business/{biz}/sales", json={"date": d(i), "method": "cash", "lines": [
            {"name": "Cement", "qty": 4, "price": 780}, {"name": "Nails", "qty": 2, "price": 250},
            {"name": "Paint", "qty": 2, "price": 2_000}]})
    items = {a["key"].split("_")[0] + ("_" + a["key"].split("_")[1] if a["key"].startswith(("best", "still")) else ""): a
             for a in client.get(f"/api/business/{biz}/audit").json()["actions"]["items"]}
    assert "Cement" in items["best_earners"]["text"]
    assert items["still_stock"]["text"].startswith("KES 20,000 is sitting on the shelves")
    assert items["thin"]["title"] == "Paint barely makes money"
    up = items["cost"]
    assert up["monthly_cents"] == 428_570  # 80 sold in 28 days = 85.714 a month x KES 50 more each
