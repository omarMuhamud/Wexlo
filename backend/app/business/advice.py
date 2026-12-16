"""What to do about it: the audit's findings turned into actions with a KES figure.

Three kinds: "save" (money the business could keep each month), "warn" (a trend going the wrong way)
and "edge" (something to use). Every amount is computed here from the ledger, with its steps;
estimates say so. Nothing here moves money.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app import models
from app.business import cash, debtors
from app.business.insights import (EXPENSES, INCOME, NAMES, Row, WEEKDAYS, _complete_months, _month,
                                   _month_label, kes, payee, pct)

MIN_SAVING = 1_000_00  # don't suggest saving less than KES 1,000 a month
DECLINE_MIN_PCT = 10  # a 3-week slide must lose at least this much


@dataclass
class Action:
    key: str
    kind: str  # save | warn | edge
    title: str
    text: str
    monthly_cents: int = 0  # money at stake each month (0 when it isn't a monthly amount)
    math: list[str] = field(default_factory=list)


def _scale(amount: int, num: int, den: int) -> int:
    """amount x num / den, rounded half up, in integer cents."""
    return (amount * num * 2 + den) // (den * 2) if den else 0


def sales_slide(rows: list[Row], last: date) -> Action | None:
    """Sales falling three weeks in a row (7-day blocks ending on the last day)."""
    weeks = []
    for k in range(3, -1, -1):
        end = last - timedelta(days=7 * k)
        start = end - timedelta(days=6)
        weeks.append(sum(r.net for r in rows if r.code in INCOME and start <= r.when <= end))
    if min(rows, key=lambda r: r.when).when > last - timedelta(days=27):
        return None  # needs four full weeks
    w1, w2, w3, w4 = weeks
    if not (w1 > w2 > w3 > w4) or pct(w1 - w4, w1) < DECLINE_MIN_PCT:
        return None
    gap = w1 - w4
    monthly = _scale(gap, 30, 7)
    return Action(
        "sales_slide", "warn", "Sales have fallen three weeks in a row",
        f"Weekly sales went from {kes(w1)} to {kes(w4)}, down {pct(gap, w1)}%. If it stays there, that is about "
        f"{kes(monthly)} less a month. Check what changed: stock running out, a new competitor, prices, or the season.",
        monthly,
        [f"Week by week (latest last): " + ", ".join(kes(w) for w in weeks),
         f"Drop = {kes(w1)} - {kes(w4)} = {kes(gap)} a week",
         f"A month = {kes(gap)} x 30 / 7 = {kes(monthly)}"],
    )


def cost_creep(by_month: dict[str, dict[str, int]], months: list[str]) -> Action | None:
    """Stock bought growing faster than sales: the extra over what sales growth explains."""
    m0, m1 = months[0], months[-1]
    s0 = sum(by_month[m0][c] for c in INCOME)
    s1 = sum(by_month[m1][c] for c in INCOME)
    c0, c1 = by_month[m0]["5000"], by_month[m1]["5000"]
    if s0 <= 0 or c0 <= 0:
        return None
    expected = _scale(c0, s1, s0)
    extra = c1 - expected
    if extra < MIN_SAVING or pct(extra, expected) < 10:
        return None
    return Action(
        "stock_margin", "save", "Get stock costs back in line with sales",
        f"In {_month_label(m1)} stock cost {kes(extra)} more than your sales growth explains. Either supplier prices "
        f"went up or more stock is sitting unsold. Bringing it back in line keeps about {kes(extra)} a month: "
        "compare two suppliers on your top items, or raise prices on the items that went up.",
        extra,
        [f"{_month_label(m0)}: sales {kes(s0)}, stock {kes(c0)} ({pct(c0, s0)}% of sales)",
         f"{_month_label(m1)}: sales {kes(s1)}, stock {kes(c1)} ({pct(c1, s1)}% of sales)",
         f"At the old ratio stock would be {kes(c0)} x {kes(s1)} / {kes(s0)} = {kes(expected)}",
         f"Extra = {kes(c1)} - {kes(expected)} = {kes(extra)}"],
    )


def payee_creep(rows: list[Row], by_month: dict[str, dict[str, int]], months: list[str],
                skip: tuple[str, ...] = ()) -> list[Action]:
    """A supplier or bill growing much faster than sales."""
    m0, m1 = months[0], months[-1]
    s0 = sum(by_month[m0][c] for c in INCOME)
    s1 = sum(by_month[m1][c] for c in INCOME)
    if s0 <= 0:
        return []
    pay: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    code_of: dict[str, str] = {}
    for r in rows:
        m = _month(r.when)
        if r.code in EXPENSES and r.code not in ("6400", "6900", "6100", *skip) and r.net > 0 and m in (m0, m1):
            name = payee(r.memo)
            if name:
                pay[name][m] += r.net
                code_of[name] = r.code
    out = []
    for name, by in pay.items():
        a, b = by.get(m0, 0), by.get(m1, 0)
        if a <= 0:
            continue
        expected = _scale(a, s1, s0)
        extra = b - expected
        if extra >= max(MIN_SAVING * 2, a * 15 // 100):
            out.append(Action(
                f"payee_{name}", "save", f"{name.title()} is costing more",
                f"You paid {name.title()} {kes(b)} in {_month_label(m1)} against {kes(a)} in {_month_label(m0)}, "
                f"{kes(extra)} more than your sales growth explains. Ask for their price list, or get one quote "
                "from another supplier before the next order.",
                extra,
                [f"{_month_label(m0)}: {kes(a)}; {_month_label(m1)}: {kes(b)}",
                 f"Sales: {kes(s0)} -> {kes(s1)}",
                 f"In line with sales = {kes(a)} x {kes(s1)} / {kes(s0)} = {kes(expected)}",
                 f"Extra = {kes(b)} - {kes(expected)} = {kes(extra)} ({NAMES[code_of[name]].lower()})"],
            ))
    return sorted(out, key=lambda x: -x.monthly_cents)[:3]


def fees_action(total: dict[str, int], days: int) -> Action | None:
    fees = total["6400"]
    monthly = _scale(fees, 30, days)
    if monthly < MIN_SAVING:
        return None
    return Action(
        "fees", "save", "Cut M-Pesa charges",
        f"Charges cost about {kes(monthly)} a month ({kes(monthly * 12)} a year). Pay suppliers in fewer, larger "
        "payments, and use a Till or Paybill instead of sending money to a phone where the supplier has one. "
        "Wexlo will show which payments carried the biggest charges once it has a few more weeks of data.",
        0,  # the saving depends on the tariff and how the business pays: not claimed as a figure
        [f"Charges: {kes(fees)} over {days} days", f"A month = {kes(fees)} x 30 / {days} = {kes(monthly)}"],
    )


def debts_action(db: Session, business: models.Business, today: date) -> Action | None:
    book = debtors.book(db, business, today)
    late = book["buckets"]["61-90 days"] + book["buckets"]["Over 90 days"]
    if late < MIN_SAVING:
        return None
    oldest = [c for c in book["customers"] if c["days_outstanding"] > 60 and c["owed_cents"] > 0]
    names = ", ".join(c["name"] for c in oldest[:3])
    return Action(
        "old_debts", "warn", "Old debts are holding your stock money",
        f"{kes(late)} has been owed for more than 60 days ({names}). The older a debt, the less likely it is paid. "
        "Send the reminders from the Debtors page this week, and pause new credit for anyone past 60 days.",
        0,
        [f"61-90 days: {kes(book['buckets']['61-90 days'])}", f"Over 90 days: {kes(book['buckets']['Over 90 days'])}",
         f"Total owed by all customers: {kes(book['total_cents'])}"],
    )


def till_action(db: Session, business_id: int) -> Action | None:
    h = cash.history(db, business_id)
    if h["short_days"] < 2:
        return None
    monthly = _scale(h["short_total_cents"], 30, max(h["checked_days"], 1))
    return Action(
        "till_short", "warn", "The till keeps coming up short",
        f"The till was short on {h['short_days']} of {h['checked_days']} days, {kes(h['short_total_cents'])} in total, "
        f"about {kes(monthly)} a month at this rate. First check for cash sales or payments that weren't entered; "
        "if it continues, count the till at each shift change so you know when it happens.",
        monthly,
        [f"Short days: {h['short_days']} of {h['checked_days']}", f"Short in total: {kes(h['short_total_cents'])}",
         f"A month = {kes(h['short_total_cents'])} x 30 / {h['checked_days']} days = {kes(monthly)}"],
    )


def best_day_edge(rows: list[Row], first: date, last: date) -> Action | None:
    if (last - first).days + 1 < 28:
        return None
    sums, counts = defaultdict(int), defaultdict(int)
    per_day = defaultdict(int)
    for r in rows:
        if r.code in INCOME:
            per_day[r.when] += r.net
    d = first
    while d <= last:
        sums[d.weekday()] += per_day.get(d, 0)
        counts[d.weekday()] += 1
        d += timedelta(days=1)
    avg = {w: sums[w] // counts[w] for w in counts}
    overall = sum(sums.values()) // sum(counts.values())
    best = max(avg, key=avg.get)
    if overall <= 0 or pct(avg[best] - overall, overall) < 25:
        return None
    before = WEEKDAYS[(best - 1) % 7]
    return Action(
        "best_day", "edge", f"Be fully stocked for {WEEKDAYS[best]}s",
        f"{WEEKDAYS[best]}s sell {pct(avg[best] - overall, overall)}% more than an average day "
        f"({kes(avg[best])} against {kes(overall)}). Restock on {before} and have extra hands on {WEEKDAYS[best]}: "
        "an empty shelf on your best day is the most expensive one.",
        0,
        [f"{WEEKDAYS[best]} average: {kes(sums[best])} / {counts[best]} = {kes(avg[best])}",
         f"All days: {kes(sum(sums.values()))} / {sum(counts.values())} = {kes(overall)}"],
    )


def actions(db: Session, business: models.Business, rows: list[Row], total: dict[str, int],
            first: date, last: date, today: date) -> dict:
    found: list[Action | None] = [sales_slide(rows, last)]
    months = _complete_months(first, last)
    if len(months) >= 2:
        by_month: dict[str, dict[str, int]] = {m: defaultdict(int) for m in months}
        for r in rows:
            m = _month(r.when)
            if m in by_month:
                by_month[m][r.code] += r.net
        stock = cost_creep(by_month, months)
        found.append(stock)
        # a stock supplier's rise is already inside the stock figure: don't count it twice
        found += payee_creep(rows, by_month, months, skip=("5000",) if stock else ())
    found += [fees_action(total, (last - first).days + 1), debts_action(db, business, today),
              till_action(db, business.id), best_day_edge(rows, first, last)]
    acts = [a for a in found if a]
    order = {"warn": 0, "save": 1, "edge": 2}
    acts.sort(key=lambda a: (order[a.kind], -a.monthly_cents))
    saving = sum(a.monthly_cents for a in acts if a.kind == "save")
    headline = (f"Wexlo found about {kes(saving)} a month the business could keep." if saving
                else "No clear savings yet. More weeks of data make these sharper.")
    return {"headline": headline, "monthly_saving_cents": saving, "items": [a.__dict__ for a in acts]}
