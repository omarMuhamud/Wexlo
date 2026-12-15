"""Goal engine (M2). Pure functions, integer cents only, no I/O.

Every result carries `math`: the steps that produced it, so the UI (and
later the AI accountant) can show its work instead of asserting numbers.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta


@dataclass
class MathStep:
    label: str
    cents: int | None = None
    value: str | None = None  # non-money values: "7 months", "Aug 2027"


@dataclass
class GoalInput:
    id: int
    name: str
    target_cents: int
    saved_cents: int
    target_date: date
    created: date


@dataclass
class GoalPlan:
    id: int
    name: str
    remaining_cents: int
    months_left: int
    required_monthly_cents: int  # what it takes to hit the date
    allocated_monthly_cents: int  # what your capacity can fund (earliest goals first)
    status: str  # done | on_track | at_risk | overdue
    expected_saved_cents: int  # where a straight-line plan says you'd be today
    pace_cents: int  # saved - expected: + ahead, - behind
    projected_date: date | None  # finish date at the allocated amount
    math: list[MathStep] = field(default_factory=list)


@dataclass
class Plan:
    capacity_cents: int | None  # avg monthly (income - spending), None if no history
    capacity_months: int
    total_required_cents: int
    shortfall_cents: int  # required beyond capacity (0 if it all fits)
    goals: list[GoalPlan]
    math: list[MathStep] = field(default_factory=list)


def ceil_div(a: int, b: int) -> int:
    return -(-a // b)


def months_left(today: date, target: date) -> int:
    """Monthly contributions left, counting this month. 0 if the date has passed."""
    if target < today:
        return 0
    return max(1, (target.year - today.year) * 12 + (target.month - today.month))


def add_months(d: date, n: int) -> date:
    y, m = divmod(d.month - 1 + n, 12)
    return date(d.year + y, m + 1, 1)


def months_phrase(n: int) -> str:
    return "last month" if n == 1 else f"last {n} months"


def month_label(d: date) -> str:
    return d.strftime("%b %Y")


def capacity(monthly_net_cents: list[int]) -> int | None:
    """Average of past months' (income - spending), floored. None with no history."""
    if not monthly_net_cents:
        return None
    return sum(monthly_net_cents) // len(monthly_net_cents)


def expected_saved(g: GoalInput, today: date) -> int:
    """Straight line from 0 at creation to target at the target date."""
    total_days = (g.target_date - g.created).days
    if total_days <= 0:
        return g.target_cents
    elapsed = min(max((today - g.created).days, 0), total_days)
    return g.target_cents * elapsed // total_days


def build_plan(goals: list[GoalInput], monthly_net_cents: list[int], today: date) -> Plan:
    cap = capacity(monthly_net_cents)
    ordered = sorted(goals, key=lambda g: (g.target_date, g.id))
    budget = cap if cap is not None else None
    plans: list[GoalPlan] = []
    total_required = 0

    for g in ordered:
        remaining = max(0, g.target_cents - g.saved_cents)
        ml = months_left(today, g.target_date)
        expected = expected_saved(g, today)
        math = [
            MathStep("Target", g.target_cents),
            MathStep("Saved so far", g.saved_cents),
            MathStep("Remaining", remaining),
        ]
        if remaining == 0:
            plans.append(GoalPlan(g.id, g.name, 0, ml, 0, 0, "done", expected, g.saved_cents - expected, today, math))
            continue
        if ml == 0:
            math.append(MathStep("Target date", value=f"{month_label(g.target_date)} (passed)"))
            plans.append(GoalPlan(g.id, g.name, remaining, 0, remaining, 0, "overdue", expected,
                                  g.saved_cents - expected, None, math))
            total_required += remaining
            continue

        required = ceil_div(remaining, ml)
        total_required += required
        math += [MathStep("Months left", value=str(ml)), MathStep(f"Needed per month ({fmt_div(remaining, ml)})", required)]

        if budget is None:
            allocated = required  # no history yet: assume the plan, flag nothing
        else:
            allocated = max(0, min(required, budget))
            budget -= allocated

        if allocated >= required:
            status, projected = "on_track", add_months(today, ml - 1) if ml > 1 else today
        elif allocated > 0:
            status = "at_risk"
            n = ceil_div(remaining, allocated)
            projected = add_months(today, n - 1)
            math += [MathStep("Your capacity can fund", allocated),
                     MathStep(f"At that pace ({money(remaining)} ÷ {money(allocated)}, rounded up)", value=f"{n} months → {month_label(projected)}")]
        else:
            status, projected = "at_risk", None
            math.append(MathStep("Your capacity can fund", 0))
        plans.append(GoalPlan(g.id, g.name, remaining, ml, required, allocated, status, expected,
                              g.saved_cents - expected, projected, math))

    plan_math: list[MathStep] = []
    if cap is not None:
        plan_math += [MathStep(f"Avg monthly income − spending, {months_phrase(len(monthly_net_cents))}", cap),
                      MathStep("All goals need per month", total_required)]
    shortfall = max(0, total_required - cap) if cap is not None else 0
    if shortfall:
        plan_math.append(MathStep("Short by", shortfall))
    return Plan(cap, len(monthly_net_cents), total_required, shortfall, plans, plan_math)


def money(cents: int) -> str:
    """Display only, in the working currency."""
    from app.currency import money as _money
    return _money(cents)


def fmt_div(cents: int, n: int) -> str:
    return f"{money(cents)} ÷ {n}"


@dataclass
class WhatIf:
    monthly_cents: int
    months: int | None
    finish: date | None
    on_time: bool | None
    projection: list[tuple[date, int]]  # month start -> saved cents
    math: list[MathStep]


def what_if(g: GoalInput, monthly_cents: int, today: date, extra_cents: int = 0, extra_label: str | None = None) -> WhatIf:
    """Finish date if you put `monthly_cents` (+ `extra_cents`, e.g. a category cut) in every month."""
    monthly = monthly_cents + extra_cents
    remaining = max(0, g.target_cents - g.saved_cents)
    math = [MathStep("Remaining", remaining), MathStep("Per month", monthly_cents)]
    if extra_cents:
        math.append(MathStep(extra_label or "Freed up", extra_cents))
        math.append(MathStep("Total per month", monthly))
    if remaining == 0:
        return WhatIf(monthly, 0, today, True, [(today, g.saved_cents)], math)
    if monthly <= 0:
        return WhatIf(monthly, None, None, False, [(today, g.saved_cents)], math + [MathStep("At $0/month", value="never")])
    n = ceil_div(remaining, monthly)
    finish = add_months(today, n - 1)
    on_time = finish <= g.target_date
    math.append(MathStep(f"Months ({money(remaining)} ÷ {money(monthly)}, rounded up)", value=str(n)))
    math.append(MathStep("Finish", value=month_label(finish)))
    # Point 0 is today; point i is the last day of the i-th month of saving,
    # so the final point falls inside the reported finish month.
    points = [(today, g.saved_cents)]
    saved = g.saved_cents
    for i in range(1, n + 1):
        saved = min(g.target_cents, saved + monthly)
        points.append((add_months(today, i) - timedelta(days=1), saved))
    return WhatIf(monthly, n, finish, on_time, points, math)
