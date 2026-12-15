"""Basic pay tracking for Wexlo Business: salaries and salary advances.

Every pay record is also a balanced journal entry, so the books, the profit
and the pay history always agree:
- advance:  Dr Staff advances (1150)          / Cr M-Pesa or Cash
- salary:   Dr Wages (6100) gross             / Cr Staff advances (what is taken back)
                                              / Cr M-Pesa or Cash (what is actually paid)
When the payment is already in an uploaded statement (method "statement"),
that entry is reshaped instead, so the money is never counted twice.
Statutory deductions (PAYE, SHIF, NSSF, housing levy) are not handled here yet.
"""

from __future__ import annotations

from datetime import date

from sqlalchemy import func
from sqlalchemy.orm import Session

from app import models
from app.business.ledger import MPESA, LedgerError, Line, accounts_by_code, post_entry

WAGES, ADVANCES, CASH = "6100", "1150", "1000"
PAY_FROM = {"mpesa": MPESA, "cash": CASH}


def outstanding_advances(db: Session, staff_id: int) -> int:
    given = db.query(func.coalesce(func.sum(models.PayRecord.amount_cents), 0)).filter(
        models.PayRecord.staff_id == staff_id, models.PayRecord.kind == "advance").scalar()
    taken_back = db.query(func.coalesce(func.sum(models.PayRecord.advance_deducted_cents), 0)).filter(
        models.PayRecord.staff_id == staff_id, models.PayRecord.kind == "salary").scalar()
    return int(given) - int(taken_back)


def _statement_entry(db: Session, business_id: int, entry_id: int, cents: int) -> models.JournalEntry:
    entry = db.get(models.JournalEntry, entry_id)
    if not entry or entry.business_id != business_id or entry.source != "statement":
        raise LedgerError("That statement payment wasn't found.")
    if db.query(models.PayRecord).filter_by(entry_id=entry.id).first():
        raise LedgerError("That payment is already recorded as pay.")
    mpesa_id = accounts_by_code(db, business_id)[MPESA].id
    paid = sum(ln.credit_cents for ln in entry.lines if ln.account_id == mpesa_id)
    if len(entry.lines) != 2 or paid != cents:
        raise LedgerError(f"That M-Pesa payment was {paid / 100:,.0f}, not {cents / 100:,.0f}.")
    return entry


def record_pay(db: Session, user: models.User, staff: models.Staff, kind: str, amount_cents: int, when: date,
               method: str = "mpesa", statement_entry_id: int | None = None,
               deduct_cents: int | None = None, note: str | None = None) -> models.PayRecord:
    if kind not in ("salary", "advance"):
        raise LedgerError("Pay is either a salary or an advance.")
    if amount_cents <= 0:
        raise LedgerError("The amount must be above zero.")
    if method not in ("mpesa", "cash", "statement"):
        raise LedgerError("Paid by M-Pesa, cash, or a payment already in a statement.")
    biz_id = staff.business_id
    a = accounts_by_code(db, biz_id)

    owed = outstanding_advances(db, staff.id)
    deduct = 0
    if kind == "salary":
        deduct = owed if deduct_cents is None else deduct_cents
        if deduct < 0 or deduct > owed or deduct > amount_cents:
            raise LedgerError("You can only take back advances that are owed, up to the salary.")
    paid_out = amount_cents - deduct  # what actually leaves the business today
    debit = a[WAGES if kind == "salary" else ADVANCES].id
    memo = f"{'Salary' if kind == 'salary' else 'Salary advance'}: {staff.name}"

    if method == "statement":
        if statement_entry_id is None:
            raise LedgerError("Pick the M-Pesa payment from the statement.")
        entry = _statement_entry(db, biz_id, statement_entry_id, paid_out)
        mpesa_line = next(ln for ln in entry.lines if ln.account_id == a[MPESA].id)
        entry.lines = [mpesa_line, models.JournalLine(account_id=debit, debit_cents=amount_cents, credit_cents=0)]
        if deduct:
            entry.lines.append(models.JournalLine(account_id=a[ADVANCES].id, debit_cents=0, credit_cents=deduct))
        entry.memo = f"{memo} ({entry.memo})" if entry.memo else memo
    else:
        if statement_entry_id is not None:
            raise LedgerError("A statement payment needs method 'statement'.")
        lines = [Line(debit, debit_cents=amount_cents)]
        if deduct:
            lines.append(Line(a[ADVANCES].id, credit_cents=deduct))
        if paid_out:
            lines.append(Line(a[PAY_FROM[method]].id, credit_cents=paid_out))
        entry = post_entry(db, biz_id, when, lines, memo=memo, source="pay", created_by=user.id)
    db.flush()
    rec = models.PayRecord(business_id=biz_id, staff_id=staff.id, date=when, kind=kind, amount_cents=amount_cents,
                           advance_deducted_cents=deduct, method=method, entry_id=entry.id, note=note,
                           created_by=user.id)
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec
