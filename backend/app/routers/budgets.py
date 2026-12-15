"""Budgets: monthly spending caps per category, returned with what has
been spent so far so the UI can draw progress without doing money math."""

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app import currency, models, schemas
from app.database import get_db
from app.security import current_user
from app.money import cents_to_dollars, dollars_to_cents, month_bounds

router = APIRouter()

# Money moving between your own accounts is neither income nor spending.
NON_SPENDING = ("transfer",)


def spent_by_category_cents(db: Session, user_id: int, month: str) -> dict[str, int]:
    """Money out (as positive integer cents) per lower-cased category for a month."""
    start, end = month_bounds(month)
    rows = (
        db.query(func.lower(models.Transaction.category), func.sum(models.Transaction.amount_cents))
        .join(models.Account)
        .filter(
            currency.owned(db, user_id),
            models.Transaction.date.between(start, end),
            models.Transaction.amount_cents < 0,
            func.coalesce(func.lower(models.Transaction.category), "").notin_(NON_SPENDING),
        )
        .group_by(func.lower(models.Transaction.category))
        .all()
    )
    return {(cat or "uncategorized"): -int(total) for cat, total in rows}


def _to_read(b: models.Budget, spent_cents: int) -> schemas.BudgetRead:
    return schemas.BudgetRead(
        id=b.id,
        user_id=b.user_id,
        category=b.category,
        month=b.month,
        limit_amount=cents_to_dollars(b.limit_cents),
        spent_amount=cents_to_dollars(spent_cents),
    )


@router.get("/", response_model=list[schemas.BudgetRead])
def list_budgets(
    month: str = Query(..., pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    db: Session = Depends(get_db),
    user: models.User = Depends(current_user),
):
    user_id = user.id
    budgets = (
        db.query(models.Budget)
        .filter(models.Budget.user_id == user_id, models.Budget.month == month)
        .order_by(models.Budget.category)
        .all()
    )
    spent = spent_by_category_cents(db, user_id, month)
    return [_to_read(b, spent.get(b.category.lower(), 0)) for b in budgets]


@router.post("/", response_model=schemas.BudgetRead, status_code=201)
def create_budget(budget: schemas.BudgetCreate, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    category = budget.category.strip().lower()
    exists = (
        db.query(models.Budget)
        .filter_by(user_id=user.id, month=budget.month)
        .filter(func.lower(models.Budget.category) == category)
        .first()
    )
    if exists:
        raise HTTPException(status_code=409, detail="A budget for this category and month already exists")
    db_budget = models.Budget(
        user_id=user.id,
        category=category,
        month=budget.month,
        limit_cents=dollars_to_cents(budget.limit_amount),
    )
    db.add(db_budget)
    db.commit()
    db.refresh(db_budget)
    spent = spent_by_category_cents(db, user.id, budget.month)
    return _to_read(db_budget, spent.get(category, 0))


class CopyIn(BaseModel):
    from_month: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    to_month: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")


@router.post("/copy", response_model=list[schemas.BudgetRead])
def copy_budgets(body: CopyIn, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    """Copy last month's caps into a new month, skipping categories that already have one."""
    existing = {
        b.category.lower()
        for b in db.query(models.Budget).filter_by(user_id=user.id, month=body.to_month).all()
    }
    for b in db.query(models.Budget).filter_by(user_id=user.id, month=body.from_month).all():
        if b.category.lower() not in existing:
            db.add(models.Budget(user_id=user.id, category=b.category, month=body.to_month, limit_cents=b.limit_cents))
    db.commit()
    return list_budgets(month=body.to_month, db=db, user=user)


@router.patch("/{budget_id}", response_model=schemas.BudgetRead)
def update_budget(
    budget_id: int, update: schemas.BudgetUpdate, db: Session = Depends(get_db), user: models.User = Depends(current_user)
):
    b = db.get(models.Budget, budget_id)
    if not b or b.user_id != user.id:
        raise HTTPException(status_code=404, detail="Budget not found")
    b.limit_cents = dollars_to_cents(update.limit_amount)
    db.commit()
    db.refresh(b)
    spent = spent_by_category_cents(db, b.user_id, b.month)
    return _to_read(b, spent.get(b.category.lower(), 0))
