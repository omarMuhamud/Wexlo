"""Daily advisor numbers for Wexlo Business: cash now, a 30-day cash forecast,
how much the owner can safely take today, and how much to keep for restocking.

Everything is integer cents from the books and the statements' own balances.
Each result lists its math so the owner can check it.
"""

from __future__ import annotations

import calendar
from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app import models
from app.business.insights import EXPENSES, INCOME, TOT_HIGH, TOT_LOW, TOT_RATE_BP, WEEKDAYS, _rows, kes

WINDOW_DAYS = 56  # learn the pattern from the last 8 weeks of the books
MIN_DAYS = 14  # less than two weeks is too little to forecast from
HORIZON = 30
BUFFER_DAYS = 7  # keep a week of running costs untouched
RESTOCK_DAYS = 14  # keep two weeks of stock money aside
FIXED = ("5000", "6000", "6100")  # stock, rent and wages are scheduled, not averaged into running costs
TOT_DUE_DAY = 20  # turnover tax for a month is due on the 20th of the next month


def cash_now(db: Session, business_id: int) -> tuple[date, int] | None:
    """The real M-Pesa balance at the end of the newest statement uploaded."""
    imp = (db.query(models.StatementImport)
           .filter(models.StatementImport.business_id == business_id,
                   models.StatementImport.closing_balance_cents.isnot(None),
                   models.StatementImport.period_end.isnot(None))
           .order_by(models.StatementImport.period_end.desc(), models.StatementImport.id.desc())
           .first())
    return (imp.period_end, int(imp.closing_balance_cents)) if imp else None


def _monthly_day(d: date, day: int) -> bool:
    last = calendar.monthrange(d.year, d.month)[1]
    return d.day == min(day, last)


def _staff_due(staff: list[models.Staff], d: date) -> int:
    total = 0
    for s in staff:
        if s.pay_period == "daily":
            total += s.pay_cents
        elif s.pay_period == "weekly" and d.weekday() == (s.pay_day if s.pay_day is not None else 5):
            total += s.pay_cents
        elif s.pay_period == "monthly" and _monthly_day(d, s.pay_day or 31):
            total += s.pay_cents
    return total


def advisor(db: Session, business: models.Business, horizon: int = HORIZON) -> dict:
    pos = cash_now(db, business.id)
    if pos is None:
        return {"has_data": False, "message": "Upload an M-Pesa statement to see today's numbers."}
    as_of, mpesa = pos
    from app.business.cash import till_now  # avoid an import cycle at module load

    till = till_now(db, business.id)
    cash = mpesa + (till[1] if till else 0)
    start = as_of - timedelta(days=WINDOW_DAYS - 1)
    rows = _rows(db, business.id, start, as_of)
    if rows:
        start = max(start, min(r.when for r in rows))
    days = (as_of - start).days + 1
    if days < MIN_DAYS:
        return {"has_data": False, "as_of": as_of, "cash_cents": cash,
                "message": f"The books cover {days} days. Upload a statement with at least {MIN_DAYS} days to forecast."}

    # what a normal day looks like
    sales_wd, count_wd = defaultdict(int), defaultdict(int)
    d = start
    while d <= as_of:
        count_wd[d.weekday()] += 1
        d += timedelta(days=1)
    running = stock = wages_hist = 0
    rent_last: tuple[date, int] | None = None
    for r in rows:
        if r.code in INCOME:
            sales_wd[r.when.weekday()] += r.net
        elif r.code == "5000":
            stock += r.net
        elif r.code == "6100":
            wages_hist += r.net
        elif r.code == "6000" and r.net > 0:
            if rent_last is None or r.when > rent_last[0]:
                rent_last = (r.when, r.net)
            elif r.when == rent_last[0]:
                rent_last = (r.when, rent_last[1] + r.net)
        elif r.code in EXPENSES and r.code not in FIXED:
            running += r.net
    avg_sales = {w: sales_wd[w] // count_wd[w] for w in count_wd}
    daily_running = running // days
    daily_stock = stock // days
    staff = db.query(models.Staff).filter_by(business_id=business.id, active=True).all()
    daily_wages = 0 if staff else wages_hist // days
    sales_month = sum(sales_wd.values()) * 30 // days
    yearly = sum(sales_wd.values()) * 365 // days
    tot = sales_month * TOT_RATE_BP // 10_000 if TOT_LOW <= yearly <= TOT_HIGH else 0

    # walk the next `horizon` days
    path, bal = [], cash
    low_bal, low_day = cash, as_of
    bills: list[dict] = []
    for i in range(1, horizon + 1):
        day = as_of + timedelta(days=i)
        inflow = avg_sales.get(day.weekday(), 0)
        out = daily_running + daily_stock + daily_wages
        due = []
        if rent_last and _monthly_day(day, rent_last[0].day):
            due.append(("Rent", rent_last[1]))
        pay = _staff_due(staff, day)
        if pay:
            due.append(("Wages", pay))
        if tot and day.day == TOT_DUE_DAY:
            due.append(("Turnover tax", tot))
        for name, amt in due:
            out += amt
            bills.append({"date": day, "name": name, "cents": amt})
        bal += inflow - out
        path.append({"date": day, "balance_cents": bal, "in_cents": inflow, "out_cents": out})
        if bal < low_bal:
            low_bal, low_day = bal, day

    buffer = daily_running * BUFFER_DAYS
    safe = max(0, low_bal - buffer)
    restock = daily_stock * RESTOCK_DAYS
    end_bal = path[-1]["balance_cents"]

    learned = [f"Learned from {days} days of books ({start} to {as_of})",
               f"Average sales a day: {kes(sum(sales_wd.values()) // days)}"
               + (f", most on {WEEKDAYS[max(avg_sales, key=avg_sales.get)]}s" if avg_sales else ""),
               f"Running costs a day (not stock, rent or wages): {kes(daily_running)}",
               f"Stock bought a day: {kes(daily_stock)}"]
    if staff:
        learned.append(f"Wages from {len(staff)} staff on their pay days")
    elif daily_wages:
        learned.append(f"Wages a day (from past payments): {kes(daily_wages)}")
    if rent_last:
        learned.append(f"Rent {kes(rent_last[1])} on day {rent_last[0].day} of each month (last paid {rent_last[0]})")
    if tot:
        learned.append(f"Turnover tax about {kes(tot)} due on the {TOT_DUE_DAY}th")

    return {
        "has_data": True,
        "as_of": as_of,
        "cash_cents": cash,
        "mpesa_cents": mpesa,
        "till_cents": till[1] if till else None,
        "horizon_days": horizon,
        "forecast": path,
        "bills": bills,
        "low_cents": low_bal,
        "low_date": low_day,
        "end_cents": end_bal,
        "safe_to_take_cents": safe,
        "restock_cents": restock,
        "buffer_cents": buffer,
        "math": {
            "cash": [f"M-Pesa balance at the end of the last statement ({as_of}): {kes(mpesa)}",
                     (f"Cash counted in the till ({till[0]}): {kes(till[1])}" if till
                      else "Cash in the till: not counted yet (do a cash-up)"),
                     f"Total = {kes(cash)}"],
            "forecast": learned + [f"Lowest point: {kes(low_bal)} on {low_day}",
                                   f"In {horizon} days: {kes(end_bal)}"],
            "safe": [f"Lowest balance in the next {horizon} days: {kes(low_bal)} on {low_day}",
                     f"Keep a week of running costs: {kes(daily_running)} x {BUFFER_DAYS} = {kes(buffer)}",
                     f"Safe to take = {kes(low_bal)} - {kes(buffer)} = {kes(safe)}"
                     + (" (nothing: the business needs all of it)" if safe == 0 else ""),
                     "Stock, rent, wages and tax are already paid for inside the forecast."],
            "restock": [f"Stock bought a day: {kes(stock)} / {days} days = {kes(daily_stock)}",
                        f"Two weeks of stock: {kes(daily_stock)} x {RESTOCK_DAYS} = {kes(restock)}"],
        },
        "note": "A forecast from your own pattern, not a promise. Upload new statements to keep it sharp.",
    }
