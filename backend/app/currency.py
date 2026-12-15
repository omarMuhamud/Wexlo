"""Which currency the personal app is showing.

Accounts carry their own currency (KES by default, USD for Plaid accounts).
Totals never mix currencies: every report, budget, goal and AI answer works in
one "working currency" per request. It is the one the app asked for (the
X-Wexlo-Currency header) when the user has accounts in it, otherwise the
currency holding most of the user's transactions, otherwise KES.
"""

from __future__ import annotations

from contextvars import ContextVar

from fastapi import Depends, Request
from sqlalchemy import and_, func
from sqlalchemy.orm import Session

from app import models
from app.database import get_db
from app.security import current_user

DEFAULT = "KES"
HEADER = "x-wexlo-currency"
_working: ContextVar[str | None] = ContextVar("wexlo_currency", default=None)


def currencies(db: Session, user_id: int) -> list[str]:
    """The user's account currencies, most-used first."""
    rows = (
        db.query(models.Account.currency, func.count(models.Transaction.id))
        .outerjoin(models.Transaction, models.Transaction.account_id == models.Account.id)
        .filter(models.Account.user_id == user_id)
        .group_by(models.Account.currency)
        .all()
    )
    return [c for c, _ in sorted(rows, key=lambda r: (-r[1], r[0] != DEFAULT, r[0]))]


def working_currency(db: Session, user_id: int, requested: str | None = None) -> str:
    have = currencies(db, user_id)
    if requested and requested.upper() in have:
        return requested.upper()
    return have[0] if have else DEFAULT


async def use_currency(request: Request, db: Session = Depends(get_db),
                       user: models.User = Depends(current_user)) -> str:
    """Router dependency. Async on purpose: it runs in the request's own context,
    so the value it sets is seen by the (threadpool) endpoint that follows."""
    cur = working_currency(db, user.id, request.headers.get(HEADER))
    _working.set(cur)
    return cur


def current(db: Session | None = None, user_id: int | None = None) -> str:
    cur = _working.get()
    if cur:
        return cur
    if db is not None and user_id is not None:
        return working_currency(db, user_id)
    return DEFAULT


def owned(db: Session, user_id: int):
    """Filter for the user's accounts in the working currency (join Account first)."""
    return and_(models.Account.user_id == user_id, models.Account.currency == current(db, user_id))


def symbol_amount(cur: str, whole_units: str) -> str:
    return f"${whole_units}" if cur == "USD" else f"{cur} {whole_units}"


def money(cents: int, whole: bool = False) -> str:
    """Display only: $1,234 / $1,234.56 or KES 1,234 / KES 1,234.50 (exact unless whole=True)."""
    cur = _working.get() or DEFAULT
    sign = "-" if cents < 0 else ""
    c = abs(cents)
    if whole:
        return sign + symbol_amount(cur, f"{(c + 50) // 100:,}")
    units = f"{c // 100:,}" if c % 100 == 0 else f"{c // 100:,}.{c % 100:02d}"
    return sign + symbol_amount(cur, units)
