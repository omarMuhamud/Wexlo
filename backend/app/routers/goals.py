"""Goals endpoints — the pattern every other router follows.

Money rule: dollars in, cents in the DB. monthly_cents is computed by the
goal engine (M2); until then it is target / months remaining.
"""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import models, schemas
from app.database import get_db

router = APIRouter()


def dollars_to_cents(amount: float) -> int:
    """Convert an API dollar amount to integer cents without float math."""
    return int((Decimal(str(amount)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def split_evenly_cents(total_cents: int, months: int) -> int:
    """Monthly share of total_cents, rounded half-up, in integer math only."""
    return (total_cents + months // 2) // months


def _to_read(goal: models.Goal) -> schemas.GoalRead:
    return schemas.GoalRead(
        id=goal.id,
        user_id=goal.user_id,
        name=goal.name,
        kind=goal.kind,
        target_amount=goal.target_cents / 100,
        saved_amount=goal.saved_cents / 100,
        target_date=goal.target_date,
        monthly_amount=(goal.monthly_cents / 100) if goal.monthly_cents else None,
    )


@router.get("/", response_model=list[schemas.GoalRead])
def list_goals(db: Session = Depends(get_db)):
    return [_to_read(g) for g in db.query(models.Goal).all()]


@router.post("/", response_model=schemas.GoalRead, status_code=201)
def create_goal(goal: schemas.GoalCreate, db: Session = Depends(get_db)):
    user = db.get(models.User, goal.user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    months_left = max(
        1,
        (goal.target_date.year - date.today().year) * 12
        + (goal.target_date.month - date.today().month),
    )
    target_cents = dollars_to_cents(goal.target_amount)
    db_goal = models.Goal(
        user_id=goal.user_id,
        name=goal.name,
        kind=goal.kind,
        target_cents=target_cents,
        target_date=goal.target_date,
        monthly_cents=split_evenly_cents(target_cents, months_left),
    )
    db.add(db_goal)
    db.commit()
    db.refresh(db_goal)
    return _to_read(db_goal)
