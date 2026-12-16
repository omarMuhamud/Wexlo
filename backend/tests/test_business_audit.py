"""Gap audit: every number checked by hand from a known set of books."""

from datetime import date, timedelta

import pytest

from app import models
from app.business import insights, ledger


def _book(db, biz_id, when, code, cents, memo):
    """One M-Pesa movement: + into the till from `code`, - out of the till to `code`."""
    a = ledger.accounts_by_code(db, biz_id)
    m, o = a["1010"].id, a[code].id
    lines = ([ledger.Line(m, debit_cents=cents), ledger.Line(o, credit_cents=cents)] if cents > 0
             else [ledger.Line(o, debit_cents=-cents), ledger.Line(m, credit_cents=-cents)])
    ledger.post_entry(db, biz_id, when, lines, memo=memo, source="statement")


@pytest.fixture
def shop(client, db_session):
    biz_id = client.post("/api/business", json={"name": "Eastleigh Textiles"}).json()["id"]
    d = date(2026, 9, 1)
    while d <= date(2026, 11, 30):  # Sep, Oct, Nov: sales KES 10,000 a day, Saturdays KES 20,000
        _book(db_session, biz_id, d, "4000", 2_000_000 if d.weekday() == 5 else 1_000_000,
              "Funds received from 0722***111 - WALK IN")
        d += timedelta(days=1)
    stock = {9: 10_000_000, 10: 11_000_000, 11: 15_000_000}
    transport = {9: 300_000, 10: 300_000, 11: 900_000}
    for mo in (9, 10, 11):
        _book(db_session, biz_id, date(2026, mo, 5), "5000", -stock[mo], "Merchant Payment to 512345 - JUMA HARDWARE")
        _book(db_session, biz_id, date(2026, mo, 6), "6200", -transport[mo], "Customer Transfer to 0711***222 BODA JOE")
        _book(db_session, biz_id, date(2026, mo, 7), "6400", -50_000, "Customer Transfer of Funds Charge")
        _book(db_session, biz_id, date(2026, mo, 8), "6900", -2_000_000, "Merchant Payment to 777 - CARREFOUR")
    _book(db_session, biz_id, date(2026, 11, 28), "3100", -25_000_000, "Customer Transfer to 0700***333 OWNER")
    _book(db_session, biz_id, date(2026, 10, 2), "2300", 500_000, "OverDraft of Credit Party")
    db_session.commit()
    return biz_id


def by_key(result):
    return {i["key"]: i for i in result["insights"]}


def test_profit_and_tax_math(client, shop):
    r = client.get(f"/api/business/{shop}/audit")
    assert r.status_code == 200, r.text
    res = r.json()
    assert res["days"] == 91
    ins = by_key(res)
    saturdays = 13  # Saturdays from Sep 1 to Nov 30 2026
    sales = 91 * 1_000_000 + saturdays * 1_000_000
    spending = 36_000_000 + 1_500_000 + 150_000 + 6_000_000
    p = ins["profit"]["data"]
    assert (p["sales_cents"], p["spending_cents"], p["profit_cents"]) == (sales, spending, sales - spending)
    assert p["daily_profit_cents"] == (sales - spending) // 91
    assert ins["profit"]["math"][2] == f"Profit = {insights.kes(sales)} - {insights.kes(spending)} = {insights.kes(sales - spending)}"

    t = ins["tax"]["data"]
    assert t["yearly_sales_cents"] == sales * 365 // 91  # about KES 4.17m: inside the TOT band, under VAT
    assert t["monthly_tot_cents"] == (sales * 30 // 91) * 150 // 10_000
    assert t["over_vat_line"] is False

    assert ins["unsorted"]["data"]["review_out_cents"] == 6_000_000
    assert ins["unsorted"]["data"]["drawings_cents"] == 25_000_000
    assert ins["fees"]["data"]["fees_cents"] == 150_000
    assert ins["fuliza"]["data"] == {"borrowed_cents": 500_000, "days": 1}


def test_trends(client, shop):
    ins = by_key(client.get(f"/api/business/{shop}/audit").json())
    assert ins["weekdays"]["text"].startswith("Saturdays bring the most sales")
    assert ins["cost_creep"]["data"]["cost_growth_pct"] == 50  # 100k -> 150k while sales barely moved
    assert ins["jump_6200"]["data"] == {"code": "6200", "average_cents": 300_000, "latest_cents": 900_000}
    assert "jump_5000" not in ins  # 150k vs avg 105k is under the 1.5x line
    assert ins["payees"]["data"]["payees"][0]["payee"] == "JUMA HARDWARE"
    assert ins["draws"]["data"]["months"][-1]["drawings_cents"] == 25_000_000
    assert "Nov 2026" in ins["draws"]["text"]


def test_period_filter_and_empty(client, shop):
    res = client.get(f"/api/business/{shop}/audit", params={"start": "2026-11-01", "end": "2026-11-30"}).json()
    assert res["days"] == 30 and "cost_creep" not in by_key(res)  # one month: no trends
    assert client.get(f"/api/business/{shop}/audit", params={"start": "2026-12-01", "end": "2026-11-01"}).status_code == 422
    empty = client.post("/api/business", json={"name": "New"}).json()["id"]
    assert client.get(f"/api/business/{empty}/audit").json()["has_data"] is False


def test_audit_is_owner_only(client, shop, anon_client):
    anon_client.post("/api/auth/logout")
    anon_client.post("/api/auth/signup", json={"email": "x@example.com", "name": "X", "password": "stranger password"})
    assert anon_client.get(f"/api/business/{shop}/audit").status_code == 404


def test_helpers():
    assert insights.kes(123456) == "KES 1,235" and insights.kes(-500) == "-KES 5"
    assert insights.payee("Merchant Payment to 512345 - NAIVAS WESTLANDS") == "NAIVAS WESTLANDS"
    assert insights.payee("Customer Transfer to 0712***678 AMINA HASSAN") == "AMINA HASSAN"
    assert insights.payee("Customer Transfer of Funds Charge") is None
    assert insights._complete_months(date(2026, 9, 3), date(2026, 11, 30)) == ["2026-10", "2026-11"]


def test_actions_put_a_figure_on_each_saving(client, shop, db_session):
    acts = client.get(f"/api/business/{shop}/audit").json()["actions"]
    items = {a["key"]: a for a in acts["items"]}
    # Sep sales: 30 days + 4 Saturdays; Nov: 30 days + 4 Saturdays -> equal, so stock should have stayed at 100,000
    s = items["stock_margin"]
    assert s["kind"] == "save" and s["monthly_cents"] == 15_000_000 - 10_000_000
    assert s["math"][-1] == "Extra = KES 150,000 - KES 100,000 = KES 50,000"
    assert "payee_JUMA HARDWARE" not in items  # already inside the stock figure
    boda = items["payee_BODA JOE"]
    assert boda["monthly_cents"] == 600_000 and boda["kind"] == "save"
    assert items["best_day"]["kind"] == "edge" and "Saturday" in items["best_day"]["title"]
    assert acts["monthly_saving_cents"] == 5_600_000
    assert acts["headline"] == "Wexlo found about KES 56,000 a month the business could keep."
    assert "sales_slide" not in items  # sales are flat


def test_sales_slide_warning(client, db_session):
    biz = client.post("/api/business", json={"name": "Duka"}).json()["id"]
    d, day = date(2026, 11, 3), 0
    while d <= date(2026, 11, 30):  # 4 weeks: 10,000 / 9,000 / 8,000 / 7,000 a day
        _book(db_session, biz, d, "4000", (10_000 - 1_000 * (day // 7)) * 100, "Funds received from 0700***111 - WALK IN")
        d += timedelta(days=1)
        day += 1
    db_session.commit()
    items = {a["key"]: a for a in client.get(f"/api/business/{biz}/audit").json()["actions"]["items"]}
    w = items["sales_slide"]
    assert w["kind"] == "warn" and w["monthly_cents"] == 9_000_000  # 21,000 a week x 30 / 7
    assert "down 30%" in w["text"]
