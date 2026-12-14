"""Transactions: list (filter, search, paginate) and create.

Sign convention: amount < 0 is money out, amount > 0 is money in.
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app import models, schemas
from app.database import get_db
from app.security import current_user
from app.money import cents_to_dollars, dollars_to_cents, month_bounds

router = APIRouter()

MONTH = r"^\d{4}-(0[1-9]|1[0-2])$"


def _to_read(tx: models.Transaction) -> schemas.TransactionWithAccount:
    return schemas.TransactionWithAccount(
        id=tx.id,
        account_id=tx.account_id,
        account_name=tx.account.name if tx.account else None,
        amount=cents_to_dollars(tx.amount_cents),
        category=tx.category,
        merchant=tx.merchant,
        date=tx.date,
        description=tx.description,
    )


@router.get("/", response_model=list[schemas.TransactionWithAccount])
def list_transactions(
    account_id: int | None = None,
    month: str | None = Query(None, pattern=MONTH),
    category: str | None = None,
    q: str | None = Query(None, max_length=100),
    limit: int = Query(200, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: models.User = Depends(current_user),
):
    query = db.query(models.Transaction).join(models.Account).filter(models.Account.user_id == user.id)
    if account_id is not None:
        query = query.filter(models.Transaction.account_id == account_id)
    if month:
        start, end = month_bounds(month)
        query = query.filter(models.Transaction.date.between(start, end))
    if category:
        query = query.filter(func.lower(models.Transaction.category) == category.lower())
    if q:
        like = f"%{q.strip()}%"
        query = query.filter(
            or_(
                models.Transaction.merchant.ilike(like),
                models.Transaction.category.ilike(like),
                models.Transaction.description.ilike(like),
            )
        )
    rows = (
        query.order_by(models.Transaction.date.desc(), models.Transaction.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [_to_read(t) for t in rows]


@router.get("/categories", response_model=list[str])
def list_categories(db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    query = db.query(models.Transaction.category).join(models.Account).distinct().filter(models.Account.user_id == user.id)
    return sorted(c for (c,) in query.all() if c)


@router.post("/", response_model=schemas.TransactionWithAccount, status_code=201)
def create_transaction(
    tx: schemas.TransactionCreate, db: Session = Depends(get_db), user: models.User = Depends(current_user)
):
    account = db.get(models.Account, tx.account_id)
    if not account or account.user_id != user.id:
        raise HTTPException(status_code=404, detail="Account not found")
    db_tx = models.Transaction(
        account_id=tx.account_id,
        amount_cents=dollars_to_cents(tx.amount),
        date=tx.date,
        merchant=tx.merchant,
        category=tx.category.lower() if tx.category else None,
        description=tx.description,
    )
    db.add(db_tx)
    db.commit()
    db.refresh(db_tx)
    return _to_read(db_tx)
