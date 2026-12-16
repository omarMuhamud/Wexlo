"""Double-entry ledger for Wexlo Business. Integer cents only.

Every entry must balance (total debits == total credits) or it is refused.
Asset and expense accounts grow with debits; liability, equity and income
accounts grow with credits. Profit = income - expenses; worth = assets -
liabilities. Everything the AI says about a business comes from here.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import models
from app.imports.mpesa import MpesaTxn, Statement

# Kenyan small-business chart of accounts (codes are stable; names can be edited later)
CHART: list[tuple[str, str, str]] = [
    ("1000", "Cash in till", "asset"),
    ("1010", "M-Pesa", "asset"),
    ("1020", "Bank", "asset"),
    ("1030", "Savings (M-Shwari / lock savings)", "asset"),
    ("1100", "Debtors (customers who owe you)", "asset"),
    ("1150", "Staff advances (owed back from wages)", "asset"),
    ("1200", "Stock", "asset"),
    ("1500", "Equipment", "asset"),
    ("2000", "Suppliers you owe", "liability"),
    ("2100", "Loans", "liability"),
    ("2200", "Turnover tax payable", "liability"),
    ("2300", "Fuliza / overdraft", "liability"),
    ("3000", "Owner's capital", "equity"),
    ("3100", "Owner drawings (money taken out for personal use)", "equity"),
    ("3200", "Family and gifts (not income)", "equity"),
    ("3300", "Chama payouts (not income)", "equity"),
    ("4000", "Sales", "income"),
    ("4100", "Other income", "income"),
    ("4900", "Money in to review", "income"),
    ("5000", "Stock purchases (cost of goods)", "expense"),
    ("6000", "Rent", "expense"),
    ("6100", "Wages", "expense"),
    ("6200", "Transport", "expense"),
    ("6300", "Utilities and airtime", "expense"),
    ("6400", "M-Pesa and bank charges", "expense"),
    ("6500", "Other expenses", "expense"),
    ("6900", "Spending to review", "expense"),
]
DEBIT_NORMAL = ("asset", "expense")
REVIEW_CODES = ("4900", "6900")
MPESA = "1010"

# statement kind -> account for the other side of the entry, by direction
KIND_ACCOUNT_IN = {
    "receive_money": "4000", "paybill": "4000", "buy_goods": "4000", "business_payment": "4100",
    "deposit": "1000", "fuliza_borrow": "2300", "savings": "1030", "reversal": "4900", "other": "4900",
    "send_money": "4000", "withdrawal": "1000", "airtime": "4900", "fee": "4900", "fuliza_repay": "2300",
}
KIND_ACCOUNT_OUT = {
    "withdrawal": "1000", "fee": "6400", "airtime": "6300", "fuliza_repay": "2300", "savings": "1030",
    "send_money": "6900", "paybill": "6900", "buy_goods": "6900", "other": "6900", "reversal": "6900",
    "deposit": "1000", "receive_money": "6900", "business_payment": "6900", "fuliza_borrow": "2300",
}
# well-known Kenyan billers -> utilities
UTILITY_WORDS = re.compile(r"kplc|kenya power|nairobi water|water (and|&) sewerage|zuku|safaricom home|faiba|dstv|gotv|startimes", re.I)


class LedgerError(ValueError):
    pass


@dataclass
class Line:
    account_id: int
    debit_cents: int = 0
    credit_cents: int = 0


def seed_chart(db: Session, business: models.Business) -> None:
    for code, name, typ in CHART:
        db.add(models.LedgerAccount(business_id=business.id, code=code, name=name, type=typ, is_system=True))
    db.flush()


def accounts_by_code(db: Session, business_id: int) -> dict[str, models.LedgerAccount]:
    accts = {a.code: a for a in db.query(models.LedgerAccount).filter_by(business_id=business_id).all()}
    missing = [(c, n, t) for c, n, t in CHART if c not in accts]
    if accts and missing:  # accounts added to the chart after this business was set up
        for code, name, typ in missing:
            a = models.LedgerAccount(business_id=business_id, code=code, name=name, type=typ, is_system=True)
            db.add(a)
            accts[code] = a
        db.flush()
    return accts


def post_entry(db: Session, business_id: int, when: date, lines: list[Line], memo: str | None = None,
               source: str = "manual", source_ref: str | None = None, import_id: int | None = None,
               created_by: int | None = None) -> models.JournalEntry:
    if len(lines) < 2:
        raise LedgerError("An entry needs at least two lines.")
    for ln in lines:
        if ln.debit_cents < 0 or ln.credit_cents < 0 or (ln.debit_cents == 0) == (ln.credit_cents == 0):
            raise LedgerError("Each line is either a debit or a credit, above zero.")
    if sum(ln.debit_cents for ln in lines) != sum(ln.credit_cents for ln in lines):
        raise LedgerError("Debits and credits must be equal.")
    entry = models.JournalEntry(business_id=business_id, date=when, memo=memo, source=source,
                                source_ref=source_ref, import_id=import_id, created_by=created_by)
    entry.lines = [models.JournalLine(account_id=ln.account_id, debit_cents=ln.debit_cents,
                                      credit_cents=ln.credit_cents) for ln in lines]
    db.add(entry)
    return entry


def balances(db: Session, business_id: int, start: date | None = None, end: date | None = None) -> dict[str, int]:
    """code -> balance in the account's natural direction (positive = normal)."""
    q = (
        db.query(models.LedgerAccount.code, models.LedgerAccount.type,
                 func.coalesce(func.sum(models.JournalLine.debit_cents), 0),
                 func.coalesce(func.sum(models.JournalLine.credit_cents), 0))
        .join(models.JournalLine, models.JournalLine.account_id == models.LedgerAccount.id)
        .join(models.JournalEntry, models.JournalEntry.id == models.JournalLine.entry_id)
        .filter(models.LedgerAccount.business_id == business_id)
    )
    if start:
        q = q.filter(models.JournalEntry.date >= start)
    if end:
        q = q.filter(models.JournalEntry.date <= end)
    out = {}
    for code, typ, dr, cr in q.group_by(models.LedgerAccount.code, models.LedgerAccount.type).all():
        out[code] = int(dr) - int(cr) if typ in DEBIT_NORMAL else int(cr) - int(dr)
    return out


# ---------- statements -> ledger ----------
def _rules(db: Session, business_id: int) -> list[tuple[str, int]]:
    rows = db.query(models.CategoryRule).filter_by(business_id=business_id).all()
    return sorted(((r.match_text.lower(), r.account_id) for r in rows), key=lambda r: -len(r[0]))


def account_for(t: MpesaTxn, accts: dict[str, models.LedgerAccount], rules: list[tuple[str, int]]) -> int:
    details = t.details.lower()
    for text, account_id in rules:
        if text in details:
            return account_id
    if t.amount_cents < 0 and UTILITY_WORDS.search(t.details):
        return accts["6300"].id
    table = KIND_ACCOUNT_IN if t.amount_cents > 0 else KIND_ACCOUNT_OUT
    code = table.get(t.kind, "4900" if t.amount_cents > 0 else "6900")
    if t.amount_cents > 0:
        from app.business.shield import auto_code  # bank transfers and loan payouts aren't income
        code = auto_code(t.details, code)
    return accts[code].id


def import_statement(db: Session, user: models.User, business: models.Business, st: Statement) -> models.StatementImport:
    accts = accounts_by_code(db, business.id)
    rules = _rules(db, business.id)
    existing = {r for (r,) in db.query(models.JournalEntry.source_ref)
                .filter(models.JournalEntry.business_id == business.id, models.JournalEntry.source_ref.isnot(None)).all()}
    imp = models.StatementImport(
        user_id=user.id, business_id=business.id, provider="mpesa", format=st.format, file_hash=st.file_hash,
        period_start=st.first.date() if st.first else None, period_end=st.last.date() if st.last else None,
        row_count=len(st.transactions), skipped_count=st.skipped,
        opening_balance_cents=st.opening_cents, closing_balance_cents=st.closing_cents,
    )
    db.add(imp)
    db.flush()
    mpesa_id = accts[MPESA].id
    # M-Pesa sales already rung up on the POS, not yet matched to a statement line
    posted: list[models.JournalEntry] = []
    pos_open = (db.query(models.JournalEntry)
                .filter(models.JournalEntry.business_id == business.id, models.JournalEntry.source == "pos",
                        models.JournalEntry.import_id.is_(None))
                .order_by(models.JournalEntry.date, models.JournalEntry.id).all())
    for t in st.transactions:
        ref = f"mpesa:{t.source_ref}"
        if ref in existing:
            imp.duplicate_count += 1
            continue
        if t.amount_cents > 0:
            match = next((e for e in pos_open if e.date == t.completed_at.date() and any(
                ln.account_id == mpesa_id and ln.debit_cents == t.amount_cents for ln in e.lines)), None)
            if match:  # the POS already has this sale: link it instead of counting it again
                match.source_ref, match.import_id = ref, imp.id
                pos_open.remove(match)
                existing.add(ref)
                imp.duplicate_count += 1
                continue
        other = account_for(t, accts, rules)
        amt = abs(t.amount_cents)
        if t.amount_cents > 0:
            lines = [Line(mpesa_id, debit_cents=amt), Line(other, credit_cents=amt)]
        else:
            lines = [Line(other, debit_cents=amt), Line(mpesa_id, credit_cents=amt)]
        e = post_entry(db, business.id, t.completed_at.date(), lines, memo=t.details, source="statement",
                       source_ref=ref, import_id=imp.id, created_by=user.id)
        if t.amount_cents > 0 and not any(text in t.details.lower() for text, _ in rules):
            posted.append(e)
        existing.add(ref)
        imp.imported_count += 1
    from app.business.shield import apply_known_senders  # money from senders the owner already named
    apply_known_senders(db, business.id, posted)
    try:
        db.commit()
    except IntegrityError:  # two uploads at once: the unique source_ref keeps the ledger clean
        db.rollback()
        raise LedgerError("This statement was being imported twice at the same time. Try again.")
    db.refresh(imp)
    return imp


def recategorize(db: Session, business_id: int, entry: models.JournalEntry, account: models.LedgerAccount,
                 remember_text: str | None = None) -> None:
    """Move the non-M-Pesa side of a statement entry to `account`; optionally learn a rule."""
    accts = accounts_by_code(db, business_id)
    movable = [ln for ln in entry.lines if ln.account_id != accts[MPESA].id]
    if len(movable) != 1:
        raise LedgerError("Only simple two-line entries can be recategorised here.")
    movable[0].account_id = account.id
    if remember_text:
        text = remember_text.strip().lower()[:80]
        if len(text) >= 3:
            rule = db.query(models.CategoryRule).filter_by(business_id=business_id, match_text=text).first()
            if rule:
                rule.account_id = account.id
            else:
                db.add(models.CategoryRule(business_id=business_id, match_text=text, account_id=account.id))
            # apply to other entries still waiting for review
            review_ids = [accts[c].id for c in REVIEW_CODES]
            others = (
                db.query(models.JournalEntry)
                .filter(models.JournalEntry.business_id == business_id, models.JournalEntry.id != entry.id,
                        func.lower(models.JournalEntry.memo).contains(text))
                .all()
            )
            for e in others:
                for ln in e.lines:
                    if ln.account_id in review_ids:
                        ln.account_id = account.id
    db.commit()
