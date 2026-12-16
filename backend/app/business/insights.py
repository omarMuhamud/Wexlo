"""Gap audit for Wexlo Business: every number is computed here from the ledger,
in integer cents, and each insight carries the steps that produced it.

The AI (later) only explains these results; it never invents a figure.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app import models
from app.business.ledger import CHART

# Kenya tax lines (checked Dec 2026: Deloitte Kenya tax highlights 2026, PwC tax summaries)
TOT_RATE_BP = 150  # 1.5% of gross receipts, in basis points
TOT_LOW = 1_000_000_00  # KES 1m a year, in cents
TOT_HIGH = 25_000_000_00  # KES 25m a year
VAT_LINE = 5_000_000_00  # VAT registration at KES 5m of taxable supplies in 12 months

INCOME = ("4000", "4100")
EXPENSES = tuple(c for c, _, t in CHART if t == "expense")
NAMES = {c: n for c, n, _ in CHART}
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
UNUSUAL_RATIO = 1.5  # a month this far above its own average is flagged
UNUSUAL_MIN = 2_000_00  # ... if it is also at least KES 2,000 above it


def kes(cents: int) -> str:
    """Whole shillings for reading (rounded half up); the data fields keep exact cents."""
    sign = "-" if cents < 0 else ""
    return f"{sign}KES {(abs(cents) + 50) // 100:,}"


def pct(part: int, whole: int) -> int:
    """Whole-number percent, rounded half up; 0 when there is nothing to divide by."""
    return (part * 100 * 2 + whole) // (whole * 2) if whole else 0


def payee(memo: str | None) -> str | None:
    """'Merchant Payment to 512345 - NAIVAS WESTLANDS' -> 'NAIVAS WESTLANDS'."""
    if not memo:
        return None
    m = re.search(r"(?:-\s*|\*{2,}\d*\s+)([A-Za-z][A-Za-z0-9 .&'/-]{2,})$", memo.strip())
    name = m.group(1).strip() if m else None
    if name and re.search(r"original conversation", name, re.I):
        name = None
    return name.upper() if name else None


@dataclass
class Insight:
    key: str
    title: str
    text: str
    level: str = "info"  # info | good | watch
    math: list[str] = field(default_factory=list)
    data: dict = field(default_factory=dict)


@dataclass
class Row:
    when: date
    code: str
    net: int  # natural direction: + grows the account
    memo: str | None


def _rows(db: Session, business_id: int, start: date | None, end: date | None) -> list[Row]:
    q = (
        db.query(models.JournalEntry.date, models.JournalEntry.memo, models.LedgerAccount.code,
                 models.LedgerAccount.type, models.JournalLine.debit_cents, models.JournalLine.credit_cents)
        .join(models.JournalLine, models.JournalLine.entry_id == models.JournalEntry.id)
        .join(models.LedgerAccount, models.LedgerAccount.id == models.JournalLine.account_id)
        .filter(models.JournalEntry.business_id == business_id)
    )
    if start:
        q = q.filter(models.JournalEntry.date >= start)
    if end:
        q = q.filter(models.JournalEntry.date <= end)
    out = []
    for when, memo, code, typ, dr, cr in q.all():
        # owner drawings is a contra-equity account: it grows with debits
        debit_normal = typ in ("asset", "expense") or code == "3100"
        net = int(dr) - int(cr) if debit_normal else int(cr) - int(dr)
        out.append(Row(when, code, net, memo))
    return out


def _month(d: date) -> str:
    return f"{d.year}-{d.month:02d}"


def _month_label(m: str) -> str:
    y, mo = m.split("-")
    return date(int(y), int(mo), 1).strftime("%b %Y")


def _complete_months(first: date, last: date) -> list[str]:
    """Months fully covered by [first, last]."""
    months = []
    d = date(first.year, first.month, 1)
    while d <= last:
        nxt = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
        if d >= first and nxt - timedelta(days=1) <= last:
            months.append(_month(d))
        d = nxt
    return months


def audit(db: Session, business: models.Business, start: date | None = None, end: date | None = None) -> dict:
    rows = _rows(db, business.id, start, end)
    if not rows:
        return {"business": business.name, "has_data": False, "insights": [],
                "message": "Upload an M-Pesa statement to see the audit."}
    first = start or min(r.when for r in rows)
    last = end or max(r.when for r in rows)
    days = (last - first).days + 1

    total = defaultdict(int)
    for r in rows:
        total[r.code] += r.net
    sales = sum(total[c] for c in INCOME)
    spending = sum(total[c] for c in EXPENSES)
    profit = sales - spending
    insights: list[Insight] = []

    # 0. Wexlo Shield: what KRA would see coming in, and how much of it is really sales
    from app.business import shield  # imports this module for kes()

    sh = shield.summary(db, business, start, end)
    if sh.get("has_data") and sh["money_in_cents"]:
        asks = len(sh["questions"])
        text = (f"KRA's data would show {kes(sh['money_in_cents'])} coming into your M-Pesa. "
                f"Wexlo has shown {kes(sh['not_income_cents'])} of it isn't income (your own transfers, loans, family, chama). ")
        text += (f"{asks} sender{'s' if asks != 1 else ''} need one answer each to explain the last {kes(sh['unexplained_cents'])}."
                 if asks or sh["unexplained_cents"] else "Every shilling is explained.")
        insights.append(Insight("shield", "What KRA would see", text, "watch" if sh["unexplained_cents"] else "good",
                                sh["math"], {"money_in_cents": sh["money_in_cents"], "not_income_cents": sh["not_income_cents"],
                                             "unexplained_cents": sh["unexplained_cents"], "questions": asks}))

    # 1. profit and daily profit
    daily_sales, daily_profit = sales // days, profit // days
    insights.append(Insight(
        "profit", "Profit",
        f"Over {days} days the business brought in {kes(sales)} and spent {kes(spending)}, "
        f"so it made {kes(profit)}: about {kes(daily_profit)} a day.",
        "good" if profit > 0 else "watch",
        [f"Sales and other income: {kes(sales)}", f"Spending: {kes(spending)}",
         f"Profit = {kes(sales)} - {kes(spending)} = {kes(profit)}",
         f"Per day = {kes(profit)} / {days} days = {kes(daily_profit)}"],
        {"days": days, "sales_cents": sales, "spending_cents": spending, "profit_cents": profit,
         "daily_sales_cents": daily_sales, "daily_profit_cents": daily_profit},
    ))

    # 2. where the money went
    by_cat = sorted(((c, total[c]) for c in EXPENSES if total[c] > 0), key=lambda x: -x[1])
    if by_cat:
        top = by_cat[0]
        insights.append(Insight(
            "spending", "Where the money went",
            f"The biggest cost is {NAMES[top[0]].lower()} at {kes(top[1])}, {pct(top[1], spending)}% of all spending.",
            "info",
            [f"{NAMES[c]}: {kes(v)} ({pct(v, spending)}%)" for c, v in by_cat],
            {"categories": [{"code": c, "name": NAMES[c], "cents": v, "percent": pct(v, spending)} for c, v in by_cat]},
        ))

    # 3. unsorted money: personal spending mixed in hides real profit
    review_out, review_in = total["6900"], total["4900"]
    drawings = total["3100"]
    if review_out or review_in or drawings:
        math = [f"Spending not yet sorted: {kes(review_out)} of {kes(spending)} ({pct(review_out, spending)}%)"]
        if review_in:
            math.append(f"Money in not yet sorted: {kes(review_in)}")
        if drawings:
            math.append(f"Marked as taken out for personal use: {kes(drawings)}")
        text = (f"{pct(review_out, spending)}% of spending ({kes(review_out)}) is not sorted yet. "
                "Until it is, profit is a guess: sort it once and Wexlo remembers each payee.") if review_out else \
               f"{kes(drawings)} was taken out for personal use in this period."
        insights.append(Insight("unsorted", "Business and personal money mixed", text,
                                "watch" if pct(review_out, spending) >= 20 else "info", math,
                                {"review_out_cents": review_out, "review_in_cents": review_in,
                                 "drawings_cents": drawings}))

    # 4. M-Pesa fees
    fees = total["6400"]
    if fees:
        monthly = fees * 30 // days
        insights.append(Insight(
            "fees", "M-Pesa and bank charges",
            f"Charges cost {kes(fees)}, about {kes(monthly)} a month or {kes(monthly * 12)} a year.",
            "watch" if sales and fees * 100 >= sales else "info",
            [f"Charges: {kes(fees)} over {days} days", f"A month = {kes(fees)} x 30 / {days} = {kes(monthly)}",
             f"Share of sales: {pct(fees, sales)}%"],
            {"fees_cents": fees, "monthly_cents": monthly},
        ))

    # 5. Fuliza
    fuliza_rows = [r for r in rows if r.code == "2300" and r.net > 0]
    if fuliza_rows:
        borrowed = sum(r.net for r in fuliza_rows)
        n_days = len({r.when for r in fuliza_rows})
        insights.append(Insight(
            "fuliza", "Fuliza borrowing",
            f"The business borrowed {kes(borrowed)} on Fuliza across {n_days} days. "
            "Regular Fuliza usually means cash runs short before sales come in.",
            "watch",
            [f"Fuliza borrowed: {kes(borrowed)}", f"Days with Fuliza: {n_days} of {days}"],
            {"borrowed_cents": borrowed, "days": n_days},
        ))

    # 6. turnover tax and the VAT line
    yearly = sales * 365 // days
    if yearly < TOT_LOW:
        tax_text = f"At this pace sales are about {kes(yearly)} a year, below the KES 1m turnover tax line."
        monthly_tot = 0
    elif yearly <= TOT_HIGH:
        monthly_tot = (sales * 30 // days) * TOT_RATE_BP // 10_000
        tax_text = (f"At this pace sales are about {kes(yearly)} a year, inside the turnover tax band. "
                    f"At 1.5% that is about {kes(monthly_tot)} a month to set aside.")
    else:
        monthly_tot = 0
        tax_text = (f"At this pace sales are about {kes(yearly)} a year, above KES 25m, so turnover tax no "
                    "longer applies: income tax and VAT do. Talk to a tax adviser.")
    math = [f"A year = {kes(sales)} x 365 / {days} days = {kes(yearly)}",
            "Turnover tax: 1.5% of sales for KES 1m to 25m a year"]
    if monthly_tot:
        math.append(f"A month of sales = {kes(sales * 30 // days)}; x 1.5% = {kes(monthly_tot)}")
    if yearly >= VAT_LINE:
        tax_text += " Sales are also over KES 5m a year: the business must register for VAT."
    math.append(f"VAT registration line: KES 5,000,000 a year ({'over' if yearly >= VAT_LINE else 'under'})")
    insights.append(Insight("tax", "Turnover tax and VAT", tax_text,
                            "watch" if yearly >= VAT_LINE or monthly_tot else "info", math,
                            {"yearly_sales_cents": yearly, "monthly_tot_cents": monthly_tot,
                             "over_vat_line": yearly >= VAT_LINE}))

    insights += trends(rows, first, last)
    from app.business.advice import actions  # here to avoid a circular import

    return {
        "actions": actions(db, business, rows, total, first, last, date.today()),
        "business": business.name, "has_data": True, "start": first, "end": last, "days": days,
        "insights": [i.__dict__ for i in insights],
        "note": "Estimates from the M-Pesa statement only: cash sales and bank money are not included yet.",
    }


def trends(rows: list[Row], first: date, last: date) -> list[Insight]:
    out: list[Insight] = []

    # busiest and slowest weekdays (average sales per weekday that appears in the period)
    sales_by_day = defaultdict(int)
    for r in rows:
        if r.code in INCOME:
            sales_by_day[r.when] += r.net
    if (last - first).days + 1 >= 14 and sales_by_day:
        counts = defaultdict(int)
        sums = defaultdict(int)
        d = first
        while d <= last:
            counts[d.weekday()] += 1
            sums[d.weekday()] += sales_by_day.get(d, 0)
            d += timedelta(days=1)
        avg = {w: sums[w] // counts[w] for w in counts}
        best, worst = max(avg, key=avg.get), min(avg, key=avg.get)
        if avg[best] > avg[worst]:
            out.append(Insight(
                "weekdays", "Busiest and slowest days",
                f"{WEEKDAYS[best]}s bring the most sales (about {kes(avg[best])}); "
                f"{WEEKDAYS[worst]}s the least (about {kes(avg[worst])}). Restock before {WEEKDAYS[best]}.",
                "info",
                [f"{WEEKDAYS[w]}: {kes(sums[w])} / {counts[w]} days = {kes(avg[w])}" for w in range(7) if w in avg],
                {"average_cents": {WEEKDAYS[w]: avg[w] for w in avg}},
            ))

    months = _complete_months(first, last)
    by_month: dict[str, dict[str, int]] = {m: defaultdict(int) for m in months}
    draws: dict[str, int] = defaultdict(int)
    for r in rows:
        m = _month(r.when)
        if m in by_month:
            by_month[m][r.code] += r.net
    if len(months) < 2:
        return out
    m0, m1 = months[0], months[-1]
    span = f"{_month_label(m0)} to {_month_label(m1)}"

    def sales_of(m):
        return sum(by_month[m][c] for c in INCOME)

    # cost creep: stock purchases growing faster than sales
    s0, s1 = sales_of(m0), sales_of(m1)
    c0, c1 = by_month[m0]["5000"], by_month[m1]["5000"]
    if s0 > 0 and c0 > 0:
        sales_g, cost_g = pct(s1 - s0, s0), pct(c1 - c0, c0)
        if cost_g - sales_g >= 10:
            out.append(Insight(
                "cost_creep", "Stock costs growing faster than sales",
                f"From {span}, stock purchases went up {cost_g}% while sales "
                + (f"only grew {sales_g}%. " if sales_g > 0 else "stayed flat. " if sales_g == 0 else f"fell {-sales_g}%. ")
                + "Margins are shrinking: check supplier prices or raise yours.",
                "watch",
                [f"Sales: {kes(s0)} -> {kes(s1)} ({sales_g:+d}%)",
                 f"Stock purchases: {kes(c0)} -> {kes(c1)} ({cost_g:+d}%)"],
                {"sales_growth_pct": sales_g, "cost_growth_pct": cost_g},
            ))

    # unusual jumps: the latest month far above that cost's own average
    for code in EXPENSES:
        if code == "6900" or (code == "5000" and any(i.key == "cost_creep" for i in out)):
            continue  # unsorted spending has its own card; stock growth is already covered
        earlier = [by_month[m][code] for m in months[:-1]]
        avg = sum(earlier) // len(earlier)
        latest = by_month[m1][code]
        if avg > 0 and latest >= avg * UNUSUAL_RATIO and latest - avg >= UNUSUAL_MIN:
            out.append(Insight(
                f"jump_{code}", f"{NAMES[code]} jumped",
                f"{NAMES[code]} was {kes(latest)} in {_month_label(m1)}, against a usual {kes(avg)}: "
                f"{pct(latest - avg, avg)}% more. Worth a look.",
                "watch",
                [f"Earlier months: " + ", ".join(f"{_month_label(m)} {kes(v)}" for m, v in zip(months[:-1], earlier)),
                 f"Average = {kes(avg)}; {_month_label(m1)} = {kes(latest)}"],
                {"code": code, "average_cents": avg, "latest_cents": latest},
            ))

    # top payees and how their totals move
    pay = defaultdict(lambda: defaultdict(int))
    for r in rows:
        m = _month(r.when)
        if r.code in EXPENSES and r.net > 0 and m in by_month and r.code != "6400":
            name = payee(r.memo)
            if name:
                pay[name][m] += r.net
    top = sorted(pay, key=lambda n: -sum(pay[n].values()))[:5]
    if top:
        math, data = [], []
        for n in top:
            a, b = pay[n].get(m0, 0), pay[n].get(m1, 0)
            change = f" ({pct(b - a, a):+d}%)" if a else ""
            math.append(f"{n}: {_month_label(m0)} {kes(a)} -> {_month_label(m1)} {kes(b)}{change}")
            data.append({"payee": n, "first_cents": a, "last_cents": b})
        lead = top[0]
        out.append(Insight("payees", "Who you pay most",
                           f"{lead.title()} is the biggest payee: {kes(sum(pay[lead].values()))} over {span}.",
                           "info", math, {"payees": data}))

    # owner draws vs profit, month by month
    rows_draw = []
    for m in months:
        prof = sales_of(m) - sum(by_month[m][c] for c in EXPENSES)
        draws[m] = by_month[m]["3100"]
        rows_draw.append((m, prof, draws[m]))
    over = [(m, p, d) for m, p, d in rows_draw if d > 0 and d > p]
    if over:
        m, p, d = over[-1]
        out.append(Insight(
            "draws", "Taking out more than the business makes",
            f"In {_month_label(m)} {kes(d)} was taken out for personal use while the business made {kes(p)}. "
            "That eats into stock money.",
            "watch",
            [f"{_month_label(m)}: profit {kes(p)}, taken out {kes(d)}" for m, p, d in rows_draw],
            {"months": [{"month": m, "profit_cents": p, "drawings_cents": d} for m, p, d in rows_draw]},
        ))
    return out
