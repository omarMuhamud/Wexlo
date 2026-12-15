"""Seed a local demo user with two months of made-up transactions and budgets.

Fake data only, for building the UI before Plaid sandbox sync lands.
Run from backend/:  python -m scripts.seed_demo --reset   sample data; sign in as demo@wexlo.local / wexlo-demo-pass
                    python -m scripts.seed_demo --wipe    empty database; create your own account in the app
"""

import random
import sys
from datetime import date, timedelta

from app import models
from app.database import Base, SessionLocal, engine, ensure_dev_columns
from app.money import month_bounds
from app.security import hash_password

DEMO_EMAIL = "demo@wexlo.local"
DEMO_PASSWORD = "wexlo-demo-pass"  # local sample data only

MERCHANTS = {
    "dining": [("Blue Bottle Coffee", 450, 900), ("Sweetgreen", 1200, 1800), ("Nobu", 6000, 14000), ("Chipotle", 1000, 1600)],
    "groceries": [("Whole Foods", 4000, 12000), ("Trader Joe's", 2500, 8000)],
    "transport": [("Uber", 1200, 3500), ("Shell", 3500, 6000), ("Metro card", 3300, 3300)],
    "subscriptions": [("Netflix", 1549, 1549), ("Spotify", 1199, 1199), ("iCloud", 299, 299)],
    "shopping": [("Amazon", 1500, 9000), ("Uniqlo", 3000, 8000)],
    "utilities": [("Con Edison", 7000, 11000), ("Verizon", 6500, 6500)],
    "entertainment": [("AMC Theatres", 1800, 3600), ("Steam", 999, 5999)],
    "rent": [("Rent — Parkside Apts", 145000, 145000)],
}
VISITS_PER_MONTH = {"dining": 10, "groceries": 6, "transport": 8, "shopping": 3, "entertainment": 2}
BUDGETS_CENTS = {"dining": 30000, "groceries": 40000, "transport": 15000, "subscriptions": 3500,
                 "shopping": 20000, "utilities": 20000, "entertainment": 6000, "rent": 145000}


def month_str(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def seed_month(db, rng, checking, card, month: str, until: date):
    start, end = month_bounds(month)
    end = min(end, until)
    days = (end - start).days + 1

    def on(day: int) -> date:
        return start + timedelta(days=min(day, days - 1))

    db.add(models.Transaction(account_id=checking.id, amount_cents=420000, date=on(0), merchant="Acme Payroll", category="income"))
    if days > 14:
        db.add(models.Transaction(account_id=checking.id, amount_cents=420000, date=on(14), merchant="Acme Payroll", category="income"))
    db.add(models.Transaction(account_id=checking.id, amount_cents=-145000, date=on(0), merchant="Rent — Parkside Apts", category="rent"))
    for name, cents, _ in MERCHANTS["subscriptions"]:
        db.add(models.Transaction(account_id=card.id, amount_cents=-cents, date=on(rng.randint(0, days - 1)), merchant=name, category="subscriptions"))
    for name, lo, hi in MERCHANTS["utilities"]:
        db.add(models.Transaction(account_id=checking.id, amount_cents=-rng.randint(lo, hi), date=on(rng.randint(3, 20)), merchant=name, category="utilities"))
    for cat, n in VISITS_PER_MONTH.items():
        for _ in range(round(n * days / 30)):
            name, lo, hi = rng.choice(MERCHANTS[cat])
            db.add(models.Transaction(account_id=card.id, amount_cents=-rng.randint(lo, hi),
                                      date=on(rng.randint(0, days - 1)), merchant=name, category=cat))


def main(reset: bool, wipe: bool = False) -> None:
    Base.metadata.create_all(bind=engine)
    ensure_dev_columns(engine)
    db = SessionLocal()
    try:
        if reset or wipe:
            for m in (models.Transaction, models.Budget, models.GoalContribution, models.Goal, models.PlaidItem, models.Account, models.InvestmentHolding, models.User):
                db.query(m).delete()
            db.commit()
        if wipe:
            print("Database wiped. Create your account in the app.")
            return
        if db.query(models.User).count():
            print("Database already has users; run with --reset to reseed.")
            return
        rng = random.Random(42)
        user = models.User(email=DEMO_EMAIL, name="Omar", password_hash=hash_password(DEMO_PASSWORD))
        db.add(user)
        db.flush()
        checking = models.Account(user_id=user.id, currency="USD", name="Everyday checking", type="checking", balance_cents=421240)
        card = models.Account(user_id=user.id, currency="USD", name="Credit card", type="credit", balance_cents=-354240)
        db.add_all([checking, card,
                    models.Account(user_id=user.id, currency="USD", name="High-yield savings", type="savings", balance_cents=695000)])
        db.flush()

        today = date.today()
        this_month = month_str(today)
        last_month = month_str(today.replace(day=1) - timedelta(days=1))
        seed_month(db, rng, checking, card, last_month, until=today)
        seed_month(db, rng, checking, card, this_month, until=today)
        for cat, cents in BUDGETS_CENTS.items():
            db.add(models.Budget(user_id=user.id, category=cat, month=this_month, limit_cents=cents))
        for name, saved, target, monthly, months_out in [
            ("Emergency fund", 340000, 500000, 40000, 4),
            ("New car", 525000, 1250000, 90000, 9),
            ("Kenya trip fund", 180000, 200000, 20000, 1),
        ]:
            y, m = divmod(today.month - 1 + months_out, 12)
            goal = models.Goal(user_id=user.id, name=name, target_cents=target, saved_cents=saved,
                               monthly_cents=monthly, target_date=date(today.year + y, m + 1, 1))
            db.add(goal)
            db.flush()
            db.add(models.GoalContribution(goal_id=goal.id, amount_cents=saved, date=today - timedelta(days=40),
                                           note="Starting balance"))
        db.commit()
        n = db.query(models.Transaction).count()
        print(f"Seeded {n} transactions across {last_month} and {this_month}.")
        print(f"Sign in as {DEMO_EMAIL} / {DEMO_PASSWORD}")
    finally:
        db.close()


if __name__ == "__main__":
    main(reset="--reset" in sys.argv, wipe="--wipe" in sys.argv)
