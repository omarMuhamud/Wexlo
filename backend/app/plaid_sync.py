"""Pull accounts and transactions from Plaid into our tables.

Plaid sign convention: positive amount = money out. Ours is the opposite
(negative = money out), so amounts are negated on the way in. Everything
is converted to integer cents once, here.
"""

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app import models
from app.crypto import decrypt
from app.money import dollars_to_cents

# Plaid personal_finance_category -> Wexlo category
PRIMARY_MAP = {
    "INCOME": "income",
    "FOOD_AND_DRINK": "dining",
    "TRANSPORTATION": "transport",
    "TRAVEL": "travel",
    "ENTERTAINMENT": "entertainment",
    "GENERAL_MERCHANDISE": "shopping",
    "PERSONAL_CARE": "health",
    "MEDICAL": "health",
    "LOAN_PAYMENTS": "loans",
    "TRANSFER_IN": "transfer",
    "TRANSFER_OUT": "transfer",
    "BANK_FEES": "fees",
    "HOME_IMPROVEMENT": "home",
    "GENERAL_SERVICES": "services",
    "GOVERNMENT_AND_NON_PROFIT": "taxes & giving",
}
DETAILED_MAP = {
    "FOOD_AND_DRINK_GROCERIES": "groceries",
    "RENT_AND_UTILITIES_RENT": "rent",
    # Paying your own card moves money between your accounts; it isn't spending.
    "LOAN_PAYMENTS_CREDIT_CARD_PAYMENT": "transfer",
}


def _get(obj, key, default=None):
    """Plaid models act like dicts; tests pass plain dicts."""
    try:
        value = obj[key]
    except Exception:  # KeyError for dicts, ApiAttributeError for unset model fields
        try:
            value = getattr(obj, key, default)
        except Exception:
            value = default
    return default if value is None else value


def map_category(txn) -> str | None:
    pfc = _get(txn, "personal_finance_category")
    if not pfc:
        legacy = _get(txn, "category")
        return str(legacy[0]).lower() if legacy else None
    detailed = _get(pfc, "detailed")
    if detailed in DETAILED_MAP:
        return DETAILED_MAP[detailed]
    primary = _get(pfc, "primary")
    if primary == "RENT_AND_UTILITIES":
        return "utilities"
    return PRIMARY_MAP.get(primary, str(primary).lower() if primary else None)


def _account_type(acct) -> str:
    t = str(_get(acct, "type", "")).lower()
    sub = str(_get(acct, "subtype", "")).lower()
    if t == "depository":
        return "savings" if sub in ("savings", "money market", "cd") else "checking"
    return {"credit": "credit", "investment": "investment", "loan": "loan"}.get(t, t or "other")


def upsert_accounts(db: Session, item: models.PlaidItem, accounts) -> dict[str, models.Account]:
    by_plaid_id: dict[str, models.Account] = {}
    for acct in accounts:
        pid = str(_get(acct, "account_id"))
        row = db.query(models.Account).filter_by(plaid_account_id=pid).first()
        if row is None:
            row = models.Account(user_id=item.user_id, plaid_account_id=pid, name="", type="")
            db.add(row)
        acct_type = _account_type(acct)
        row.name = str(_get(acct, "official_name") or _get(acct, "name") or "Account")
        if item.institution_name:
            row.name = f"{item.institution_name} {_get(acct, 'name', '')}".strip()
        row.type = acct_type
        code = _get(_get(acct, "balances", {}), "iso_currency_code")
        row.currency = str(code).upper()[:3] if code else "USD"  # Plaid covers US banks
        current = _get(_get(acct, "balances", {}), "current")
        if current is not None:
            cents = dollars_to_cents(float(current))
            # Credit and loan balances are money owed: negative toward net worth.
            row.balance_cents = -cents if acct_type in ("credit", "loan") else cents
        by_plaid_id[pid] = row
    db.flush()
    return by_plaid_id


def _apply_txn(db: Session, txn, accounts: dict[str, models.Account]) -> bool:
    account = accounts.get(str(_get(txn, "account_id")))
    if account is None:
        return False
    pid = str(_get(txn, "transaction_id"))
    row = db.query(models.Transaction).filter_by(plaid_transaction_id=pid).first()
    if row is None:
        row = models.Transaction(plaid_transaction_id=pid, account_id=account.id, amount_cents=0, date=_get(txn, "date"))
        db.add(row)
    row.account_id = account.id
    row.amount_cents = -dollars_to_cents(float(_get(txn, "amount")))
    row.date = _get(txn, "date")
    row.merchant = _get(txn, "merchant_name") or _get(txn, "name")
    row.description = _get(txn, "name")
    row.category = map_category(txn)
    return True


def sync_item(db: Session, client, item: models.PlaidItem) -> dict[str, int]:
    """Fetch accounts, then page through /transactions/sync from the saved cursor."""
    from plaid.legacy.model.accounts_get_request import AccountsGetRequest
    from plaid.legacy.model.transactions_sync_request import TransactionsSyncRequest

    access_token = decrypt(item.access_token_encrypted)
    accounts_resp = client.accounts_get(AccountsGetRequest(access_token=access_token))
    accounts = upsert_accounts(db, item, _get(accounts_resp, "accounts", []))

    added = modified = removed = 0
    cursor = item.transactions_cursor
    while True:
        kwargs = {"access_token": access_token}
        if cursor:
            kwargs["cursor"] = cursor
        resp = client.transactions_sync(TransactionsSyncRequest(**kwargs))
        for t in _get(resp, "added", []):
            added += _apply_txn(db, t, accounts)
        for t in _get(resp, "modified", []):
            modified += _apply_txn(db, t, accounts)
        for t in _get(resp, "removed", []):
            pid = str(_get(t, "transaction_id"))
            removed += db.query(models.Transaction).filter_by(plaid_transaction_id=pid).delete()
        cursor = _get(resp, "next_cursor")
        if not _get(resp, "has_more", False):
            break

    item.transactions_cursor = cursor
    item.last_synced_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    return {"accounts": len(accounts), "added": added, "modified": modified, "removed": removed}
