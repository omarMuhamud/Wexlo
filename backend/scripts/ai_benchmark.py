"""Pick the AI accountant's model with a small benchmark (plan §6, M3).

Runs a fixed set of finance questions against each model through Ollama,
on a throwaway in-memory database with fake data (your real database is
never touched), and scores:
  tool     the model picked the right finance tool
  grounded the model's wording passed the number check (no made-up numbers)
  seconds  average time per question

Run from backend/ with Ollama open:
  ollama pull qwen2.5:7b && ollama pull llama3.1:8b && ollama pull mistral:7b
  python -m scripts.ai_benchmark qwen2.5:7b llama3.1:8b mistral:7b

Then put the winner in backend/.env:  WEXLO_AI_MODEL=qwen2.5:7b
"""

from __future__ import annotations

import sys
import time
from datetime import date

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models
from app.assistant import service
from app.assistant.llm import OllamaClient
from app.database import Base

TODAY = date(2027, 3, 15)

QUESTIONS = [  # (question, expected tool)
    ("How much did I spend on groceries last month?", "category_spending"),
    ("What did I spend eating out in January?", "category_spending"),
    ("Can I afford a $900 phone?", "can_afford"),
    ("Is buying a $3,500 used car realistic right now?", "can_afford"),
    ("Am I on track for my goals?", "goal_status"),
    ("How's my Kenya trip fund looking?", "goal_status"),
    ("If I save $1,000 a month for the Kenya trip, when do I get there?", "goal_what_if"),
    ("What if I invest $200 a month for 10 years?", "invest_what_if"),
    ("Am I over budget on anything?", "budgets_status"),
    ("What were my biggest purchases in February?", "largest_expenses"),
    ("How did February go overall?", "month_summary"),
    ("How much money came in last month and how much did I keep?", "month_summary"),
]


def seed(db) -> models.User:
    u = models.User(email="bench@wexlo.local", name="Bench")
    db.add(u)
    db.flush()
    a = models.Account(user_id=u.id, currency="USD", name="Checking", type="checking", balance_cents=400_000)
    db.add(a)
    db.flush()
    for y, m in ((2026, 12), (2027, 1), (2027, 2), (2027, 3)):
        for day, cents, cat, merchant in ((1, 500_000, "income", "Employer"), (2, -150_000, "rent", "Landlord"),
                                          (10, -61_234, "groceries", "Market"), (12, -18_950, "dining", "Bistro"),
                                          (14, -8_999, "shopping", "Uniqlo")):
            if (y, m) == (2027, 3) and day > 10:
                continue
            db.add(models.Transaction(account_id=a.id, date=date(y, m, day), amount_cents=cents, category=cat, merchant=merchant))
    db.add(models.Budget(user_id=u.id, category="groceries", limit_cents=50_000, month="2027-03"))
    db.add(models.Goal(user_id=u.id, name="Kenya trip", target_cents=1_200_000, saved_cents=150_000, target_date=date(2027, 12, 1)))
    db.commit()
    return u


def run(model: str) -> dict:
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(eng)
    db = sessionmaker(bind=eng)()
    user = seed(db)
    llm = OllamaClient(model=model, timeout=180)
    if not llm.available():
        return {"model": model, "error": f"not pulled (run: ollama pull {model})"}
    tool_ok = grounded = worded = 0
    secs = 0.0
    for q, want in QUESTIONS:
        t = time.perf_counter()
        a = service.answer_question(db, user, q, TODAY, llm)
        secs += time.perf_counter() - t
        tool_ok += a.tool == want
        if a.source in ("model", "rules_after_check") and a.facts:
            worded += 1
            grounded += a.grounded and a.source == "model"
        mark = "ok " if a.tool == want else "BAD"
        print(f"  [{mark}] {q}\n        -> {a.tool} ({a.source}) {a.content[:140]}")
    n = len(QUESTIONS)
    return {"model": model, "tool": f"{tool_ok}/{n}", "grounded": f"{grounded}/{worded}", "seconds": round(secs / n, 1)}


def main(models_: list[str]) -> None:
    rows = []
    for m in models_:
        print(f"\n== {m}")
        rows.append(run(m))
    print("\nmodel                 tool    grounded  sec/question")
    for r in rows:
        if "error" in r:
            print(f"{r['model']:<20}  {r['error']}")
        else:
            print(f"{r['model']:<20}  {r['tool']:<7} {r['grounded']:<9} {r['seconds']}")
    print("\nPick the model with the best tool score, then grounded, then speed.")


if __name__ == "__main__":
    main(sys.argv[1:] or ["qwen2.5:7b", "llama3.1:8b", "mistral:7b"])
