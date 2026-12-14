"""Accounts (read-only for now; Plaid sync creates and updates them)."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app import models
from app.database import get_db
from app.money import cents_to_dollars
from app.security import current_user

router = APIRouter()


class AccountRead(BaseModel):
    id: int
    name: str
    type: str
    balance: float
    linked: bool


@router.get("/", response_model=list[AccountRead])
def list_accounts(db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    rows = db.query(models.Account).filter_by(user_id=user.id).order_by(models.Account.id).all()
    return [AccountRead(id=a.id, name=a.name, type=a.type, balance=cents_to_dollars(a.balance_cents or 0),
                        linked=a.plaid_account_id is not None) for a in rows]
