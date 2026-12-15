"""Monthly report: income, spending, and spending by category vs last month."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app import currency, models, schemas
from app.database import get_db
from app.security import current_user
from app.money import cents_to_dollars, month_bounds, previous_month
from app.routers.budgets import NON_SPENDING, spent_by_category_cents

router = APIRouter()


@router.get("/monthly", response_model=schemas.MonthlyReport)
def monthly_report(
    month: str = Query(..., pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    db: Session = Depends(get_db),
    user: models.User = Depends(current_user),
):
    user_id = user.id
    start, end = month_bounds(month)
    base = (
        db.query(models.Transaction)
        .join(models.Account)
        .filter(currency.owned(db, user_id), models.Transaction.date.between(start, end))
    )
    income_cents = int(
        base.filter(
            models.Transaction.amount_cents > 0,
            func.coalesce(func.lower(models.Transaction.category), "").notin_(NON_SPENDING),
        )
        .with_entities(func.coalesce(func.sum(models.Transaction.amount_cents), 0))
        .scalar()
    )
    count = base.count()

    current = spent_by_category_cents(db, user_id, month)
    previous = spent_by_category_cents(db, user_id, previous_month(month))
    categories = sorted(
        (
            schemas.CategoryTotal(
                category=cat,
                spent_amount=cents_to_dollars(current.get(cat, 0)),
                previous_amount=cents_to_dollars(previous.get(cat, 0)),
            )
            for cat in set(current) | set(previous)
        ),
        key=lambda c: (-c.spent_amount, c.category),
    )
    return schemas.MonthlyReport(
        month=month,
        income_amount=cents_to_dollars(income_cents),
        spent_amount=cents_to_dollars(sum(current.values())),
        previous_spent_amount=cents_to_dollars(sum(previous.values())),
        transaction_count=count,
        categories=categories,
    )
