"""M1.5: one month of Plaid-shaped data flows through sync -> transactions,
budgets and the monthly report, and every total agrees with an independent
integer-cents calculation."""

import random
from datetime import date

from app.main import app
from app.plaid_client import get_plaid_client

PFC = {
    "groceries": ("FOOD_AND_DRINK", "FOOD_AND_DRINK_GROCERIES"),
    "dining": ("FOOD_AND_DRINK", "FOOD_AND_DRINK_RESTAURANT"),
    "transport": ("TRANSPORTATION", "TRANSPORTATION_TAXIS_AND_RIDE_SHARES"),
    "rent": ("RENT_AND_UTILITIES", "RENT_AND_UTILITIES_RENT"),
    "utilities": ("RENT_AND_UTILITIES", "RENT_AND_UTILITIES_GAS_AND_ELECTRICITY"),
    "shopping": ("GENERAL_MERCHANDISE", "GENERAL_MERCHANDISE_ONLINE_MARKETPLACES"),
    "income": ("INCOME", "INCOME_WAGES"),
    "transfer": ("LOAN_PAYMENTS", "LOAN_PAYMENTS_CREDIT_CARD_PAYMENT"),
}


def make_month(rng: random.Random):
    txns = []
    def add(cat, cents_out, day, acct="chk"):
        primary, detailed = PFC[cat]
        txns.append({
            "transaction_id": f"t{len(txns)}", "account_id": acct, "amount": cents_out / 100,
            "date": date(2027, 1, day), "merchant_name": f"{cat}-{len(txns)}", "name": cat.upper(),
            "personal_finance_category": {"primary": primary, "detailed": detailed},
        })
    add("income", -310000, 1)
    add("income", -310000, 15)
    add("rent", 145000, 1)
    add("utilities", 9873, 6)
    add("transfer", 50000, 20)  # card payment: not spending
    for day in range(1, 32):
        if rng.random() < 0.6:
            add(rng.choice(["groceries", "dining", "transport", "shopping"]), rng.randint(301, 9999), day, "card")
    return txns


class MonthPlaid:
    def __init__(self, txns):
        self.txns = txns

    def item_public_token_exchange(self, req):
        return {"access_token": "access-sandbox-1", "item_id": "item-e2e"}

    def accounts_get(self, req):
        return {"accounts": [
            {"account_id": "chk", "name": "Checking", "type": "depository", "subtype": "checking", "balances": {"current": 5000.0}},
            {"account_id": "card", "name": "Card", "type": "credit", "subtype": "credit card", "balances": {"current": 812.5}},
        ]}

    def transactions_sync(self, req):
        # Two pages, like Plaid's has_more paging.
        half = len(self.txns) // 2
        if not getattr(req, "cursor", None):
            return {"added": self.txns[:half], "modified": [], "removed": [], "next_cursor": "p1", "has_more": True}
        if req.cursor == "p1":
            return {"added": self.txns[half:], "modified": [], "removed": [], "next_cursor": "p2", "has_more": False}
        return {"added": [], "modified": [], "removed": [], "next_cursor": "p2", "has_more": False}


def test_one_month_end_to_end(client, user):
    txns = make_month(random.Random(7))
    app.dependency_overrides[get_plaid_client] = lambda: MonthPlaid(txns)
    try:
        r = client.post("/api/plaid/exchange", json={"user_id": user.id, "public_token": "public-sandbox"})
        assert r.status_code == 200, r.text
        assert r.json()["added"] == len(txns)
    finally:
        app.dependency_overrides.pop(get_plaid_client, None)

    # Independent expectations, integer cents only (Plaid: positive = money out).
    def cents(t):
        return round(t["amount"] * 100)
    cat_of = {"FOOD_AND_DRINK_GROCERIES": "groceries", "RENT_AND_UTILITIES_RENT": "rent",
              "LOAN_PAYMENTS_CREDIT_CARD_PAYMENT": "transfer"}
    def category(t):
        pfc = t["personal_finance_category"]
        return cat_of.get(pfc["detailed"]) or {"FOOD_AND_DRINK": "dining", "TRANSPORTATION": "transport",
                                               "RENT_AND_UTILITIES": "utilities", "GENERAL_MERCHANDISE": "shopping",
                                               "INCOME": "income"}[pfc["primary"]]
    spend = {}
    income = 0
    for t in txns:
        c = category(t)
        if c == "transfer":
            continue
        if cents(t) < 0:
            income += -cents(t)
        else:
            spend[c] = spend.get(c, 0) + cents(t)

    listed = client.get("/api/transactions/", params={"user_id": user.id, "month": "2027-01", "limit": 1000}).json()
    assert len(listed) == len(txns)

    rep = client.get("/api/reports/monthly", params={"user_id": user.id, "month": "2027-01"}).json()
    assert round(rep["income_amount"] * 100) == income == 620000
    assert round(rep["spent_amount"] * 100) == sum(spend.values())
    assert {c["category"]: round(c["spent_amount"] * 100) for c in rep["categories"]} == spend
    assert "transfer" not in {c["category"] for c in rep["categories"]}

    client.post("/api/budgets/", json={"user_id": user.id, "category": "groceries", "month": "2027-01", "limit_amount": 400})
    b = client.get("/api/budgets/", params={"user_id": user.id, "month": "2027-01"}).json()[0]
    assert round(b["spent_amount"] * 100) == spend.get("groceries", 0)

    accts = client.get("/api/accounts/", params={"user_id": user.id}).json()
    assert sum(round(a["balance"] * 100) for a in accts) == 500000 - 81250
