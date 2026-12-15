"""M3 AI accountant: tools compute every number, the guard rejects model
wording with numbers that weren't computed, and chat history is per user."""

from datetime import date

import pytest

from app import models
from app.assistant import intent
from app.assistant.guard import allowed_numbers, unsupported_numbers
from app.assistant.llm import LLMError
from app.assistant.service import HELP, answer_question
from app.assistant.tools import ToolError, _future_value, run_tool, say
from app.goal_engine import MathStep

TODAY = date(2027, 3, 15)


def tx(db, account, d, cents, cat, merchant="Shop"):
    db.add(models.Transaction(account_id=account.id, date=d, amount_cents=cents, category=cat, merchant=merchant))


@pytest.fixture
def money(db_session, user, account):
    """Three complete months of 5,000 in / 3,000 out (2,000 kept), plus March so far."""
    account.balance_cents = 400_000  # $4,000 checking
    for m in (12, 1, 2):
        y = 2026 if m == 12 else 2027
        tx(db_session, account, date(y, m, 1), 500_000, "income", "Employer")
        tx(db_session, account, date(y, m, 2), -150_000, "rent", "Landlord")
        tx(db_session, account, date(y, m, 10), -100_000, "groceries", "Market")
        tx(db_session, account, date(y, m, 12), -50_000, "dining", "Bistro")
        tx(db_session, account, date(y, m, 20), -40_000, "transfer", "To savings")  # not spending
    tx(db_session, account, date(2027, 3, 1), 500_000, "income", "Employer")
    tx(db_session, account, date(2027, 3, 3), -150_000, "rent", "Landlord")
    tx(db_session, account, date(2027, 3, 8), -12_345, "groceries", "Market")
    db_session.add(models.Budget(user_id=user.id, category="groceries", limit_cents=10_000, month="2027-03"))
    db_session.commit()
    return user


class FakeLLM:
    model = "fake:1b"

    def __init__(self, route=None, wording=None, fail=False):
        self.route, self.wording, self.fail = route, wording, fail

    def available(self):
        return True

    def chat(self, messages, tools=None):
        if self.fail:
            raise LLMError("down")
        if tools:
            if not self.route:
                return {"content": "NONE"}
            name, args = self.route
            return {"tool_calls": [{"function": {"name": name, "arguments": args}}]}
        return {"content": self.wording}


# ---------- tools ----------
def test_say_formats_cents():
    assert say(145_000) == "$1,450" and say(39_167) == "$391.67" and say(-500) == "-$5"


def test_month_summary_excludes_transfers(db_session, money):
    r = run_tool("month_summary", {"month": "2027-02"}, db_session, money, TODAY)
    assert "$5,000 came in and you spent $3,000, so you kept $2,000" in r.answer
    assert [f.cents for f in r.facts[:3]] == [500_000, 300_000, 200_000]


def test_category_spending_with_budget(db_session, money):
    r = run_tool("category_spending", {"category": "food"}, db_session, money, TODAY)  # synonym -> groceries
    assert r.args["category"] == "groceries"
    assert "$123.45 on groceries" in r.answer and "$23.45 over your $100 budget" in r.answer


def test_can_afford_three_verdicts(db_session, money):
    # no goals: capacity $2,000/month is all free
    yes = run_tool("can_afford", {"amount": 900, "item": "phone"}, db_session, money, TODAY)
    assert yes.answer.startswith("Yes.") and "$2,000 a month left over" in yes.answer
    stretch = run_tool("can_afford", {"amount": 3500}, db_session, money, TODAY)
    assert stretch.answer.startswith("It's a stretch") and "2 months to rebuild" in stretch.answer
    no = run_tool("can_afford", {"amount": 5000}, db_session, money, TODAY)
    assert no.answer.startswith("Not right now") and "$4,000" in no.answer


def test_can_afford_needs_an_amount(db_session, money):
    with pytest.raises(ToolError):
        run_tool("can_afford", {}, db_session, money, TODAY)


def test_goal_tools(db_session, money):
    db_session.add(models.Goal(user_id=money.id, name="Kenya trip", target_cents=1_200_000, saved_cents=0,
                               target_date=date(2027, 9, 1)))
    db_session.commit()
    s = run_tool("goal_status", {"goal": "kenya"}, db_session, money, TODAY)
    assert "Kenya trip is on track" in s.answer and "$2,000 a month for 6 months" in s.answer
    w = run_tool("goal_what_if", {"goal": "Kenya trip", "monthly": 1000}, db_session, money, TODAY)
    assert "12 months (Feb 2028)" in w.answer and "5 months after Sep 2027" in w.answer
    g = db_session.query(models.Goal).one()
    g.target_date = date(2027, 8, 1)  # 5 payments of $2,400 > $2,000 capacity
    db_session.commit()
    r = run_tool("goal_status", {"goal": "kenya"}, db_session, money, TODAY)
    assert "at risk" in r.answer and "Aug 1, 2027" in r.answer  # same month label: say the exact date


def test_invest_future_value_matches_formula():
    fv = _future_value(20_000, 120, 700)  # $200/mo, 10 years, 7%
    r = 0.07 / 12
    assert abs(fv - 20_000 * ((1 + r) ** 120 - 1) / r) < 1  # within a cent


def test_invest_answer_carries_disclaimer(db_session, money):
    r = run_tool("invest_what_if", {"monthly": 200, "years": 10}, db_session, money, TODAY)
    assert "$24,000" in r.answer and "not investment advice" in r.answer


# ---------- routing ----------
@pytest.mark.parametrize("q,tool", [
    ("How much did I spend on groceries last month?", "category_spending"),
    ("Can I afford a $1.2k laptop?", "can_afford"),
    ("What if I invest $200 a month for 20 years?", "invest_what_if"),
    ("Am I on track for my goals?", "goal_status"),
    ("How are my budgets doing?", "budgets_status"),
    ("What were my biggest purchases in January?", "largest_expenses"),
    ("How did I do last month?", "month_summary"),
])
def test_rules_route(q, tool):
    name, _ = intent.route(q, TODAY, ["dining", "groceries", "rent"], [])
    assert name == tool


def test_rules_parse_amounts_and_months():
    assert intent.find_amount("a $1.2k laptop") == 1200
    assert intent.find_amount("costs 950 dollars") == 950
    assert intent.find_month("spending in November", TODAY) == "2026-11"
    assert intent.find_month("last month", TODAY) == "2027-02"
    assert intent.find_month("may I buy this?", TODAY) is None


# ---------- guard ----------
def test_guard_flags_numbers_not_computed():
    facts = [MathStep("Spent", 39_167), MathStep("Months left", value="7")]
    allowed = allowed_numbers("You spent $391.67.", facts, "how much?")
    assert unsupported_numbers("You spent $391.67 over 7 months.", allowed) == []
    assert unsupported_numbers("You spent $392 this month.", allowed) == []  # whole-dollar rounding of a fact
    assert unsupported_numbers("That's about 15% of income.", allowed) == ["15"]


# ---------- service ----------
def test_model_wording_kept_when_grounded(db_session, money):
    llm = FakeLLM(route=("month_summary", {"month": "2027-02"}), wording="Nice! You kept $2,000 in February.")
    a = answer_question(db_session, money, "how did february go?", TODAY, llm)
    assert a.source == "model" and a.content == "Nice! You kept $2,000 in February." and a.grounded


def test_model_wording_rejected_when_it_invents_a_number(db_session, money):
    llm = FakeLLM(route=("month_summary", {"month": "2027-02"}), wording="You kept $2,500, about 50% of income!")
    a = answer_question(db_session, money, "how did february go?", TODAY, llm)
    assert a.source == "rules_after_check" and not a.grounded
    assert "so you kept $2,000" in a.content


def test_model_down_falls_back_to_rules(db_session, money):
    a = answer_question(db_session, money, "Can I afford a $900 phone?", TODAY, FakeLLM(fail=True))
    assert a.tool == "can_afford" and a.source == "rules" and a.content.startswith("Yes.")


def test_off_topic_gets_help(db_session, money):
    assert answer_question(db_session, money, "hello there", TODAY, None).content == HELP


def test_bad_model_args_fall_back_to_rules(db_session, money):
    llm = FakeLLM(route=("can_afford", {"price": 10}), wording="x")  # wrong arg name
    a = answer_question(db_session, money, "Can I afford a $900 phone?", TODAY, llm)
    assert a.tool == "can_afford"  # asked for the amount or answered via rules, never crashed


# ---------- API ----------
def test_ask_saves_history_per_user(client, anon_client, db_session, money, monkeypatch):
    monkeypatch.setattr("app.routers.assistant.get_llm", lambda: None)
    r = client.post("/api/assistant/ask", json={"question": "How did I do last month?"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["role"] == "assistant" and body["tool"] == "month_summary" and body["disclaimer"]
    assert body["math"] and all("label" in m for m in body["math"])
    msgs = client.get("/api/assistant/messages").json()
    assert [m["role"] for m in msgs] == ["user", "assistant"]
    row = db_session.query(models.ChatMessage).filter_by(role="assistant").one()
    assert row.source == "rules" and row.grounded == 1  # audit trail

    # another user sees nothing
    anon_client.post("/api/auth/logout")
    anon_client.post("/api/auth/signup", json={"email": "b@example.com", "name": "B", "password": "another long pass"})
    assert anon_client.get("/api/assistant/messages").json() == []


def test_clear_and_status(client, money, monkeypatch):
    monkeypatch.setattr("app.routers.assistant.get_llm", lambda: None)
    client.post("/api/assistant/ask", json={"question": "budgets?"})
    assert client.delete("/api/assistant/messages").status_code == 204
    assert client.get("/api/assistant/messages").json() == []
    assert client.get("/api/assistant/status").json()["mode"] == "rules"


def test_ask_requires_login(anon_client):
    assert anon_client.post("/api/assistant/ask", json={"question": "hi"}).status_code == 401
