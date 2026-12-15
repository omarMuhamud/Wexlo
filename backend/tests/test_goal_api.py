from datetime import date, timedelta

from app.goal_engine import add_months


def first_of_prev(n: int) -> date:
    return add_months(date.today().replace(day=1), -n)


def make_goal(client, name="Car", target=6000, saved=0, months=12):
    due = add_months(date.today(), months)
    r = client.post("/api/goals/", json={"name": name, "target_amount": target, "target_date": due.isoformat(), "saved_amount": saved})
    assert r.status_code == 201, r.text
    return r.json()


def test_starting_balance_is_a_contribution(client):
    g = make_goal(client, saved=500)
    assert g["saved_amount"] == 500.0
    cs = client.get(f"/api/goals/{g['id']}/contributions").json()
    assert [(c["amount"], c["note"]) for c in cs] == [(500.0, "Starting balance")]


def test_contributions_update_saved_and_reject_overdraw(client):
    g = make_goal(client)
    r = client.post(f"/api/goals/{g['id']}/contributions", json={"amount": 200.10})
    assert r.status_code == 201 and r.json()["saved_amount"] == 200.10
    assert client.post(f"/api/goals/{g['id']}/contributions", json={"amount": -300}).status_code == 422
    cid = client.get(f"/api/goals/{g['id']}/contributions").json()[0]["id"]
    r = client.delete(f"/api/goals/{g['id']}/contributions/{cid}")
    assert r.json()["saved_amount"] == 0.0


def test_past_target_date_rejected(client):
    r = client.post("/api/goals/", json={"name": "x", "target_amount": 10, "target_date": "2020-01-01"})
    assert r.status_code == 422


def test_plan_uses_last_three_months_of_cash_flow(client, account):
    # 3 past months: +3000 income, -2000 spending -> capacity 1000/mo. Transfers ignored.
    for n in (1, 2, 3):
        d = first_of_prev(n)
        client.post("/api/transactions/", json={"account_id": account.id, "amount": 3000, "date": d.isoformat(), "category": "income"})
        client.post("/api/transactions/", json={"account_id": account.id, "amount": -2000, "date": (d + timedelta(days=3)).isoformat(), "category": "rent"})
        client.post("/api/transactions/", json={"account_id": account.id, "amount": -999, "date": (d + timedelta(days=5)).isoformat(), "category": "transfer"})
    make_goal(client, name="Trip", target=2400, months=3)  # ~800/mo
    make_goal(client, name="Car", target=12000, months=12)  # ~923+/mo
    plan = client.get("/api/goals/plan").json()
    assert plan["capacity_monthly"] == 1000.0 and plan["capacity_months"] == 3
    by = {g["name"]: g for g in plan["goals"]}
    assert by["Trip"]["status"] == "on_track"
    assert by["Car"]["status"] == "at_risk"
    assert by["Car"]["allocated_monthly"] == 200.0
    assert plan["shortfall_monthly"] > 0
    assert any("capacity" in s["label"].lower() for s in by["Car"]["math"])
    # auto-adjusted monthly target is persisted on the goal
    goals = {g["name"]: g for g in client.get("/api/goals/").json()}
    assert goals["Trip"]["monthly_amount"] == by["Trip"]["required_monthly"]


def test_what_if_with_category_cut(client, account):
    for n in (1, 2):
        client.post("/api/transactions/", json={"account_id": account.id, "amount": -300, "date": first_of_prev(n).isoformat(), "category": "dining"})
    g = make_goal(client, target=1200, months=12)
    base = client.get(f"/api/goals/{g['id']}/what-if", params={"monthly": 100}).json()
    assert base["months"] == 12
    cut = client.get(f"/api/goals/{g['id']}/what-if", params={"monthly": 100, "cut_category": "dining", "cut_amount": 100}).json()
    assert cut["months"] == 6 and cut["on_time"] is True
    assert cut["category_avg_monthly"] == 300.0
    assert cut["projection"][-1][1] == 1200.0


def test_goals_are_private(client, anon_client):
    g = make_goal(client)
    client.post("/api/auth/logout")
    client.post("/api/auth/signup", json={"name": "Eve", "email": "eve2@example.com", "password": "eve-password-1"})
    assert client.get("/api/goals/").json() == []
    assert client.get(f"/api/goals/{g['id']}/what-if?monthly=10").status_code == 404
    assert client.post(f"/api/goals/{g['id']}/contributions", json={"amount": 5}).status_code == 404
    assert client.delete(f"/api/goals/{g['id']}").status_code == 404


def test_month_only_target_date_accepted(client):
    r = client.post("/api/goals/", json={"name": "Trip", "target_amount": 100, "target_date": "2030-01"})
    assert r.status_code == 201 and r.json()["target_date"] == "2030-01-01"
