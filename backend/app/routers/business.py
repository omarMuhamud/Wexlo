"""Wexlo Business API (Phase 2): businesses, the ledger, statement imports.

Every route checks that the signed-in user is a member of the business;
changing the books (imports, categories) is for the owner.
"""

from datetime import date, datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import models
from app.business import insights, ledger
from app.database import get_db
from app.imports.mpesa import MAX_BYTES, StatementError, parse_statement
from app.money import cents_to_dollars
from app.security import current_user

router = APIRouter()


# ---------- shapes ----------
class BusinessIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    kra_pin: str | None = Field(None, max_length=20)


class BusinessRead(BaseModel):
    id: int
    name: str
    kra_pin: str | None
    currency: str
    role: str


class AccountRead(BaseModel):
    code: str
    name: str
    type: str
    balance: float  # in the business currency (KES), natural direction


class ImportRead(BaseModel):
    id: int
    format: str
    period_start: date | None
    period_end: date | None
    row_count: int
    imported_count: int
    duplicate_count: int
    skipped_count: int
    created_at: datetime | None


class EntryRead(BaseModel):
    id: int
    date: date
    memo: str | None
    source: str
    amount: float  # + money in, - money out (M-Pesa side); 0 for other entries
    account_code: str
    account_name: str
    needs_review: bool


class CategorizeIn(BaseModel):
    account_code: str = Field(..., pattern=r"^\d{4}$")
    remember: str | None = Field(None, max_length=80)  # text to match future statement rows


# ---------- access ----------
def membership(db: Session, user: models.User, business_id: int) -> tuple[models.Business, models.BusinessMember]:
    m = db.query(models.BusinessMember).filter_by(business_id=business_id, user_id=user.id).first()
    biz = db.get(models.Business, business_id) if m else None
    if not m or not biz:
        raise HTTPException(status_code=404, detail="Business not found")
    return biz, m


def owner_only(db: Session, user: models.User, business_id: int) -> models.Business:
    biz, m = membership(db, user, business_id)
    if m.role != "owner":
        raise HTTPException(status_code=403, detail="Only the owner can change the books")
    return biz


# ---------- businesses ----------
@router.post("", response_model=BusinessRead, status_code=201)
def create_business(body: BusinessIn, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    biz = models.Business(owner_id=user.id, name=body.name.strip(), kra_pin=(body.kra_pin or "").strip().upper() or None)
    db.add(biz)
    db.flush()
    db.add(models.BusinessMember(business_id=biz.id, user_id=user.id, role="owner"))
    ledger.seed_chart(db, biz)
    db.commit()
    return BusinessRead(id=biz.id, name=biz.name, kra_pin=biz.kra_pin, currency=biz.currency, role="owner")


@router.get("", response_model=list[BusinessRead])
def my_businesses(db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    rows = (
        db.query(models.Business, models.BusinessMember.role)
        .join(models.BusinessMember, models.BusinessMember.business_id == models.Business.id)
        .filter(models.BusinessMember.user_id == user.id)
        .order_by(models.Business.id)
        .all()
    )
    return [BusinessRead(id=b.id, name=b.name, kra_pin=b.kra_pin, currency=b.currency, role=role) for b, role in rows]


@router.get("/{business_id}/accounts", response_model=list[AccountRead])
def chart(business_id: int, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    membership(db, user, business_id)
    bal = ledger.balances(db, business_id)
    accts = sorted(ledger.accounts_by_code(db, business_id).values(), key=lambda a: a.code)
    return [AccountRead(code=a.code, name=a.name, type=a.type, balance=cents_to_dollars(bal.get(a.code, 0))) for a in accts]


# ---------- statements ----------
@router.post("/{business_id}/imports", response_model=ImportRead, status_code=201)
async def upload_statement(
    business_id: int,
    file: UploadFile = File(...),
    password: str | None = Form(None),  # the statement code; used in memory only, never stored or logged
    db: Session = Depends(get_db),
    user: models.User = Depends(current_user),
):
    biz = owner_only(db, user, business_id)
    data = await file.read(MAX_BYTES + 1)  # the file stays in memory and is dropped after reading
    try:
        st = parse_statement(data, file.filename or "", password)
    except StatementError as e:
        raise HTTPException(status_code=422, detail=str(e))
    try:
        imp = ledger.import_statement(db, user, biz, st)
    except ledger.LedgerError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return ImportRead.model_validate(imp, from_attributes=True)


@router.get("/{business_id}/imports", response_model=list[ImportRead])
def list_imports(business_id: int, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    membership(db, user, business_id)
    rows = db.query(models.StatementImport).filter_by(business_id=business_id).order_by(models.StatementImport.id.desc()).all()
    return [ImportRead.model_validate(r, from_attributes=True) for r in rows]


# ---------- entries ----------
def _entry_read(e: models.JournalEntry, by_id: dict[int, models.LedgerAccount], mpesa_id: int) -> EntryRead:
    mp = next((ln for ln in e.lines if ln.account_id == mpesa_id), None)
    other = next((ln for ln in e.lines if ln.account_id != mpesa_id), e.lines[0])
    amount = (mp.debit_cents - mp.credit_cents) if mp else 0
    acct = by_id[other.account_id]
    return EntryRead(id=e.id, date=e.date, memo=e.memo, source=e.source, amount=cents_to_dollars(amount),
                     account_code=acct.code, account_name=acct.name, needs_review=acct.code in ledger.REVIEW_CODES)


@router.get("/{business_id}/entries", response_model=list[EntryRead])
def list_entries(
    business_id: int,
    needs_review: bool = False,
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    user: models.User = Depends(current_user),
):
    membership(db, user, business_id)
    accts = ledger.accounts_by_code(db, business_id)
    by_id = {a.id: a for a in accts.values()}
    q = db.query(models.JournalEntry).filter_by(business_id=business_id)
    if needs_review:
        review_ids = [accts[c].id for c in ledger.REVIEW_CODES]
        q = q.join(models.JournalLine).filter(models.JournalLine.account_id.in_(review_ids))
    rows = q.order_by(models.JournalEntry.date.desc(), models.JournalEntry.id.desc()).limit(limit).all()
    return [_entry_read(e, by_id, accts[ledger.MPESA].id) for e in rows]


@router.patch("/{business_id}/entries/{entry_id}", response_model=EntryRead)
def categorize(business_id: int, entry_id: int, body: CategorizeIn, db: Session = Depends(get_db),
               user: models.User = Depends(current_user)):
    owner_only(db, user, business_id)
    entry = db.get(models.JournalEntry, entry_id)
    if not entry or entry.business_id != business_id:
        raise HTTPException(status_code=404, detail="Entry not found")
    accts = ledger.accounts_by_code(db, business_id)
    target = accts.get(body.account_code)
    if not target or target.code == ledger.MPESA:
        raise HTTPException(status_code=422, detail="Pick another account")
    try:
        ledger.recategorize(db, business_id, entry, target, body.remember)
    except ledger.LedgerError as e:
        raise HTTPException(status_code=422, detail=str(e))
    db.refresh(entry)
    return _entry_read(entry, {a.id: a for a in accts.values()}, accts[ledger.MPESA].id)


@router.get("/{business_id}/audit")
def gap_audit(business_id: int, start: date | None = None, end: date | None = None,
              db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    """The one-page gap audit. Amounts are in cents (KES) and every insight lists its math."""
    biz = owner_only(db, user, business_id)
    if start and end and start > end:
        raise HTTPException(status_code=422, detail="Start must be before end")
    return insights.audit(db, biz, start, end)
