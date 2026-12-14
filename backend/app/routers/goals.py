"""Goals endpoints — the pattern every other router follows.

Money rule: dollars in, cents in the DB. monthly_cents is computed by the
goal engine (M2); until then it is target / months remaining.
"""

from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app import models, schemas
from app.database import get_db
from app.money import dollars_to_cents
from app.security import current_user

router = APIRouter()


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
def list_goals(db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    return [_to_read(g) for g in db.query(models.Goal).filter_by(user_id=user.id).order_by(models.Goal.id).all()]


@router.post("/", response_model=schemas.GoalRead, status_code=201)
def create_goal(goal: schemas.GoalCreate, db: Session = Depends(get_db), user: models.User = Depends(current_user)):

    months_left = max(
        1,
        (goal.target_date.year - date.today().year) * 12
        + (goal.target_date.month - date.today().month),
    )
    target_cents = dollars_to_cents(goal.target_amount)
    db_goal = models.Goal(
        user_id=user.id,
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
