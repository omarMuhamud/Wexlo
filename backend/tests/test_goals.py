from datetime import date

from app import models


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_create_goal_then_list_returns_it(client, user):
    payload = {
        "user_id": user.id,
        "name": "New car",
        "kind": "savings",
        "target_amount": 12500.00,
        "target_date": "2028-06-01",
    }
    created = client.post("/api/goals/", json=payload)
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["name"] == "New car"
    assert body["target_amount"] == 12500.00
    assert body["saved_amount"] == 0.0

    listed = client.get("/api/goals/")
    assert listed.status_code == 200
    goals = listed.json()
    assert len(goals) == 1
    assert goals[0]["id"] == body["id"]
    assert goals[0]["name"] == "New car"
    assert goals[0]["target_amount"] == 12500.00


def test_goal_amount_is_stored_as_integer_cents(client, user, db_session):
    r = client.post(
        "/api/goals/",
        json={
            "user_id": user.id,
            "name": "Laptop",
            "target_amount": 1234.57,
            "target_date": "2027-12-01",
        },
    )
    assert r.status_code == 201
    goal = db_session.get(models.Goal, r.json()["id"])
    assert goal.target_cents == 123457
    assert isinstance(goal.target_cents, int)
    assert isinstance(goal.monthly_cents, int)


def test_create_goal_unknown_user_is_404(client):
    r = client.post(
        "/api/goals/",
        json={
            "user_id": 999,
            "name": "Ghost",
            "target_amount": 100,
            "target_date": "2027-12-01",
        },
    )
    assert r.status_code == 404


def test_money_helpers_use_integer_math():
    from app.money import dollars_to_cents
    from app.routers.goals import split_evenly_cents

    assert dollars_to_cents(0.1 + 0.2) == 30
    assert dollars_to_cents(19.99) == 1999
    assert dollars_to_cents(1234.565) == 123457
    assert split_evenly_cents(1000, 3) == 333
    assert split_evenly_cents(1001, 2) == 501
    assert split_evenly_cents(1250000, 1) == 1250000
