from app import models


def add_tx(client, account, amount, date, merchant, category):
    r = client.post(
        "/api/transactions/",
        json={"account_id": account.id, "amount": amount, "date": date, "merchant": merchant, "category": category},
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_create_and_list_transactions(client, account, db_session):
    tx = add_tx(client, account, -12.34, "2027-01-05", "Blue Bottle", "Dining")
    assert tx["amount"] == -12.34
    assert tx["category"] == "dining"
    assert tx["account_name"] == "Checking"
    stored = db_session.get(models.Transaction, tx["id"])
    assert stored.amount_cents == -1234

    listed = client.get("/api/transactions/").json()
    assert [t["id"] for t in listed] == [tx["id"]]


def test_transaction_filters_and_search(client, account, user):
    add_tx(client, account, -50, "2027-01-03", "Whole Foods", "groceries")
    add_tx(client, account, -20, "2027-01-09", "Uber", "transport")
    add_tx(client, account, -8, "2026-12-30", "Uber", "transport")
    add_tx(client, account, 3000, "2027-01-01", "Payroll", "income")

    jan = client.get("/api/transactions/", params={"month": "2027-01", "user_id": user.id}).json()
    assert len(jan) == 3
    assert [t["date"] for t in jan] == sorted([t["date"] for t in jan], reverse=True)

    uber = client.get("/api/transactions/", params={"q": "ube"}).json()
    assert {t["merchant"] for t in uber} == {"Uber"} and len(uber) == 2

    groceries = client.get("/api/transactions/", params={"category": "Groceries"}).json()
    assert len(groceries) == 1

    cats = client.get("/api/transactions/categories").json()
    assert cats == ["groceries", "income", "transport"]


def test_transaction_unknown_account_404(client):
    r = client.post("/api/transactions/", json={"account_id": 42, "amount": -1, "date": "2027-01-01"})
    assert r.status_code == 404


def test_bad_month_rejected(client):
    assert client.get("/api/transactions/", params={"month": "2027-13"}).status_code == 422


def test_budget_tracks_spending_in_cents(client, account, user):
    add_tx(client, account, -0.10, "2027-01-02", "Cafe", "dining")
    add_tx(client, account, -0.20, "2027-01-03", "Cafe", "dining")
    add_tx(client, account, -100, "2027-02-01", "Restaurant", "dining")  # other month
    r = client.post("/api/budgets/", json={"user_id": user.id, "category": "Dining", "month": "2027-01", "limit_amount": 300})
    assert r.status_code == 201, r.text
    b = r.json()
    assert b["category"] == "dining"
    assert b["limit_amount"] == 300.0
    assert b["spent_amount"] == 0.30  # exact: summed as cents, not floats

    listed = client.get("/api/budgets/", params={"user_id": user.id, "month": "2027-01"}).json()
    assert len(listed) == 1 and listed[0]["spent_amount"] == 0.30

    dup = client.post("/api/budgets/", json={"user_id": user.id, "category": "dining", "month": "2027-01", "limit_amount": 1})
    assert dup.status_code == 409

    upd = client.patch(f"/api/budgets/{b['id']}", json={"limit_amount": 250.5})
    assert upd.status_code == 200 and upd.json()["limit_amount"] == 250.5


def test_budget_validation(client, user):
    r = client.post("/api/budgets/", json={"user_id": user.id, "category": "x", "month": "Jan", "limit_amount": 10})
    assert r.status_code == 422
    r = client.post("/api/budgets/", json={"user_id": user.id, "category": "x", "month": "2027-01", "limit_amount": 0})
    assert r.status_code == 422


def test_monthly_report(client, account, user):
    add_tx(client, account, 4200, "2027-01-01", "Payroll", "income")
    add_tx(client, account, -386, "2027-01-10", "Restaurants", "dining")
    add_tx(client, account, -290, "2027-01-12", "Whole Foods", "groceries")
    add_tx(client, account, -100, "2026-12-15", "Restaurants", "dining")
    add_tx(client, account, -40, "2026-12-20", "Netflix", "subscriptions")

    r = client.get("/api/reports/monthly", params={"user_id": user.id, "month": "2027-01"})
    assert r.status_code == 200
    rep = r.json()
    assert rep["income_amount"] == 4200.0
    assert rep["spent_amount"] == 676.0
    assert rep["previous_spent_amount"] == 140.0
    assert rep["transaction_count"] == 3
    cats = {c["category"]: c for c in rep["categories"]}
    assert cats["dining"] == {"category": "dining", "spent_amount": 386.0, "previous_amount": 100.0}
    assert cats["subscriptions"]["spent_amount"] == 0.0
    assert rep["categories"][0]["category"] == "dining"


def test_transfers_are_not_income_or_spending(client, account, user):
    add_tx(client, account, 1000, "2027-01-01", "Payroll", "income")
    add_tx(client, account, -300, "2027-01-02", "Card payment", "transfer")
    add_tx(client, account, 300, "2027-01-02", "Card payment", "transfer")
    add_tx(client, account, -40, "2027-01-03", "Cafe", "dining")
    rep = client.get("/api/reports/monthly", params={"user_id": user.id, "month": "2027-01"}).json()
    assert rep["income_amount"] == 1000.0
    assert rep["spent_amount"] == 40.0
    assert [c["category"] for c in rep["categories"]] == ["dining"]


def test_copy_budgets_to_next_month(client, user):
    for cat, amt in [("dining", 300), ("groceries", 400)]:
        client.post("/api/budgets/", json={"user_id": user.id, "category": cat, "month": "2027-01", "limit_amount": amt})
    client.post("/api/budgets/", json={"user_id": user.id, "category": "dining", "month": "2027-02", "limit_amount": 250})
    r = client.post("/api/budgets/copy", json={"user_id": user.id, "from_month": "2027-01", "to_month": "2027-02"})
    assert r.status_code == 200, r.text
    got = {b["category"]: b["limit_amount"] for b in r.json()}
    assert got == {"dining": 250.0, "groceries": 400.0}  # existing Feb dining kept
