"""Goals + the goal engine (M2).

Money rule: dollars in, cents in the DB. Goal.saved_cents is a cache of the
sum of its contributions. The plan is recomputed on every read from fresh
transactions, so it adjusts automatically when income or spending changes.
"""

import datetime as dt
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app import models, schemas
from app.database import get_db
from app.goal_engine import GoalInput, build_plan, what_if
from app.money import cents_to_dollars, dollars_to_cents, month_bounds, previous_month
from app.routers.budgets import NON_SPENDING
from app.security import current_user

router = APIRouter()

CAPACITY_MONTHS = 3


# ---------- shapes ----------
class GoalPatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=80)
    target_amount: float | None = Field(None, gt=0)
    target_date: date | None = None


class ContributionIn(BaseModel):
    amount: float  # negative = withdrawal
    date: dt.date | None = None
    note: str | None = Field(None, max_length=140)


class ContributionRead(BaseModel):
    id: int
    amount: float
    date: dt.date
    note: str | None


class Step(BaseModel):
    label: str
    amount: float | None = None
    value: str | None = None


class GoalPlanRead(BaseModel):
    id: int
    name: str
    target_amount: float
    saved_amount: float
    target_date: date
    remaining_amount: float
    months_left: int
    required_monthly: float
    allocated_monthly: float
    status: str
    pace_amount: float
    projected_date: date | None
    math: list[Step]


class PlanRead(BaseModel):
    capacity_monthly: float | None
    capacity_months: int
    total_required_monthly: float
    shortfall_monthly: float
    goals: list[GoalPlanRead]
    math: list[Step]


class WhatIfRead(BaseModel):
    monthly: float
    months: int | None
    finish: date | None
    on_time: bool | None
    projection: list[tuple[date, float]]
    category_avg_monthly: float | None
    math: list[Step]


# ---------- helpers ----------
def _steps(math) -> list[Step]:
    return [Step(label=s.label, amount=cents_to_dollars(s.cents) if s.cents is not None else None, value=s.value) for s in math]


def _to_read(goal: models.Goal) -> schemas.GoalRead:
    return schemas.GoalRead(
        id=goal.id,
        user_id=goal.user_id,
        name=goal.name,
        kind=goal.kind,
        target_amount=cents_to_dollars(goal.target_cents),
        saved_amount=cents_to_dollars(goal.saved_cents or 0),
        target_date=goal.target_date,
        monthly_amount=cents_to_dollars(goal.monthly_cents) if goal.monthly_cents else None,
    )


def _own_goal(db: Session, user: models.User, goal_id: int) -> models.Goal:
    goal = db.get(models.Goal, goal_id)
    if not goal or goal.user_id != user.id:
        raise HTTPException(status_code=404, detail="Goal not found")
    return goal


def _goal_input(g: models.Goal) -> GoalInput:
    created = g.created_at.date() if g.created_at else date.today()
    return GoalInput(g.id, g.name, g.target_cents, g.saved_cents or 0, g.target_date, created)


def _tx_sum(db: Session, user_id: int, month: str, positive: bool) -> int:
    start, end = month_bounds(month)
    q = (
        db.query(func.coalesce(func.sum(models.Transaction.amount_cents), 0))
        .join(models.Account)
        .filter(
            models.Account.user_id == user_id,
            models.Transaction.date.between(start, end),
            func.coalesce(func.lower(models.Transaction.category), "").notin_(NON_SPENDING),
            (models.Transaction.amount_cents > 0) if positive else (models.Transaction.amount_cents < 0),
        )
    )
    return int(q.scalar())


def monthly_net_history(db: Session, user_id: int, today: date) -> list[int]:
    """income - spending for each of the last complete months that have data."""
    out = []
    month = previous_month(f"{today.year:04d}-{today.month:02d}")
    for _ in range(CAPACITY_MONTHS):
        income = _tx_sum(db, user_id, month, True)
        spent = -_tx_sum(db, user_id, month, False)
        if income or spent:
            out.append(income - spent)
        month = previous_month(month)
    return out


def _category_avg(db: Session, user_id: int, category: str, today: date) -> int | None:
    month = previous_month(f"{today.year:04d}-{today.month:02d}")
    totals = []
    for _ in range(CAPACITY_MONTHS):
        start, end = month_bounds(month)
        s = (
            db.query(func.coalesce(func.sum(models.Transaction.amount_cents), 0))
            .join(models.Account)
            .filter(models.Account.user_id == user_id, models.Transaction.date.between(start, end),
                    func.lower(models.Transaction.category) == category.lower(), models.Transaction.amount_cents < 0)
            .scalar()
        )
        if s:
            totals.append(-int(s))
        month = previous_month(month)
    return sum(totals) // len(totals) if totals else None


def _add_contribution(db: Session, goal: models.Goal, cents: int, when: date, note: str | None) -> models.GoalContribution:
    c = models.GoalContribution(goal_id=goal.id, amount_cents=cents, date=when, note=note)
    db.add(c)
    goal.saved_cents = (goal.saved_cents or 0) + cents
    return c


# ---------- goals ----------
@router.get("/", response_model=list[schemas.GoalRead])
def list_goals(db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    return [_to_read(g) for g in db.query(models.Goal).filter_by(user_id=user.id).order_by(models.Goal.id).all()]


@router.post("/", response_model=schemas.GoalRead, status_code=201)
def create_goal(goal: schemas.GoalCreate, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    if goal.target_date < date.today():
        raise HTTPException(status_code=422, detail="Target date is in the past")
    db_goal = models.Goal(
        user_id=user.id, name=goal.name, kind=goal.kind,
        target_cents=dollars_to_cents(goal.target_amount), saved_cents=0, target_date=goal.target_date,
    )
    db.add(db_goal)
    db.flush()
    start = dollars_to_cents(goal.saved_amount)
    if start:
        _add_contribution(db, db_goal, start, date.today(), "Starting balance")
    plan = build_plan([_goal_input(db_goal)], [], date.today())
    db_goal.monthly_cents = plan.goals[0].required_monthly_cents or None
    db.commit()
    db.refresh(db_goal)
    return _to_read(db_goal)


@router.patch("/{goal_id}", response_model=schemas.GoalRead)
def update_goal(goal_id: int, body: GoalPatch, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    goal = _own_goal(db, user, goal_id)
    if body.name is not None:
        goal.name = body.name.strip()
    if body.target_amount is not None:
        goal.target_cents = dollars_to_cents(body.target_amount)
    if body.target_date is not None:
        goal.target_date = body.target_date
    db.commit()
    db.refresh(goal)
    return _to_read(goal)


@router.delete("/{goal_id}", status_code=204)
def delete_goal(goal_id: int, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    goal = _own_goal(db, user, goal_id)
    db.query(models.GoalContribution).filter_by(goal_id=goal.id).delete()
    db.delete(goal)
    db.commit()


# ---------- the engine ----------
@router.get("/plan", response_model=PlanRead)
def goal_plan(db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    today = date.today()
    goals = db.query(models.Goal).filter_by(user_id=user.id).all()
    plan = build_plan([_goal_input(g) for g in goals], monthly_net_history(db, user.id, today), today)
    by_id = {g.id: g for g in goals}
    for gp in plan.goals:  # persist the auto-adjusted monthly target
        by_id[gp.id].monthly_cents = gp.required_monthly_cents or None
    db.commit()
    return PlanRead(
        capacity_monthly=cents_to_dollars(plan.capacity_cents) if plan.capacity_cents is not None else None,
        capacity_months=plan.capacity_months,
        total_required_monthly=cents_to_dollars(plan.total_required_cents),
        shortfall_monthly=cents_to_dollars(plan.shortfall_cents),
        math=_steps(plan.math),
        goals=[
            GoalPlanRead(
                id=gp.id, name=gp.name,
                target_amount=cents_to_dollars(by_id[gp.id].target_cents),
                saved_amount=cents_to_dollars(by_id[gp.id].saved_cents or 0),
                target_date=by_id[gp.id].target_date,
                remaining_amount=cents_to_dollars(gp.remaining_cents), months_left=gp.months_left,
                required_monthly=cents_to_dollars(gp.required_monthly_cents),
                allocated_monthly=cents_to_dollars(gp.allocated_monthly_cents),
                status=gp.status, pace_amount=cents_to_dollars(gp.pace_cents),
                projected_date=gp.projected_date, math=_steps(gp.math),
            )
            for gp in plan.goals
        ],
    )


@router.get("/{goal_id}/what-if", response_model=WhatIfRead)
def goal_what_if(
    goal_id: int,
    monthly: float = Query(..., ge=0, le=1_000_000),
    cut_category: str | None = Query(None, max_length=40),
    cut_amount: float = Query(0, ge=0, le=1_000_000),
    db: Session = Depends(get_db),
    user: models.User = Depends(current_user),
):
    goal = _own_goal(db, user, goal_id)
    today = date.today()
    extra = dollars_to_cents(cut_amount) if cut_category else 0
    avg = _category_avg(db, user.id, cut_category, today) if cut_category else None
    w = what_if(_goal_input(goal), dollars_to_cents(monthly), today, extra, f"Cut {cut_category}" if cut_category else None)
    math = _steps(w.math)
    if avg is not None:
        math.insert(0, Step(label=f"You average on {cut_category}", amount=cents_to_dollars(avg)))
    return WhatIfRead(
        monthly=cents_to_dollars(w.monthly_cents), months=w.months, finish=w.finish, on_time=w.on_time,
        projection=[(d, cents_to_dollars(c)) for d, c in w.projection],
        category_avg_monthly=cents_to_dollars(avg) if avg is not None else None, math=math,
    )


# ---------- contributions ----------
@router.get("/{goal_id}/contributions", response_model=list[ContributionRead])
def list_contributions(goal_id: int, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    goal = _own_goal(db, user, goal_id)
    rows = (db.query(models.GoalContribution).filter_by(goal_id=goal.id)
            .order_by(models.GoalContribution.date.desc(), models.GoalContribution.id.desc()).all())
    return [ContributionRead(id=c.id, amount=cents_to_dollars(c.amount_cents), date=c.date, note=c.note) for c in rows]


@router.post("/{goal_id}/contributions", response_model=schemas.GoalRead, status_code=201)
def add_contribution(goal_id: int, body: ContributionIn, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    goal = _own_goal(db, user, goal_id)
    cents = dollars_to_cents(body.amount)
    if cents == 0:
        raise HTTPException(status_code=422, detail="Amount can't be zero")
    if (goal.saved_cents or 0) + cents < 0:
        raise HTTPException(status_code=422, detail="That would take the goal below $0")
    _add_contribution(db, goal, cents, body.date or date.today(), body.note)
    db.commit()
    db.refresh(goal)
    return _to_read(goal)


@router.delete("/{goal_id}/contributions/{contribution_id}", response_model=schemas.GoalRead)
def delete_contribution(goal_id: int, contribution_id: int, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    goal = _own_goal(db, user, goal_id)
    c = db.get(models.GoalContribution, contribution_id)
    if not c or c.goal_id != goal.id:
        raise HTTPException(status_code=404, detail="Contribution not found")
    goal.saved_cents = (goal.saved_cents or 0) - c.amount_cents
    db.delete(c)
    db.commit()
    db.refresh(goal)
    return _to_read(goal)
