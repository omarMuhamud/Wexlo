"""Debtors book for Wexlo Business: customers who buy on credit ("deni").

A credit sale is   Dr Debtors (1100) / Cr Sales (4000)   tagged with the customer.
A payment is       Dr M-Pesa or Cash  / Cr Debtors (1100) tagged with the customer,
or an M-Pesa receipt already in an uploaded statement, re-pointed from Sales to Debtors
(so the money is never counted as a sale twice).

Payments clear the oldest sales first; what is left is aged in 30-day buckets.
Reminders are drafts for the owner to send on WhatsApp themselves: Wexlo sends nothing.
"""

from __future__ import annotations

import re
from datetime import date
from urllib.parse import quote

from sqlalchemy.orm import Session

from app import models
from app.business.insights import kes
from app.business.ledger import MPESA, LedgerError, Line, accounts_by_code, post_entry

DEBTORS, SALES, CASH, SUPPLIERS = "1100", "4000", "1000", "2000"
BUCKETS = [(30, "0-30 days"), (60, "31-60 days"), (90, "61-90 days"), (10_000, "Over 90 days")]


def kenyan_phone(phone: str | None) -> str | None:
    """0712 345 678 / +254712345678 / 712345678 -> 254712345678 (for wa.me links)."""
    if not phone:
        return None
    digits = re.sub(r"\D", "", phone)
    if digits.startswith("0") and len(digits) == 10:
        digits = "254" + digits[1:]
    elif len(digits) == 9 and digits[0] in "17":
        digits = "254" + digits
    return digits if re.fullmatch(r"254[17]\d{8}", digits) else None


def credit_sale(db: Session, user: models.User, customer: models.Counterparty, amount_cents: int, when: date,
                note: str | None = None) -> models.JournalEntry:
    if amount_cents <= 0:
        raise LedgerError("The amount must be above zero.")
    a = accounts_by_code(db, customer.business_id)
    e = post_entry(db, customer.business_id, when,
                   [Line(a[DEBTORS].id, debit_cents=amount_cents), Line(a[SALES].id, credit_cents=amount_cents)],
                   memo=f"Sold on credit to {customer.name}" + (f": {note}" if note else ""), source="credit_sale",
                   created_by=user.id)
    e.counterparty_id = customer.id
    db.commit()
    return e


def payment(db: Session, user: models.User, customer: models.Counterparty, amount_cents: int, when: date,
            method: str = "mpesa", statement_entry_id: int | None = None) -> models.JournalEntry:
    if amount_cents <= 0:
        raise LedgerError("The amount must be above zero.")
    biz = customer.business_id
    a = accounts_by_code(db, biz)
    if method == "statement":
        e = db.get(models.JournalEntry, statement_entry_id) if statement_entry_id else None
        if not e or e.business_id != biz or e.source != "statement":
            raise LedgerError("That M-Pesa receipt wasn't found.")
        if e.counterparty_id is not None and e.counterparty_id != customer.id:
            raise LedgerError("That receipt is already linked to another customer.")
        mp = [ln for ln in e.lines if ln.account_id == a[MPESA].id and ln.debit_cents > 0]
        other = [ln for ln in e.lines if ln.account_id != a[MPESA].id]
        if len(mp) != 1 or len(other) != 1 or mp[0].debit_cents != amount_cents:
            raise LedgerError("Pick a money-in receipt for exactly this amount.")
        if other[0].account_id == a[DEBTORS].id:
            raise LedgerError("That receipt is already recorded as a debt payment.")
        other[0].account_id = a[DEBTORS].id
        e.counterparty_id = customer.id
        e.memo = f"Paid by {customer.name} ({e.memo})" if e.memo else f"Paid by {customer.name}"
    elif method in ("mpesa", "cash"):
        e = post_entry(db, biz, when, [Line(a[MPESA if method == "mpesa" else CASH].id, debit_cents=amount_cents),
                                       Line(a[DEBTORS].id, credit_cents=amount_cents)],
                       memo=f"Paid by {customer.name}", source="debt_payment", created_by=user.id)
        e.counterparty_id = customer.id
    else:
        raise LedgerError("Paid by M-Pesa, cash, or a receipt already in a statement.")
    db.commit()
    return e


def _movements(db: Session, business_id: int) -> dict[int, list[tuple[date, int]]]:
    """customer id -> [(date, +sale or -payment cents)] on the debtors account, oldest first."""
    debtors = accounts_by_code(db, business_id)[DEBTORS].id
    rows = (db.query(models.JournalEntry.counterparty_id, models.JournalEntry.date, models.JournalEntry.id,
                     models.JournalLine.debit_cents, models.JournalLine.credit_cents)
            .join(models.JournalLine, models.JournalLine.entry_id == models.JournalEntry.id)
            .filter(models.JournalEntry.business_id == business_id, models.JournalLine.account_id == debtors,
                    models.JournalEntry.counterparty_id.isnot(None))
            .order_by(models.JournalEntry.date, models.JournalEntry.id).all())
    out: dict[int, list[tuple[date, int]]] = {}
    for cid, d, _id, dr, cr in rows:
        out.setdefault(cid, []).append((d, int(dr) - int(cr)))
    return out


def book(db: Session, business: models.Business, today: date) -> dict:
    customers = (db.query(models.Counterparty).filter_by(business_id=business.id, kind="customer")
                 .order_by(models.Counterparty.name).all())
    moves = _movements(db, business.id)
    totals = {label: 0 for _, label in BUCKETS}
    rows = []
    for c in customers:
        sales = [[d, amt] for d, amt in moves.get(c.id, []) if amt > 0]
        paid = sum(-amt for _, amt in moves.get(c.id, []) if amt < 0)
        last_paid = max((d for d, amt in moves.get(c.id, []) if amt < 0), default=None)
        for s in sales:  # payments clear the oldest sales first
            take = min(paid, s[1])
            s[1] -= take
            paid -= take
        open_sales = [(d, amt) for d, amt in sales if amt > 0]
        owed = sum(amt for _, amt in open_sales) - paid  # paid > 0 left means they paid ahead
        buckets = {label: 0 for _, label in BUCKETS}
        for d, amt in open_sales:
            age = (today - d).days
            label = next(lbl for limit, lbl in BUCKETS if age <= limit)
            buckets[label] += amt
            totals[label] += amt
        oldest = open_sales[0][0] if open_sales else None
        days = (today - oldest).days if oldest else 0
        en = (f"Hello {c.name}, a friendly reminder from {business.name}: your balance is {kes(owed)}"
              + (f", outstanding since {oldest.strftime('%d %b')}" if oldest else "") + ". Thank you!")
        sw = (f"Habari {c.name}, ni ukumbusho wa kirafiki kutoka {business.name}: deni lako ni {kes(owed)}"
              + (f" tangu {oldest.strftime('%d/%m')}" if oldest else "") + ". Asante!")
        phone = kenyan_phone(c.phone)
        rows.append({
            "id": c.id, "name": c.name, "phone": c.phone, "owed_cents": owed, "oldest_unpaid": oldest,
            "days_outstanding": days, "buckets": buckets, "last_paid": last_paid,
            "level": "watch" if days > 30 and owed > 0 else "info",
            "reminder": {"en": en, "sw": sw,
                         "whatsapp_en": f"https://wa.me/{phone}?text={quote(en)}" if phone and owed > 0 else None,
                         "whatsapp_sw": f"https://wa.me/{phone}?text={quote(sw)}" if phone and owed > 0 else None},
        })
    rows.sort(key=lambda r: (-r["owed_cents"], r["name"]))
    total = sum(r["owed_cents"] for r in rows if r["owed_cents"] > 0)
    late = sum(v for k, v in totals.items() if k != BUCKETS[0][1])
    owing = [r for r in rows if r["owed_cents"] > 0]
    summary = ("Nobody owes the business money right now." if not owing else
               (f"1 customer owes {kes(total)}." if len(owing) == 1 else f"{len(owing)} customers owe {kes(total)}.") + (f" {kes(late)} of it is over 30 days old." if late else ""))
    return {"customers": rows, "total_cents": total, "buckets": totals, "summary": summary,
            "math": [f"{lbl}: {kes(v)}" for lbl, v in totals.items()] + [f"Total owed: {kes(total)}"]}


def receipts(db: Session, business_id: int, limit: int = 40) -> list[dict]:
    """Recent M-Pesa money-in from statements not yet linked to a customer: candidates for "they paid by M-Pesa"."""
    a = accounts_by_code(db, business_id)
    mpesa, income = a[MPESA].id, {a[c].id for c in ("4000", "4100", "4900") if c in a}
    rows = (db.query(models.JournalEntry)
            .filter(models.JournalEntry.business_id == business_id, models.JournalEntry.source == "statement",
                    models.JournalEntry.counterparty_id.is_(None))
            .order_by(models.JournalEntry.date.desc(), models.JournalEntry.id.desc()).limit(500).all())
    out = []
    for e in rows:
        mp = [ln for ln in e.lines if ln.account_id == mpesa and ln.debit_cents > 0]
        other = [ln for ln in e.lines if ln.account_id != mpesa]
        if len(mp) == 1 and len(other) == 1 and other[0].account_id in income:
            out.append({"id": e.id, "date": e.date, "memo": e.memo, "amount_cents": mp[0].debit_cents})
            if len(out) >= limit:
                break
    return out


# ---------- the other side: suppliers the business owes (stock taken on credit) ----------
def supplier_movements(db: Session, business_id: int) -> dict[int, list[tuple[date, int]]]:
    """supplier id -> [(date, +owed or -paid cents)] on Suppliers you owe (2000), oldest first."""
    owed = accounts_by_code(db, business_id)[SUPPLIERS].id
    rows = (db.query(models.JournalEntry.counterparty_id, models.JournalEntry.date, models.JournalEntry.id,
                     models.JournalLine.debit_cents, models.JournalLine.credit_cents)
            .join(models.JournalLine, models.JournalLine.entry_id == models.JournalEntry.id)
            .filter(models.JournalEntry.business_id == business_id, models.JournalLine.account_id == owed,
                    models.JournalEntry.counterparty_id.isnot(None))
            .order_by(models.JournalEntry.date, models.JournalEntry.id).all())
    out: dict[int, list[tuple[date, int]]] = {}
    for sid, d, _id, dr, cr in rows:
        out.setdefault(sid, []).append((d, int(cr) - int(dr)))
    return out


def pay_supplier(db: Session, user: models.User, supplier: models.Counterparty, amount_cents: int, when: date,
                 method: str = "mpesa", statement_entry_id: int | None = None) -> models.JournalEntry:
    if amount_cents <= 0:
        raise LedgerError("The amount must be above zero.")
    biz = supplier.business_id
    a = accounts_by_code(db, biz)
    if method == "statement":
        e = db.get(models.JournalEntry, statement_entry_id) if statement_entry_id else None
        if not e or e.business_id != biz or e.source != "statement":
            raise LedgerError("That M-Pesa payment wasn't found.")
        mp = [ln for ln in e.lines if ln.account_id == a[MPESA].id and ln.credit_cents > 0]
        other = [ln for ln in e.lines if ln.account_id != a[MPESA].id]
        if len(mp) != 1 or len(other) != 1 or mp[0].credit_cents != amount_cents:
            raise LedgerError("Pick a money-out payment for exactly this amount.")
        if other[0].account_id == a[SUPPLIERS].id:
            raise LedgerError("That payment is already recorded as paying a supplier.")
        other[0].account_id = a[SUPPLIERS].id
        e.counterparty_id = supplier.id
        e.memo = f"Paid {supplier.name} ({e.memo})" if e.memo else f"Paid {supplier.name}"
    elif method in ("mpesa", "cash", "bank"):
        src = {"mpesa": MPESA, "cash": CASH, "bank": "1020"}[method]
        e = post_entry(db, biz, when, [Line(a[SUPPLIERS].id, debit_cents=amount_cents),
                                       Line(a[src].id, credit_cents=amount_cents)],
                       memo=f"Paid {supplier.name}", source="supplier_payment", created_by=user.id)
        e.counterparty_id = supplier.id
    else:
        raise LedgerError("Paid by M-Pesa, cash, bank, or a payment already in a statement.")
    db.commit()
    return e


def supplier_book(db: Session, business: models.Business, today: date) -> dict:
    suppliers = (db.query(models.Counterparty).filter_by(business_id=business.id, kind="supplier")
                 .order_by(models.Counterparty.name).all())
    moves = supplier_movements(db, business.id)
    rows = []
    for s in suppliers:
        m = moves.get(s.id, [])
        if not m:
            continue  # suppliers always paid on the spot don't belong in this book
        bills = [[d, amt] for d, amt in m if amt > 0]
        paid = sum(-amt for _, amt in m if amt < 0)
        last_paid = max((d for d, amt in m if amt < 0), default=None)
        for b in bills:  # payments clear the oldest bills first
            take = min(paid, b[1])
            b[1] -= take
            paid -= take
        open_bills = [(d, amt) for d, amt in bills if amt > 0]
        owe = sum(amt for _, amt in open_bills) - paid
        oldest = open_bills[0][0] if open_bills else None
        rows.append({"id": s.id, "name": s.name, "phone": s.phone, "owed_cents": owe, "oldest_unpaid": oldest,
                     "days_outstanding": (today - oldest).days if oldest else 0, "last_paid": last_paid})
    rows.sort(key=lambda r: (-r["owed_cents"], r["name"]))
    total = sum(r["owed_cents"] for r in rows if r["owed_cents"] > 0)
    owing = [r for r in rows if r["owed_cents"] > 0]
    summary = ("You don't owe any supplier right now." if not owing else
               f"You owe {len(owing)} supplier{'s' if len(owing) > 1 else ''} {kes(total)}.")
    return {"suppliers": rows, "total_cents": total, "summary": summary}


def payments_out(db: Session, business_id: int, limit: int = 40) -> list[dict]:
    """Recent M-Pesa money-out from statements that is unsorted or sorted as stock: candidates to link."""
    a = accounts_by_code(db, business_id)
    mpesa, open_codes = a[MPESA].id, {a[c].id for c in ("6900", "5000") if c in a}
    rows = (db.query(models.JournalEntry)
            .filter(models.JournalEntry.business_id == business_id, models.JournalEntry.source == "statement",
                    models.JournalEntry.counterparty_id.is_(None))
            .order_by(models.JournalEntry.date.desc(), models.JournalEntry.id.desc()).limit(500).all())
    out = []
    for e in rows:
        mp = [ln for ln in e.lines if ln.account_id == mpesa and ln.credit_cents > 0]
        other = [ln for ln in e.lines if ln.account_id != mpesa]
        if len(mp) == 1 and len(other) == 1 and other[0].account_id in open_codes:
            out.append({"id": e.id, "date": e.date, "memo": e.memo, "amount_cents": mp[0].credit_cents})
            if len(out) >= limit:
                break
    return out
