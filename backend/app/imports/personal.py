"""M-Pesa statement -> personal app (the same reader the business app uses).

Creates (or reuses) the user's "M-Pesa" account in KES, adds each statement
row as a transaction once, and sets the balance from the statement itself.
"""

from __future__ import annotations

import re

from sqlalchemy.orm import Session

from app import models
from app.imports.mpesa import MpesaTxn, Statement

ACCOUNT_NAME = "M-Pesa"
ACCOUNT_TYPE = "mobile_money"
UTILITY_WORDS = re.compile(r"kplc|kenya power|nairobi water|zuku|safaricom home|faiba|dstv|gotv|startimes", re.I)

# statement kind -> personal category. None = left for the user to sort.
CATEGORY = {
    "fee": "fees",
    "airtime": "utilities",
    "withdrawal": "cash",  # cash taken out at an agent is spent in cash
    "deposit": "transfer",  # own cash put back on M-Pesa
    "savings": "transfer",  # M-Shwari / lock savings: still your money
    "fuliza_borrow": "transfer",  # a loan, not income
    "fuliza_repay": "transfer",
    "reversal": "transfer",
    "business_payment": "income",  # salary, B2C payouts
    "receive_money": "income",
}


def category_for(t: MpesaTxn) -> str | None:
    if t.amount_cents < 0 and UTILITY_WORDS.search(t.details):
        return "utilities"
    return CATEGORY.get(t.kind)


def _ref_tag(t: MpesaTxn) -> str:
    return f"(M-Pesa {t.source_ref})"


def import_personal(db: Session, user: models.User, st: Statement) -> models.StatementImport:
    acct = (db.query(models.Account)
            .filter_by(user_id=user.id, type=ACCOUNT_TYPE, currency="KES", plaid_account_id=None).first())
    if acct is None:
        acct = models.Account(user_id=user.id, name=ACCOUNT_NAME, type=ACCOUNT_TYPE, currency="KES", balance_cents=0)
        db.add(acct)
        db.flush()
    seen = {d for (d,) in db.query(models.Transaction.description).filter_by(account_id=acct.id).all() if d}
    seen_tags = {d[d.rfind("(M-Pesa "):] for d in seen if "(M-Pesa " in d}

    imp = models.StatementImport(
        user_id=user.id, business_id=None, provider="mpesa", format=st.format, file_hash=st.file_hash,
        period_start=st.first.date() if st.first else None, period_end=st.last.date() if st.last else None,
        row_count=len(st.transactions), skipped_count=st.skipped, imported_count=0, duplicate_count=0,
        opening_balance_cents=st.opening_cents, closing_balance_cents=st.closing_cents,
    )
    db.add(imp)
    for t in st.transactions:
        tag = _ref_tag(t)
        if tag in seen_tags:
            imp.duplicate_count += 1
            continue
        db.add(models.Transaction(
            account_id=acct.id, amount_cents=t.amount_cents, category=category_for(t),
            merchant=(t.counterparty or None) if not t.is_charge else "Safaricom",
            date=t.completed_at.date(), description=f"{t.details} {tag}",
        ))
        seen_tags.add(tag)
        imp.imported_count += 1

    # the statement's own running balance is the true balance, if this statement is the newest one
    latest = max((t for t in st.transactions if t.balance_cents is not None),
                 key=lambda t: t.completed_at, default=None)
    newest_known = (db.query(models.Transaction.date).filter_by(account_id=acct.id)
                    .order_by(models.Transaction.date.desc()).first())
    if latest and (newest_known is None or latest.completed_at.date() >= newest_known[0]):
        acct.balance_cents = latest.balance_cents
    db.commit()
    db.refresh(imp)
    return imp
