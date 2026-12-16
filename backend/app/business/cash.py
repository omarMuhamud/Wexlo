"""Daily cash-up for Wexlo Business: the cash side of the shop, which no statement shows.

At closing the owner (or staff) enters cash sales, cash paid out, cash taken to the
bank, and what was counted in the till. Each part becomes a journal entry on
"Cash in till" (1000), and the count is a CashCount. The cash-leak check compares
the count with what the books say should be there:

    expected = last count + cash in - cash out since then
    (cash in/out includes M-Pesa withdrawals to cash from uploaded statements)

A gap is shown as something to look at, never as an accusation.
Saving the same day again replaces that day's cash-up.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from sqlalchemy import func
from sqlalchemy.orm import Session

from app import models
from app.business.insights import kes
from app.business.ledger import LedgerError, Line, accounts_by_code, post_entry

TILL, BANK, SALES = "1000", "1020", "4000"
GAP_TOLERANCE = 100_00  # differences under KES 100 are just change and rounding


@dataclass
class CashExpense:
    amount_cents: int
    account_code: str
    note: str | None = None


def _ref(day: date) -> str:
    return f"cashup:{day.isoformat()}:"


def _till_movement(db: Session, business_id: int, after: date | None, upto: date) -> int:
    till = accounts_by_code(db, business_id)[TILL].id
    q = (db.query(func.coalesce(func.sum(models.JournalLine.debit_cents - models.JournalLine.credit_cents), 0))
         .join(models.JournalEntry, models.JournalEntry.id == models.JournalLine.entry_id)
         .filter(models.JournalEntry.business_id == business_id, models.JournalLine.account_id == till,
                 models.JournalEntry.date <= upto))
    if after is not None:
        q = q.filter(models.JournalEntry.date > after)
    return int(q.scalar())


def _count_on(db: Session, business_id: int, day: date) -> models.CashCount | None:
    return db.query(models.CashCount).filter_by(business_id=business_id, date=day).order_by(models.CashCount.id.desc()).first()


def _count_before(db: Session, business_id: int, day: date) -> models.CashCount | None:
    return (db.query(models.CashCount).filter(models.CashCount.business_id == business_id, models.CashCount.date < day)
            .order_by(models.CashCount.date.desc(), models.CashCount.id.desc()).first())


def save_cash_up(db: Session, user: models.User, business: models.Business, day: date, cash_sales_cents: int,
                 expenses: list[CashExpense], deposited_cents: int, counted_cents: int,
                 note: str | None = None) -> dict:
    if min(cash_sales_cents, deposited_cents, counted_cents) < 0:
        raise LedgerError("Amounts can't be negative.")
    accts = accounts_by_code(db, business.id)
    for e in expenses:
        if e.amount_cents <= 0:
            raise LedgerError("Each cash payment needs an amount above zero.")
        a = accts.get(e.account_code)
        if not a or a.type not in ("expense", "asset", "liability", "equity") or a.code in (TILL, "1010", BANK):
            raise LedgerError("Pick what each cash payment was for.")

    # replace the day's earlier cash-up, if any
    prefix = _ref(day)
    for old in db.query(models.JournalEntry).filter(models.JournalEntry.business_id == business.id,
                                                    models.JournalEntry.source_ref.like(prefix + "%")).all():
        db.delete(old)
    db.query(models.CashCount).filter_by(business_id=business.id, date=day).delete()
    db.flush()

    till = accts[TILL].id
    if cash_sales_cents:
        post_entry(db, business.id, day, [Line(till, debit_cents=cash_sales_cents), Line(accts[SALES].id, credit_cents=cash_sales_cents)],
                   memo="Cash sales", source="cash_up", source_ref=prefix + "sales", created_by=user.id)
    for i, e in enumerate(expenses):
        post_entry(db, business.id, day, [Line(accts[e.account_code].id, debit_cents=e.amount_cents), Line(till, credit_cents=e.amount_cents)],
                   memo=f"Cash paid: {e.note}" if e.note else f"Cash paid: {accts[e.account_code].name}",
                   source="cash_up", source_ref=f"{prefix}out:{i}", created_by=user.id)
    if deposited_cents:
        post_entry(db, business.id, day, [Line(accts[BANK].id, debit_cents=deposited_cents), Line(till, credit_cents=deposited_cents)],
                   memo="Cash taken to the bank", source="cash_up", source_ref=prefix + "deposit", created_by=user.id)
    db.add(models.CashCount(business_id=business.id, date=day, counted_cents=counted_cents, note=note, created_by=user.id))
    db.commit()
    return day_summary(db, business.id, day)


def day_summary(db: Session, business_id: int, day: date) -> dict:
    count = _count_on(db, business_id, day)
    prev = _count_before(db, business_id, day)
    movement = _till_movement(db, business_id, prev.date if prev else None, day)
    rows = (db.query(models.JournalEntry).filter(models.JournalEntry.business_id == business_id,
                                                 models.JournalEntry.source_ref.like(_ref(day) + "%")).all())
    till = accounts_by_code(db, business_id)[TILL].id

    def part(suffix: str) -> int:
        return sum(ln.debit_cents + ln.credit_cents for e in rows if e.source_ref.startswith(_ref(day) + suffix)
                   for ln in e.lines if ln.account_id == till)

    out = {"date": day, "cash_sales_cents": part("sales"), "cash_spent_cents": part("out"),
           "deposited_cents": part("deposit"), "counted_cents": count.counted_cents if count else None,
           "expected_cents": None, "gap_cents": None, "level": "info", "math": []}
    if count is None:
        return out
    if prev is None:
        out["math"] = [f"First count: {kes(count.counted_cents)} in the till. From tomorrow Wexlo checks it."]
        return out
    expected = prev.counted_cents + movement
    gap = count.counted_cents - expected
    out.update(expected_cents=expected, gap_cents=gap,
               level="good" if abs(gap) < GAP_TOLERANCE else "watch",
               math=[f"Last count ({prev.date}): {kes(prev.counted_cents)}",
                     f"Cash in and out since then (sales, payments, M-Pesa withdrawals, bank): {kes(movement)}",
                     f"Expected now = {kes(prev.counted_cents)} {'-' if movement < 0 else '+'} {kes(abs(movement))} = {kes(expected)}",
                     f"Counted: {kes(count.counted_cents)}",
                     f"Difference = {kes(count.counted_cents)} - {kes(expected)} = {kes(gap)}"])
    return out


def history(db: Session, business_id: int, limit: int = 30) -> dict:
    days = [d for (d,) in db.query(models.CashCount.date).filter_by(business_id=business_id)
            .distinct().order_by(models.CashCount.date.desc()).limit(limit).all()]
    rows = [day_summary(db, business_id, d) for d in days]
    short = [r for r in rows if r["gap_cents"] is not None and r["gap_cents"] <= -GAP_TOLERANCE]
    total_short = -sum(r["gap_cents"] for r in short)
    checked = sum(1 for r in rows if r["gap_cents"] is not None)
    if not checked:
        summary = "Do a cash-up at closing each day. From the second day Wexlo checks the till against the books."
    elif not short:
        summary = f"The till matched the books on all {checked} days checked."
    else:
        summary = (f"The till was short on {len(short)} of {checked} days, {kes(total_short)} in total. "
                   "Worth a look: check for cash sales or payments that weren't entered before assuming anything else.")
    return {"days": rows, "summary": summary, "short_days": len(short), "checked_days": checked,
            "short_total_cents": total_short}


def till_now(db: Session, business_id: int) -> tuple[date, int] | None:
    """The latest till count: (date, cents)."""
    c = (db.query(models.CashCount).filter_by(business_id=business_id)
         .order_by(models.CashCount.date.desc(), models.CashCount.id.desc()).first())
    return (c.date, int(c.counted_cents)) if c else None


def by_person(db: Session, business_id: int, days: list[dict] | None = None, sales_days: int = 30) -> dict:
    """Till results side by side, grouped by who closed the till, plus what each person sold.

    A short day is linked to whoever did that day's count. That tells the owner where to
    look first, not who took anything: the gap covers everything since the previous count.
    """
    days = days if days is not None else history(db, business_id)["days"]
    counts = {c.date: c.created_by for c in db.query(models.CashCount).filter(
        models.CashCount.business_id == business_id, models.CashCount.date.in_([d["date"] for d in days]))}
    since = date.fromordinal(date.today().toordinal() - sales_days + 1)
    sales = (db.query(models.Sale.created_by, models.Sale.method, func.count(models.Sale.id), func.sum(models.Sale.total_cents))
             .filter(models.Sale.business_id == business_id, models.Sale.date >= since)
             .group_by(models.Sale.created_by, models.Sale.method).all())
    ids = {u for u in counts.values() if u} | {s[0] for s in sales if s[0]}
    names = {u.id: u.name for u in db.query(models.User).filter(models.User.id.in_(ids))} if ids else {}

    people: dict[int | None, dict] = {}

    def row(uid: int | None) -> dict:
        if uid not in people:
            people[uid] = {"user_id": uid, "name": names.get(uid, "Unknown"), "days_closed": 0, "days_checked": 0,
                           "short_days": 0, "short_cents": 0, "over_cents": 0,
                           "sales_count": 0, "sales_cents": 0, "cash_sales_cents": 0}
        return people[uid]

    for d in days:
        d["by"] = names.get(counts.get(d["date"]))
        r = row(counts.get(d["date"]))
        r["days_closed"] += 1
        gap = d["gap_cents"]
        if gap is None:
            continue
        r["days_checked"] += 1
        if gap <= -GAP_TOLERANCE:
            r["short_days"] += 1
            r["short_cents"] += -gap
        elif gap >= GAP_TOLERANCE:
            r["over_cents"] += gap
    for uid, method, n, total in sales:
        r = row(uid)
        r["sales_count"] += int(n)
        r["sales_cents"] += int(total or 0)
        if method == "cash":
            r["cash_sales_cents"] += int(total or 0)

    rows = sorted(people.values(), key=lambda r: (-r["short_cents"], -r["sales_cents"], r["name"]))
    for r in rows:
        if r["days_checked"] == 0:
            r["note"] = "No till checks yet."
        elif r["short_days"] == 0:
            n = r["days_checked"]
            r["note"] = "Till matched on the 1 day checked." if n == 1 else f"Till matched on all {n} days checked."
        else:
            r["note"] = (f"Short on {r['short_days']} of {r['days_checked']} days checked, {kes(r['short_cents'])} in total.")
    flagged = [r for r in rows if r["short_days"]]
    if len(rows) < 2:
        summary = "Add staff logins so each cash-up and sale shows who did it."
    elif not flagged:
        summary = "Every person's till checks matched the books."
    elif len(flagged) == 1 and len([r for r in rows if r["days_checked"]]) > 1:
        f = flagged[0]
        summary = (f"Shortfalls only show on days {f['name']} closed ({f['short_days']} days, {kes(f['short_cents'])}). "
                   "Check for cash sales or payments that weren't entered on those days, then talk it through.")
    else:
        summary = "Shortfalls show on days closed by more than one person, so look at how cash is handled overall first."
    return {"people": rows, "summary": summary, "sales_days": sales_days,
            "note": "A short day is linked to whoever counted the till that day. The gap covers everything since the previous count."}
