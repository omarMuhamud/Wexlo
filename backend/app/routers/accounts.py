"""Accounts: listed in the working currency; Plaid sync and M-Pesa statements create them."""

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app import currency, models
from app.imports.mpesa import MAX_BYTES, StatementError, parse_statement
from app.imports.personal import import_personal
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
    currency: str


class CurrencyRead(BaseModel):
    currency: str  # the one totals are shown in now
    available: list[str]  # every currency the user has accounts in, most used first


class PersonalImportRead(BaseModel):
    imported_count: int
    duplicate_count: int
    skipped_count: int
    period_start: str | None
    period_end: str | None


@router.get("/", response_model=list[AccountRead])
def list_accounts(db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    rows = db.query(models.Account).filter(currency.owned(db, user.id)).order_by(models.Account.id).all()
    return [AccountRead(id=a.id, name=a.name, type=a.type, balance=cents_to_dollars(a.balance_cents or 0),
                        linked=a.plaid_account_id is not None, currency=a.currency) for a in rows]


@router.get("/currency", response_model=CurrencyRead)
def working_currency(db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    return CurrencyRead(currency=currency.current(db, user.id), available=currency.currencies(db, user.id))


@router.post("/mpesa", response_model=PersonalImportRead, status_code=201)
async def import_mpesa(
    file: UploadFile = File(...),
    password: str | None = Form(None),  # the statement code; used in memory only, never stored or logged
    db: Session = Depends(get_db),
    user: models.User = Depends(current_user),
):
    """Add an M-Pesa statement (PDF from *334#, or CSV/Excel) to the user's M-Pesa account, in KES."""
    data = await file.read(MAX_BYTES + 1)
    try:
        st = parse_statement(data, file.filename or "", password)
    except StatementError as e:
        raise HTTPException(status_code=422, detail=str(e))
    imp = import_personal(db, user, st)
    return PersonalImportRead(imported_count=imp.imported_count, duplicate_count=imp.duplicate_count,
                              skipped_count=imp.skipped_count,
                              period_start=imp.period_start.isoformat() if imp.period_start else None,
                              period_end=imp.period_end.isoformat() if imp.period_end else None)
