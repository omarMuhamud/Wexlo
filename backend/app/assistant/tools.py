"""Finance tools for the AI accountant (M3).

Rule: the model never does math. Every number the assistant may say comes
out of one of these functions, computed in integer cents from the user's
own data, together with the steps (`facts`) that produced it. Each tool also
writes a plain-language `answer` from those facts, which is what the user
sees when no model is running or when a model's wording fails the
grounding check.
"""

from __future__ import annotations

import calendar
import re
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Callable

from sqlalchemy import func
from sqlalchemy.orm import Session

from app import models
from app.goal_engine import GoalInput, MathStep, build_plan, ceil_div, month_label, months_phrase, what_if
from app.money import month_bounds, previous_month
from app.routers.budgets import NON_SPENDING, spent_by_category_cents
from app.routers.goals import _category_avg, _goal_input, _tx_sum, monthly_net_history

CASH_TYPES = ("checking", "savings", "depository")
FIXED_BILLS = ("rent", "subscriptions", "utilities")  # same list as the Budgets screen
# Example growth rates for investing what-ifs. Assumptions, not predictions:
# the answer always says so.
EXAMPLE_RATES_BP = (0, 400, 700)  # basis points per year


@dataclass
class ToolResult:
    tool: str
    args: dict[str, Any]
    answer: str
    facts: list[MathStep] = field(default_factory=list)


class ToolError(ValueError):
    """Bad or missing arguments; the message is safe to show the user."""


# ---------- formatting (display only) ----------
def say(cents: int) -> str:
    """$1,234 when whole dollars, else $1,234.56. Negative as -$12."""
    sign = "-" if cents < 0 else ""
    c = abs(cents)
    if c % 100 == 0:
        return f"{sign}${c // 100:,}"
    return f"{sign}${c // 100:,}.{c % 100:02d}"


def _month_key(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def _month_name(month: str) -> str:
    y, m = (int(p) for p in month.split("-"))
    return f"{calendar.month_name[m]} {y}"


def resolve_month(month: str | None, today: date) -> str:
    """None -> this month. Accepts YYYY-MM, 'this month', 'last month'."""
    if not month or month.strip().lower() in ("this month", "current", "now"):
        return _month_key(today)
    m = month.strip().lower()
    if m in ("last month", "previous month"):
        return previous_month(_month_key(today))
    try:
        y, mo = (int(p) for p in m.split("-"))
        if 2000 <= y <= 2100 and 1 <= mo <= 12:
            return f"{y:04d}-{mo:02d}"
    except ValueError:
        pass
    raise ToolError("I couldn't tell which month you meant. Try something like \"last month\" or \"November\".")


def _in_progress(month: str, today: date) -> bool:
    return month == _month_key(today)


def _cents(amount: Any, what: str = "amount") -> int:
    try:
        d = Decimal(str(amount).replace(",", "").replace("$", "").strip())
    except Exception:
        raise ToolError(f"I need a dollar {what}, like $250.")
    if d <= 0 or d > Decimal("10000000"):
        raise ToolError(f"I need a dollar {what} above $0.")
    return int((d * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _user_categories(db: Session, user_id: int) -> list[str]:
    rows = (
        db.query(func.lower(models.Transaction.category))
        .join(models.Account)
        .filter(models.Account.user_id == user_id, models.Transaction.category.isnot(None))
        .distinct()
        .all()
    )
    return sorted(r[0] for r in rows if r[0] and r[0] not in NON_SPENDING)


SYNONYMS = {
    "food": "groceries", "grocery": "groceries", "eating out": "dining", "restaurants": "dining",
    "restaurant": "dining", "takeout": "dining", "gas": "transport", "uber": "transport",
    "transportation": "transport", "netflix": "subscriptions", "subscription": "subscriptions",
    "bills": "utilities", "electric": "utilities", "housing": "rent", "shopping": "shopping",
}


def match_category(name: str, categories: list[str]) -> str | None:
    n = name.strip().lower()
    if n in categories:
        return n
    if n in SYNONYMS and SYNONYMS[n] in categories:
        return SYNONYMS[n]
    for c in categories:
        if c.startswith(n) or n.startswith(c) or c.rstrip("s") == n.rstrip("s"):
            return c
    return None


def _goals(db: Session, user_id: int) -> list[models.Goal]:
    return db.query(models.Goal).filter_by(user_id=user_id).all()


def match_goal(name: str, goals: list[models.Goal]) -> models.Goal | None:
    n = name.strip().lower()
    for g in goals:
        if g.name.lower() == n:
            return g
    for g in goals:
        gl = g.name.lower()
        if n in gl or gl in n:
            return g
    words = {w for w in n.split() if len(w) > 2}
    for g in goals:
        if words & set(g.name.lower().split()):
            return g
    return None


def _cash_cents(db: Session, user_id: int) -> int:
    rows = db.query(models.Account).filter_by(user_id=user_id).all()
    return sum(a.balance_cents or 0 for a in rows if (a.type or "").lower() in CASH_TYPES)


# ---------- tools ----------
def month_summary(db: Session, user: models.User, today: date, month: str | None = None) -> ToolResult:
    m = resolve_month(month, today)
    income = _tx_sum(db, user.id, m, True)
    by_cat = spent_by_category_cents(db, user.id, m)
    spent = sum(by_cat.values())
    kept = income - spent
    name = _month_name(m) + (" so far" if _in_progress(m, today) else "")
    facts = [MathStep(f"Income, {name}", income), MathStep("Spending", spent), MathStep("Kept (income − spending)", kept)]
    if not income and not spent:
        return ToolResult("month_summary", {"month": m}, f"I don't see any transactions for {_month_name(m)}.", facts)
    top = sorted(by_cat.items(), key=lambda kv: -kv[1])[:3]
    for cat, c in top:
        facts.append(MathStep(f"Spent on {cat}", c))
    verb = "kept" if kept >= 0 else "overspent by"
    answer = f"In {name}, {say(income)} came in and you spent {say(spent)}, so you {verb} {say(abs(kept))}."
    if top:
        answer += " Your biggest categories were " + ", ".join(f"{c} ({say(v)})" for c, v in top) + "."
    return ToolResult("month_summary", {"month": m}, answer, facts)


def category_spending(db: Session, user: models.User, today: date, category: str = "", month: str | None = None) -> ToolResult:
    cats = _user_categories(db, user.id)
    cat = match_category(category or "", cats) if category else None
    if not cat:
        listed = ", ".join(cats) if cats else "none yet"
        raise ToolError(f"I couldn't find a \"{category}\" category. Your categories are: {listed}.")
    m = resolve_month(month, today)
    spent = spent_by_category_cents(db, user.id, m).get(cat, 0)
    prev = spent_by_category_cents(db, user.id, previous_month(m)).get(cat, 0)
    name = _month_name(m) + (" so far" if _in_progress(m, today) else "")
    facts = [MathStep(f"Spent on {cat}, {name}", spent)]
    if prev:
        facts.append(MathStep(f"Spent on {cat}, {_month_name(previous_month(m))}", prev))
    answer = f"You spent {say(spent)} on {cat} in {name}"
    if not _in_progress(m, today) and prev:
        diff = spent - prev
        answer += f", {say(abs(diff))} {'more' if diff > 0 else 'less'} than the {say(prev)} the month before." if diff else ", the same as the month before."
        if diff:
            facts.append(MathStep("Change", diff))
    else:
        answer += f". The month before you spent {say(prev)}." if prev else "."
    avg = _category_avg(db, user.id, cat, today)
    if avg is not None and avg not in (spent, prev):
        facts.append(MathStep(f"Your monthly average on {cat} (recent complete months)", avg))
        answer += f" Your recent monthly average is {say(avg)}."
    budget = db.query(models.Budget).filter_by(user_id=user.id, month=m).filter(func.lower(models.Budget.category) == cat).first()
    if budget:
        left = budget.limit_cents - spent
        facts += [MathStep("Budget", budget.limit_cents), MathStep("Left in budget" if left >= 0 else "Over budget by", abs(left))]
        answer += f" Your budget is {say(budget.limit_cents)}, so you have {say(left)} left." if left >= 0 else f" That's {say(-left)} over your {say(budget.limit_cents)} budget."
    return ToolResult("category_spending", {"category": cat, "month": m}, answer, facts)


def can_afford(db: Session, user: models.User, today: date, amount: Any = None, item: str | None = None) -> ToolResult:
    if amount in (None, ""):
        raise ToolError("How much does it cost? Ask me something like \"Can I afford a $1,200 laptop?\"")
    price = _cents(amount, "price")
    what = f"the {item.strip()} ({say(price)})" if item and item.strip() else say(price)
    cash = _cash_cents(db, user.id)
    history = monthly_net_history(db, user.id, today)
    plan = build_plan([_goal_input(g) for g in _goals(db, user.id)], history, today)
    facts = [MathStep("Price", price), MathStep("Cash in checking + savings", cash)]
    args = {"amount": price / 100, "item": item}

    if plan.capacity_cents is None:
        facts.append(MathStep("Months of history", value="0 complete months"))
        if price <= cash:
            ans = (f"You have {say(cash)} in checking and savings, so you could cover {what}. "
                   "I don't have a full month of history yet, so I can't tell how it would affect your goals.")
        else:
            ans = f"Not right now. {what} is more than the {say(cash)} you have in checking and savings."
        return ToolResult("can_afford", args, ans, facts)

    free = plan.capacity_cents - plan.total_required_cents
    facts += [
        MathStep(f"Avg monthly income − spending, {months_phrase(plan.capacity_months)}", plan.capacity_cents),
        MathStep("Your goals need per month", plan.total_required_cents),
        MathStep("Left over per month after goals", free),
    ]
    if free > 0 and price <= free:
        ans = (f"Yes. After the {say(plan.total_required_cents)} a month your goals need, you have about "
               f"{say(free)} a month left over on average, and {what} fits inside that.")
    elif price <= cash:
        if free > 0:
            n = ceil_div(price, free)
            facts.append(MathStep(f"Months to rebuild ({say(price)} ÷ {say(free)}, rounded up)", value=str(n)))
            ans = (f"It's a stretch. {what} is more than the {say(free)} a month you have left after goals, so it would come "
                   f"out of the {say(cash)} in checking and savings. At {say(free)} a month it would take {n} months to rebuild.")
        else:
            ans = (f"It's a stretch. You could pay for {what} from the {say(cash)} in checking and savings, but your goals already "
                   f"need {say(plan.total_required_cents)} a month, more than the {say(plan.capacity_cents)} you keep on average, "
                   "so it would set your goals back.")
    else:
        ans = f"Not right now. {what} is more than the {say(cash)} you have in checking and savings."
    return ToolResult("can_afford", args, ans, facts)


def goal_status(db: Session, user: models.User, today: date, goal: str | None = None) -> ToolResult:
    goals = _goals(db, user.id)
    if not goals:
        return ToolResult("goal_status", {}, "You don't have any goals yet. Add one on the Goals screen and I'll track it.", [])
    plan = build_plan([_goal_input(g) for g in goals], monthly_net_history(db, user.id, today), today)
    if goal:
        g = match_goal(goal, goals)
        if not g:
            raise ToolError(f"I couldn't find a goal called \"{goal}\". Your goals are: {', '.join(x.name for x in goals)}.")
        gp = next(p for p in plan.goals if p.id == g.id)
        facts = list(gp.math)
        due = month_label(g.target_date)
        if gp.status == "done":
            ans = f"{g.name} is fully funded. Nice work."
        elif gp.status == "on_track":
            ans = f"{g.name} is on track. You need {say(gp.required_monthly_cents)} a month for {gp.months_left} months to reach {say(g.target_cents)} by {due}."
        elif gp.status == "overdue":
            ans = f"{g.name} was due {due} and still needs {say(gp.remaining_cents)}. Pick a new date on the Goals screen."
        elif gp.projected_date:
            land = month_label(gp.projected_date)
            if land == due:  # finishes later in the due month: name the exact date it misses
                due = f"{g.target_date.strftime('%b')} {g.target_date.day}, {g.target_date.year}"
                facts.append(MathStep("Due", value=due))
                when = f"in {land}, after the {due} target"
            else:
                when = f"in {land} instead of {due}"
            ans = (f"{g.name} is at risk. It needs {say(gp.required_monthly_cents)} a month, but after earlier goals your savings can fund "
                   f"{say(gp.allocated_monthly_cents)}, so it would land {when}.")
        else:
            ans = (f"{g.name} is at risk. It needs {say(gp.required_monthly_cents)} a month, and earlier goals already use all of the "
                   "money you keep each month.")
        return ToolResult("goal_status", {"goal": g.name}, ans, facts)

    facts = list(plan.math)
    risky = [p for p in plan.goals if p.status in ("at_risk", "overdue")]
    n = len(goals)
    if plan.capacity_cents is None:
        ans = f"You have {n} goal{'s' if n != 1 else ''} needing {say(plan.total_required_cents)} a month in total. I need a full month of transactions before I can say whether that fits."
    elif plan.shortfall_cents:
        ans = (f"Your {n} goals need {say(plan.total_required_cents)} a month, but you keep about {say(plan.capacity_cents)}. "
               f"That's {say(plan.shortfall_cents)} short, so the earliest goals get funded first.")
    else:
        ans = f"All {n} goals fit. They need {say(plan.total_required_cents)} a month and you keep about {say(plan.capacity_cents)}."
    if risky:
        parts = []
        for p in risky:
            g = next(x for x in goals if x.id == p.id)
            parts.append(f"{p.name} (lands {month_label(p.projected_date)}, not {month_label(g.target_date)})" if p.projected_date else p.name)
        ans += " At risk: " + "; ".join(parts) + "."
    return ToolResult("goal_status", {}, ans, facts)


def goal_what_if(db: Session, user: models.User, today: date, goal: str = "", monthly: Any = None) -> ToolResult:
    goals = _goals(db, user.id)
    g = match_goal(goal or "", goals) if goal else (goals[0] if len(goals) == 1 else None)
    if not g:
        names = ", ".join(x.name for x in goals) or "none yet"
        raise ToolError(f"Which goal? Your goals are: {names}.")
    if monthly in (None, ""):
        raise ToolError(f"How much a month would you put toward {g.name}?")
    cents = _cents(monthly, "monthly amount")
    w = what_if(_goal_input(g), cents, today)
    facts = list(w.math)
    due = month_label(g.target_date)
    if w.months == 0:
        ans = f"{g.name} is already fully funded."
    elif w.finish is None:
        ans = f"At {say(cents)} a month, {g.name} would never finish."
    else:
        when = month_label(w.finish)
        if w.on_time:
            ans = f"At {say(cents)} a month, you'd finish {g.name} in {w.months} months ({when}), on time for {due}."
        else:
            late = (w.finish.year - g.target_date.year) * 12 + (w.finish.month - g.target_date.month)
            facts.append(MathStep("Months late", value=str(late)))
            ans = f"At {say(cents)} a month, you'd finish {g.name} in {w.months} months ({when}), {late} months after {due}."
    return ToolResult("goal_what_if", {"goal": g.name, "monthly": cents / 100}, ans, facts)


def budgets_status(db: Session, user: models.User, today: date, month: str | None = None) -> ToolResult:
    m = resolve_month(month, today)
    budgets = db.query(models.Budget).filter_by(user_id=user.id, month=m).all()
    if not budgets:
        return ToolResult("budgets_status", {"month": m}, f"You don't have budgets for {_month_name(m)}. Add some on the Budgets screen.", [])
    spent = spent_by_category_cents(db, user.id, m)
    facts, over, tight = [], [], []
    for b in sorted(budgets, key=lambda x: x.category):
        s = spent.get(b.category.lower(), 0)
        facts.append(MathStep(f"{b.category}: spent of {say(b.limit_cents)}", s))
        if s > b.limit_cents:
            over.append(f"{b.category} ({say(s)} of {say(b.limit_cents)})")
        elif b.limit_cents and s * 100 >= b.limit_cents * 90 and b.category.lower() not in FIXED_BILLS:
            tight.append(f"{b.category} ({say(b.limit_cents - s)} left)")
    ok = len(budgets) - len(over)
    name = _month_name(m) + (" so far" if _in_progress(m, today) else "")
    ans = f"In {name}, {ok} of {len(budgets)} budgets are within their limit."
    if over:
        ans += " Over: " + ", ".join(over) + "."
    if tight:
        ans += " Close to the limit: " + ", ".join(tight) + "."
    return ToolResult("budgets_status", {"month": m}, ans, facts)


def largest_expenses(db: Session, user: models.User, today: date, month: str | None = None, category: str | None = None, limit: Any = 5) -> ToolResult:
    m = resolve_month(month, today)
    start, end = month_bounds(m)
    try:
        n = max(1, min(int(limit or 5), 10))
    except (TypeError, ValueError):
        n = 5
    q = (
        db.query(models.Transaction)
        .join(models.Account)
        .filter(models.Account.user_id == user.id, models.Transaction.date.between(start, end),
                models.Transaction.amount_cents < 0,
                func.coalesce(func.lower(models.Transaction.category), "").notin_(NON_SPENDING))
    )
    cat = None
    if category:
        cat = match_category(category, _user_categories(db, user.id))
        if not cat:
            raise ToolError(f"I couldn't find a \"{category}\" category.")
        q = q.filter(func.lower(models.Transaction.category) == cat)
    rows = q.order_by(models.Transaction.amount_cents.asc(), models.Transaction.date.desc()).limit(n).all()
    args = {"month": m, "category": cat, "limit": n}
    if not rows:
        return ToolResult("largest_expenses", args, f"I don't see any spending{' on ' + cat if cat else ''} in {_month_name(m)}.", [])
    facts = [MathStep(f"{t.merchant or t.description or 'Unknown'}, {t.date.strftime('%b')} {t.date.day}", -t.amount_cents) for t in rows]
    items = [f"{t.merchant or t.description or 'Unknown'} {say(-t.amount_cents)}" for t in rows]
    ans = f"Your biggest {cat + ' ' if cat else ''}expenses in {_month_name(m)}: " + ", ".join(items) + "."
    return ToolResult("largest_expenses", args, ans, facts)


def _future_value(monthly_cents: int, months: int, rate_bp: int) -> int:
    """Monthly contributions at the end of each month, compounded monthly."""
    r = Decimal(rate_bp) / Decimal(10000) / Decimal(12)
    total = Decimal(0)
    for _ in range(months):
        total = total * (1 + r) + monthly_cents
    return int(total.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def invest_what_if(db: Session, user: models.User, today: date, monthly: Any = None, years: Any = 10) -> ToolResult:
    if monthly in (None, ""):
        raise ToolError("How much a month would you invest? Try \"What if I invest $200 a month?\"")
    cents = _cents(monthly, "monthly amount")
    try:
        y = int(years or 10)
    except (TypeError, ValueError):
        y = 10
    y = max(1, min(y, 50))
    months = y * 12
    put_in = cents * months
    facts = [MathStep("Per month", cents), MathStep("Years", value=str(y)), MathStep(f"You put in ({say(cents)} × {months} months)", put_in)]
    results = {}
    for bp in EXAMPLE_RATES_BP[1:]:
        fv = _future_value(cents, months, bp)
        results[bp] = fv
        facts.append(MathStep(f"If it grew {bp // 100}% a year (example rate, compounded monthly)", fv))
    lo, hi = EXAMPLE_RATES_BP[1], EXAMPLE_RATES_BP[2]
    ans = (f"Investing {say(cents)} a month for {y} years means putting in {say(put_in)}. "
           f"If it grew {hi // 100}% a year it would be about {say(results[hi])}; at {lo // 100}% a year, about {say(results[lo])}. "
           "These rates are examples, not predictions: investments can lose money, and this is general education, not investment advice.")
    return ToolResult("invest_what_if", {"monthly": cents / 100, "years": y}, ans, facts)


# ---------- registry ----------
TOOLS: dict[str, Callable[..., ToolResult]] = {
    "month_summary": month_summary,
    "category_spending": category_spending,
    "can_afford": can_afford,
    "goal_status": goal_status,
    "goal_what_if": goal_what_if,
    "budgets_status": budgets_status,
    "largest_expenses": largest_expenses,
    "invest_what_if": invest_what_if,
}

_MONTH = {"type": "string", "description": "YYYY-MM, or omit for this month"}
TOOL_SPECS = [
    {"name": "month_summary", "description": "Income, spending and money kept for a month, with top categories.",
     "parameters": {"type": "object", "properties": {"month": _MONTH}}},
    {"name": "category_spending", "description": "How much the user spent in one category (e.g. groceries, dining) in a month, vs last month, average and budget.",
     "parameters": {"type": "object", "properties": {"category": {"type": "string"}, "month": _MONTH}, "required": ["category"]}},
    {"name": "can_afford", "description": "Whether the user can afford a purchase of a given dollar amount, considering cash and goals.",
     "parameters": {"type": "object", "properties": {"amount": {"type": "number", "description": "price in dollars"}, "item": {"type": "string"}}, "required": ["amount"]}},
    {"name": "goal_status", "description": "Progress and risk for savings goals. Pass goal to ask about one goal; omit for all.",
     "parameters": {"type": "object", "properties": {"goal": {"type": "string"}}}},
    {"name": "goal_what_if", "description": "When a goal would finish if the user saved a given dollar amount per month.",
     "parameters": {"type": "object", "properties": {"goal": {"type": "string"}, "monthly": {"type": "number"}}, "required": ["goal", "monthly"]}},
    {"name": "budgets_status", "description": "Which budgets are within limit, close, or over for a month.",
     "parameters": {"type": "object", "properties": {"month": _MONTH}}},
    {"name": "largest_expenses", "description": "The biggest individual purchases in a month, optionally in one category.",
     "parameters": {"type": "object", "properties": {"month": _MONTH, "category": {"type": "string"}, "limit": {"type": "integer"}}}},
    {"name": "invest_what_if", "description": "What investing a monthly dollar amount for some years could grow to at example rates.",
     "parameters": {"type": "object", "properties": {"monthly": {"type": "number"}, "years": {"type": "integer"}}, "required": ["monthly"]}},
]


def run_tool(name: str, args: dict[str, Any], db: Session, user: models.User, today: date) -> ToolResult:
    fn = TOOLS.get(name)
    if not fn:
        raise ToolError("I can't answer that kind of question yet.")
    allowed = {p for spec in TOOL_SPECS if spec["name"] == name for p in spec["parameters"]["properties"]}
    clean = {k: v for k, v in (args or {}).items() if k in allowed and v not in (None, "")}
    return fn(db, user, today, **clean)


_GENERIC = {"fund", "goal", "savings", "saving", "the", "for", "new", "my"}


def match_goal_name(question: str, goal_names: list[str]) -> str | None:
    """Find a goal named in free text: whole name first, then a distinctive word."""
    q = question.lower()
    for n in goal_names:
        if n.lower() in q:
            return n
    for n in goal_names:
        words = [w for w in n.lower().split() if len(w) > 2 and w not in _GENERIC]
        if any(re.search(rf"\b{re.escape(w)}", q) for w in words):
            return n
    return None
