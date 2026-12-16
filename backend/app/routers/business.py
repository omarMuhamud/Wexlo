"""Wexlo Business API (Phase 2): businesses, the ledger, statement imports.

Every route checks that the signed-in user is a member of the business;
changing the books (imports, categories) is for the owner.
"""

from datetime import date, datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app import models
from app.business import briefing, cash, debtors, forecast, insights, ledger, payroll, pos, shield
from app.database import get_db
from app.imports.mpesa import MAX_BYTES, StatementError, parse_statement
from app.money import cents_to_dollars, dollars_to_cents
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
    sales_mode: str = "close"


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


def member(db: Session, user: models.User, business_id: int) -> tuple[models.Business, bool]:
    """Owner or staff: (business, is_owner). Staff can sell, receive stock and close the till."""
    biz, m = membership(db, user, business_id)
    return biz, m.role == "owner"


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
    return BusinessRead(id=biz.id, name=biz.name, kra_pin=biz.kra_pin, currency=biz.currency, role="owner",
                        sales_mode=biz.sales_mode or "close")


@router.get("", response_model=list[BusinessRead])
def my_businesses(db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    rows = (
        db.query(models.Business, models.BusinessMember.role)
        .join(models.BusinessMember, models.BusinessMember.business_id == models.Business.id)
        .filter(models.BusinessMember.user_id == user.id)
        .order_by(models.Business.id)
        .all()
    )
    return [BusinessRead(id=b.id, name=b.name, kra_pin=b.kra_pin, currency=b.currency, role=role,
                         sales_mode=b.sales_mode or "close") for b, role in rows]


class BusinessPatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=80)
    sales_mode: str | None = Field(None, pattern=r"^(close|quick|stock)$")


@router.patch("/{business_id}", response_model=BusinessRead)
def edit_business(business_id: int, body: BusinessPatch, db: Session = Depends(get_db),
                  user: models.User = Depends(current_user)):
    biz = owner_only(db, user, business_id)
    if body.name:
        biz.name = body.name.strip()
    if body.sales_mode:
        biz.sales_mode = body.sales_mode
    db.commit()
    return BusinessRead(id=biz.id, name=biz.name, kra_pin=biz.kra_pin, currency=biz.currency, role="owner",
                        sales_mode=biz.sales_mode)


@router.get("/{business_id}/accounts", response_model=list[AccountRead])
def chart(business_id: int, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    _, is_owner = member(db, user, business_id)
    bal = ledger.balances(db, business_id) if is_owner else {}  # staff get the names (cash-up), not balances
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
    owner_only(db, user, business_id)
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
    owner_only(db, user, business_id)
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


# ---------- Wexlo Shield: which money in is really income ----------
class SenderIn(BaseModel):
    sender: str = Field(..., min_length=1, max_length=80)  # the sender key Shield showed
    type: str = Field(..., pattern=r"^(customer|family|chama|lender|own|supplier|other)$")
    name: str | None = Field(None, max_length=80)
    note: str | None = Field(None, max_length=200)


class LabelIn(BaseModel):
    kind: str = Field(..., pattern=r"^(sale|other_income|debt_repaid|own_transfer|family|chama|loan|refund)$")
    note: str | None = Field(None, max_length=200)


def _period(start: date | None, end: date | None) -> None:
    if start and end and start > end:
        raise HTTPException(status_code=422, detail="Start must be before end")


@router.get("/{business_id}/shield")
def shield_summary(business_id: int, start: date | None = None, end: date | None = None,
                   db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    """Money in, sorted: sales vs money that isn't income, and the senders still to name."""
    biz = owner_only(db, user, business_id)
    _period(start, end)
    return shield.summary(db, biz, start, end)


@router.post("/{business_id}/shield/senders")
def shield_sender(business_id: int, body: SenderIn, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    biz = owner_only(db, user, business_id)
    try:
        return shield.sort_sender(db, biz, body.sender, body.type, body.name, body.note)
    except ledger.LedgerError as e:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(e))


@router.patch("/{business_id}/shield/entries/{entry_id}")
def shield_label(business_id: int, entry_id: int, body: LabelIn, db: Session = Depends(get_db),
                 user: models.User = Depends(current_user)):
    biz = owner_only(db, user, business_id)
    entry = db.query(models.JournalEntry).filter_by(id=entry_id, business_id=biz.id).first()
    if not entry:
        raise HTTPException(status_code=404, detail="Entry not found")
    try:
        return shield.label_entry(db, biz, entry, body.kind, body.note)
    except ledger.LedgerError as e:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(e))


@router.get("/{business_id}/shield/report")
def shield_report(business_id: int, start: date | None = None, end: date | None = None,
                  db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    """The deposit explanation, line by line, for KRA or a tax agent."""
    biz = owner_only(db, user, business_id)
    _period(start, end)
    return shield.report(db, biz, start, end)


@router.get("/{business_id}/audit")
def gap_audit(business_id: int, start: date | None = None, end: date | None = None,
              db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    """The one-page gap audit. Amounts are in cents (KES) and every insight lists its math."""
    biz = owner_only(db, user, business_id)
    if start and end and start > end:
        raise HTTPException(status_code=422, detail="Start must be before end")
    return insights.audit(db, biz, start, end)



# ---------- daily advisor (B2) ----------
@router.get("/{business_id}/today")
def today(business_id: int, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    """Cash now, the 30-day forecast, safe-to-take and the restock fund. Amounts in cents (KES)."""
    biz = owner_only(db, user, business_id)
    return forecast.advisor(db, biz)


# ---------- staff and pay ----------
class StaffIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    phone: str | None = Field(None, max_length=20)
    pay: float = Field(..., gt=0, le=10_000_000)  # KES per period
    pay_period: str = Field("monthly", pattern=r"^(monthly|weekly|daily)$")
    pay_day: int | None = Field(None, ge=0, le=31)  # day of month, or weekday 0=Mon..6=Sun


class StaffPatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=80)
    phone: str | None = Field(None, max_length=20)
    pay: float | None = Field(None, gt=0, le=10_000_000)
    pay_period: str | None = Field(None, pattern=r"^(monthly|weekly|daily)$")
    pay_day: int | None = Field(None, ge=0, le=31)
    active: bool | None = None


class StaffRead(BaseModel):
    id: int
    name: str
    phone: str | None
    pay: float
    pay_period: str
    pay_day: int | None
    active: bool
    advances_owed: float
    last_paid: date | None
    login_phone: str | None = None  # set when this person can sign in to Sell and Cash-up


class PayIn(BaseModel):
    kind: str = Field(..., pattern=r"^(salary|advance)$")
    amount: float = Field(..., gt=0, le=10_000_000)
    date: date
    method: str = Field("mpesa", pattern=r"^(mpesa|cash|statement)$")
    statement_entry_id: int | None = None
    deduct_advance: float | None = Field(None, ge=0)  # salary only; default: everything owed
    note: str | None = Field(None, max_length=120)


class PayRead(BaseModel):
    id: int
    staff_id: int
    date: date
    kind: str
    amount: float
    advance_deducted: float
    paid_out: float
    method: str
    note: str | None


def _staff_read(db: Session, s: models.Staff) -> StaffRead:
    m = db.query(models.BusinessMember).filter_by(business_id=s.business_id, staff_id=s.id).first()
    login = db.get(models.User, m.user_id).phone if m else None
    last = (db.query(func.max(models.PayRecord.date))
            .filter(models.PayRecord.staff_id == s.id, models.PayRecord.kind == "salary").scalar())
    return StaffRead(id=s.id, name=s.name, phone=s.phone, pay=cents_to_dollars(s.pay_cents), pay_period=s.pay_period,
                     pay_day=s.pay_day, active=s.active,
                     advances_owed=cents_to_dollars(payroll.outstanding_advances(db, s.id)), last_paid=last,
                     login_phone=login)


def _pay_read(r: models.PayRecord) -> PayRead:
    paid = r.amount_cents - (r.advance_deducted_cents or 0)
    return PayRead(id=r.id, staff_id=r.staff_id, date=r.date, kind=r.kind, amount=cents_to_dollars(r.amount_cents),
                   advance_deducted=cents_to_dollars(r.advance_deducted_cents or 0), paid_out=cents_to_dollars(paid),
                   method=r.method, note=r.note)


def _own_staff(db: Session, business_id: int, staff_id: int) -> models.Staff:
    s = db.get(models.Staff, staff_id)
    if not s or s.business_id != business_id:
        raise HTTPException(status_code=404, detail="Staff member not found")
    return s


@router.get("/{business_id}/staff", response_model=list[StaffRead])
def list_staff(business_id: int, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    owner_only(db, user, business_id)
    rows = db.query(models.Staff).filter_by(business_id=business_id).order_by(models.Staff.active.desc(), models.Staff.name).all()
    return [_staff_read(db, s) for s in rows]


@router.post("/{business_id}/staff", response_model=StaffRead, status_code=201)
def add_staff(business_id: int, body: StaffIn, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    owner_only(db, user, business_id)
    s = models.Staff(business_id=business_id, name=body.name.strip(), phone=body.phone, pay_cents=dollars_to_cents(body.pay),
                     pay_period=body.pay_period, pay_day=body.pay_day, active=True)
    db.add(s)
    db.commit()
    db.refresh(s)
    return _staff_read(db, s)


@router.patch("/{business_id}/staff/{staff_id}", response_model=StaffRead)
def edit_staff(business_id: int, staff_id: int, body: StaffPatch, db: Session = Depends(get_db),
               user: models.User = Depends(current_user)):
    owner_only(db, user, business_id)
    s = _own_staff(db, business_id, staff_id)
    data = body.model_dump(exclude_unset=True)
    if "pay" in data:
        s.pay_cents = dollars_to_cents(data.pop("pay"))
    for k, v in data.items():
        setattr(s, k, v)
    db.commit()
    return _staff_read(db, s)


@router.get("/{business_id}/staff/{staff_id}/pay", response_model=list[PayRead])
def pay_history(business_id: int, staff_id: int, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    owner_only(db, user, business_id)
    _own_staff(db, business_id, staff_id)
    rows = (db.query(models.PayRecord).filter_by(staff_id=staff_id)
            .order_by(models.PayRecord.date.desc(), models.PayRecord.id.desc()).all())
    return [_pay_read(r) for r in rows]


@router.post("/{business_id}/staff/{staff_id}/pay", response_model=PayRead, status_code=201)
def pay(business_id: int, staff_id: int, body: PayIn, db: Session = Depends(get_db),
        user: models.User = Depends(current_user)):
    owner_only(db, user, business_id)
    s = _own_staff(db, business_id, staff_id)
    try:
        rec = payroll.record_pay(
            db, user, s, body.kind, dollars_to_cents(body.amount), body.date, body.method, body.statement_entry_id,
            dollars_to_cents(body.deduct_advance) if body.deduct_advance is not None else None, body.note)
    except ledger.LedgerError as e:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(e))
    return _pay_read(rec)



# ---------- daily cash-up and the cash-leak check ----------
class CashOut(BaseModel):
    amount: float = Field(..., gt=0, le=10_000_000)
    account_code: str = Field(..., pattern=r"^\d{4}$")
    note: str | None = Field(None, max_length=80)


class CashUpIn(BaseModel):
    date: date
    cash_sales: float = Field(0, ge=0, le=100_000_000)
    paid_out: list[CashOut] = Field(default_factory=list, max_length=50)
    deposited_to_bank: float = Field(0, ge=0, le=100_000_000)
    counted: float = Field(..., ge=0, le=100_000_000)
    note: str | None = Field(None, max_length=120)


@router.post("/{business_id}/cashups", status_code=201)
def save_cash_up(business_id: int, body: CashUpIn, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    """Save (or redo) one day's cash-up. Amounts in, cents out."""
    biz, is_owner = member(db, user, business_id)
    try:
        result = cash.save_cash_up(
            db, user, biz, body.date, dollars_to_cents(body.cash_sales),
            [cash.CashExpense(dollars_to_cents(e.amount), e.account_code, e.note) for e in body.paid_out],
            dollars_to_cents(body.deposited_to_bank), dollars_to_cents(body.counted), body.note)
        if not is_owner:  # the owner sees the check; staff just close the till
            return {"date": result["date"], "counted_cents": result["counted_cents"], "saved": True,
                    "math": ["Saved. The owner sees the till check."], "gap_cents": None, "level": "info"}
        return result
    except ledger.LedgerError as e:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(e))


@router.get("/{business_id}/cashups")
def cash_ups(business_id: int, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    owner_only(db, user, business_id)
    out = cash.history(db, business_id)
    out["by_person"] = cash.by_person(db, business_id, out["days"])
    return out


# ---------- debtors book: customers who buy on credit ----------
class CustomerIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    phone: str | None = Field(None, max_length=20)


class CustomerPatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=80)
    phone: str | None = Field(None, max_length=20)


class CreditSaleIn(BaseModel):
    amount: float = Field(..., gt=0, le=100_000_000)
    date: date
    note: str | None = Field(None, max_length=80)


class DebtPaymentIn(BaseModel):
    amount: float = Field(..., gt=0, le=100_000_000)
    date: date
    method: str = Field("mpesa", pattern=r"^(mpesa|cash|statement)$")
    statement_entry_id: int | None = None


def _own_customer(db: Session, business_id: int, customer_id: int) -> models.Counterparty:
    c = db.get(models.Counterparty, customer_id)
    if not c or c.business_id != business_id or c.kind != "customer":
        raise HTTPException(status_code=404, detail="Customer not found")
    return c


def _customer_row(db: Session, biz: models.Business, customer_id: int) -> dict:
    return next(r for r in debtors.book(db, biz, date.today())["customers"] if r["id"] == customer_id)


@router.get("/{business_id}/debtors")
def debtors_book(business_id: int, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    """Who owes the business, how long, and reminder drafts. Amounts in cents."""
    biz = owner_only(db, user, business_id)
    return debtors.book(db, biz, date.today())


@router.post("/{business_id}/customers", status_code=201)
def add_customer(business_id: int, body: CustomerIn, db: Session = Depends(get_db),
                 user: models.User = Depends(current_user)):
    biz = owner_only(db, user, business_id)
    name = body.name.strip()
    if body.phone and not debtors.kenyan_phone(body.phone):
        raise HTTPException(status_code=422, detail="Use a Kenyan mobile number, like 0712 345 678.")
    exists = (db.query(models.Counterparty)
              .filter(models.Counterparty.business_id == business_id, models.Counterparty.kind == "customer",
                      func.lower(models.Counterparty.name) == name.lower()).first())
    if exists:
        raise HTTPException(status_code=409, detail=f"{name} is already in your customers.")
    c = models.Counterparty(business_id=business_id, name=name, phone=body.phone, kind="customer")
    db.add(c)
    db.commit()
    return _customer_row(db, biz, c.id)


@router.patch("/{business_id}/customers/{customer_id}")
def edit_customer(business_id: int, customer_id: int, body: CustomerPatch, db: Session = Depends(get_db),
                  user: models.User = Depends(current_user)):
    biz = owner_only(db, user, business_id)
    c = _own_customer(db, business_id, customer_id)
    data = body.model_dump(exclude_unset=True)
    if data.get("phone") and not debtors.kenyan_phone(data["phone"]):
        raise HTTPException(status_code=422, detail="Use a Kenyan mobile number, like 0712 345 678.")
    if data.get("name"):
        c.name = data["name"].strip()
    if "phone" in data:
        c.phone = data["phone"] or None
    db.commit()
    return _customer_row(db, biz, c.id)


@router.post("/{business_id}/customers/{customer_id}/credit-sales", status_code=201)
def add_credit_sale(business_id: int, customer_id: int, body: CreditSaleIn, db: Session = Depends(get_db),
                    user: models.User = Depends(current_user)):
    biz = owner_only(db, user, business_id)
    c = _own_customer(db, business_id, customer_id)
    try:
        debtors.credit_sale(db, user, c, dollars_to_cents(body.amount), body.date, body.note)
    except ledger.LedgerError as e:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(e))
    return _customer_row(db, biz, c.id)


@router.post("/{business_id}/customers/{customer_id}/payments", status_code=201)
def add_debt_payment(business_id: int, customer_id: int, body: DebtPaymentIn, db: Session = Depends(get_db),
                     user: models.User = Depends(current_user)):
    biz = owner_only(db, user, business_id)
    c = _own_customer(db, business_id, customer_id)
    try:
        debtors.payment(db, user, c, dollars_to_cents(body.amount), body.date, body.method, body.statement_entry_id)
    except ledger.LedgerError as e:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(e))
    return _customer_row(db, biz, c.id)


@router.get("/{business_id}/receipts")
def unlinked_receipts(business_id: int, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    """Recent M-Pesa money-in not linked to a customer yet (to record a debt paid by M-Pesa)."""
    owner_only(db, user, business_id)
    return debtors.receipts(db, business_id)


# ---------- POS: items, sales, restocks, stock counts ----------
class PosLine(BaseModel):
    item_id: int | None = None
    name: str | None = Field(None, max_length=80)
    qty: float = Field(1, gt=0, le=1_000_000)
    price: float | None = Field(None, gt=0, le=100_000_000)  # sales: per unit; omit to use the learned price
    total: float | None = Field(None, gt=0, le=1_000_000_000)  # restocks: what the line cost


class SaleIn(BaseModel):
    date: date
    method: str = Field(..., pattern=r"^(mpesa|cash|bank|credit)$")
    customer_id: int | None = None
    lines: list[PosLine] = Field(..., min_length=1, max_length=100)
    note: str | None = Field(None, max_length=120)
    client_ref: str | None = Field(None, pattern=r"^[A-Za-z0-9-]{8,64}$")  # set by a phone that saved it offline


class RestockIn(BaseModel):
    date: date
    method: str = Field(..., pattern=r"^(mpesa|cash|bank|unpaid|statement)$")
    supplier: str | None = Field(None, max_length=80)
    statement_entry_id: int | None = None
    lines: list[PosLine] = Field(..., min_length=1, max_length=200)


class ItemIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    unit: str = Field("piece", max_length=20)
    price: float | None = Field(None, gt=0, le=100_000_000)
    pack_name: str | None = Field(None, max_length=20)
    pack_size: int | None = Field(None, gt=0, le=100_000)
    pack_price: float | None = Field(None, gt=0, le=1_000_000_000)


class ItemPatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=80)
    unit: str | None = Field(None, max_length=20)
    price: float | None = Field(None, gt=0, le=100_000_000)
    pack_name: str | None = Field(None, max_length=20)
    pack_size: int | None = Field(None, gt=0, le=100_000)
    pack_price: float | None = Field(None, gt=0, le=1_000_000_000)
    active: bool | None = None


class CountIn(BaseModel):
    qty: float = Field(..., ge=0, le=100_000_000)
    date: date


def _milli(qty: float) -> int:
    return int(round(qty * 1000))


def _pos_lines(lines: list[PosLine]) -> list[pos.LineIn]:
    return [pos.LineIn(qty_milli=_milli(ln.qty), item_id=ln.item_id, name=ln.name,
                       unit_price_cents=dollars_to_cents(ln.price) if ln.price is not None else None,
                       total_cents=dollars_to_cents(ln.total) if ln.total is not None else None) for ln in lines]


def _own_item(db: Session, business_id: int, item_id: int) -> models.Item:
    it = db.get(models.Item, item_id)
    if not it or it.business_id != business_id:
        raise HTTPException(status_code=404, detail="Item not found")
    return it


def _item_row(db: Session, business_id: int, item_id: int) -> dict:
    return next(r for r in pos.catalog(db, business_id, date.today()) if r["id"] == item_id)


@router.get("/{business_id}/items")
def items(business_id: int, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    """The catalog, most-sold first, with stock and how many days it will last. Amounts in cents."""
    member(db, user, business_id)
    return pos.catalog(db, business_id, date.today())


@router.post("/{business_id}/items", status_code=201)
def add_item(business_id: int, body: ItemIn, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    owner_only(db, user, business_id)
    name = " ".join(body.name.split())
    if db.query(models.Item).filter(models.Item.business_id == business_id,
                                    func.lower(models.Item.name) == name.lower()).first():
        raise HTTPException(status_code=409, detail=f"{name} is already in your items.")
    it = models.Item(business_id=business_id, name=name, unit=body.unit.strip() or "piece",
                     price_cents=dollars_to_cents(body.price) if body.price else None, pack_name=body.pack_name,
                     pack_size=body.pack_size, pack_price_cents=dollars_to_cents(body.pack_price) if body.pack_price else None,
                     track_stock=False, active=True)
    db.add(it)
    db.commit()
    return _item_row(db, business_id, it.id)


@router.patch("/{business_id}/items/{item_id}")
def edit_item(business_id: int, item_id: int, body: ItemPatch, db: Session = Depends(get_db),
              user: models.User = Depends(current_user)):
    owner_only(db, user, business_id)
    it = _own_item(db, business_id, item_id)
    data = body.model_dump(exclude_unset=True)
    for money in ("price", "pack_price"):
        if money in data:
            v = data.pop(money)
            setattr(it, f"{money}_cents", dollars_to_cents(v) if v else None)
    if data.get("name"):
        data["name"] = " ".join(data["name"].split())
    for k, v in data.items():
        setattr(it, k, v)
    db.commit()
    return _item_row(db, business_id, it.id)


@router.post("/{business_id}/items/{item_id}/count", status_code=201)
def count_stock(business_id: int, item_id: int, body: CountIn, db: Session = Depends(get_db),
          user: models.User = Depends(current_user)):
    """A spot count. Wexlo corrects its stock figure by the difference."""
    member(db, user, business_id)
    it = _own_item(db, business_id, item_id)
    try:
        pos.count_item(db, user, it, _milli(body.qty), body.date)
    except ledger.LedgerError as e:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(e))
    return _item_row(db, business_id, it.id)


@router.post("/{business_id}/sales", status_code=201)
def ring_up(business_id: int, body: SaleIn, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    biz, is_owner = member(db, user, business_id)
    customer = _own_customer(db, business_id, body.customer_id) if body.customer_id else None
    try:
        sale = pos.record_sale(db, user, biz, body.date, body.method, _pos_lines(body.lines), customer, body.note,
                               body.client_ref)
    except ledger.LedgerError as e:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(e))
    return {"id": sale.id, "total_cents": int(sale.total_cents),
            "day": pos.day(db, business_id, body.date, None if is_owner else user.id)}


@router.get("/{business_id}/sales")
def sales_day(business_id: int, day: date | None = None, db: Session = Depends(get_db),
              user: models.User = Depends(current_user)):
    _, is_owner = member(db, user, business_id)
    if not is_owner:
        day = date.today()  # staff see their own sales today
    return pos.day(db, business_id, day or date.today(), None if is_owner else user.id)


@router.delete("/{business_id}/sales/{sale_id}", status_code=204)
def void(business_id: int, sale_id: int, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    _, is_owner = member(db, user, business_id)
    sale = db.get(models.Sale, sale_id)
    if not sale or sale.business_id != business_id:
        raise HTTPException(status_code=404, detail="Sale not found")
    if not is_owner and (sale.created_by != user.id or sale.date != date.today()):
        raise HTTPException(status_code=403, detail="Staff can only undo their own sales from today. Ask the owner.")
    try:
        pos.void_sale(db, sale)
    except ledger.LedgerError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.post("/{business_id}/restocks", status_code=201)
def restock(business_id: int, body: RestockIn, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    """Stock bought. Learns each item's cost per unit and starts tracking its stock."""
    biz, _ = member(db, user, business_id)
    try:
        moves = pos.record_restock(db, user, biz, body.date, body.method, _pos_lines(body.lines), body.supplier,
                                   body.statement_entry_id)
    except ledger.LedgerError as e:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(e))
    ids = {m.item_id for m in moves}
    return [r for r in pos.catalog(db, business_id, date.today()) if r["id"] in ids]


# ---------- suppliers the business owes ----------
class SupplierPaymentIn(BaseModel):
    amount: float = Field(..., gt=0, le=1_000_000_000)
    date: date
    method: str = Field("mpesa", pattern=r"^(mpesa|cash|bank|statement)$")
    statement_entry_id: int | None = None


@router.get("/{business_id}/creditors")
def creditors_book(business_id: int, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    """Suppliers the business owes for stock taken on credit. Amounts in cents."""
    biz = owner_only(db, user, business_id)
    return debtors.supplier_book(db, biz, date.today())


@router.post("/{business_id}/suppliers/{supplier_id}/payments", status_code=201)
def pay_supplier(business_id: int, supplier_id: int, body: SupplierPaymentIn, db: Session = Depends(get_db),
                 user: models.User = Depends(current_user)):
    biz = owner_only(db, user, business_id)
    s = db.get(models.Counterparty, supplier_id)
    if not s or s.business_id != business_id or s.kind != "supplier":
        raise HTTPException(status_code=404, detail="Supplier not found")
    try:
        debtors.pay_supplier(db, user, s, dollars_to_cents(body.amount), body.date, body.method, body.statement_entry_id)
    except ledger.LedgerError as e:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(e))
    return debtors.supplier_book(db, biz, date.today())


@router.get("/{business_id}/payments-out")
def unlinked_payments_out(business_id: int, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    """Recent M-Pesa money-out still waiting to be sorted (to link a supplier payment or a delivery)."""
    owner_only(db, user, business_id)
    return debtors.payments_out(db, business_id)


@router.get("/{business_id}/briefing")
def daily_briefing(business_id: int, day: date | None = None, db: Session = Depends(get_db),
                   user: models.User = Depends(current_user)):
    """The evening close and the morning to-do, each with a WhatsApp-ready message."""
    biz = owner_only(db, user, business_id)
    return briefing.briefing(db, biz, day or date.today())


@router.get("/{business_id}/customers")
def customer_names(business_id: int, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    """Customer names for a credit sale (no balances: staff can use this)."""
    member(db, user, business_id)
    rows = (db.query(models.Counterparty).filter_by(business_id=business_id, kind="customer")
            .order_by(models.Counterparty.name).all())
    return [{"id": c.id, "name": c.name} for c in rows]


# ---------- staff logins (phone + PIN) ----------
class StaffLoginSetup(BaseModel):
    phone: str = Field(..., max_length=20)
    pin: str = Field(..., pattern=r"^\d{6}$")


@router.post("/{business_id}/staff/{staff_id}/login", response_model=StaffRead)
def give_login(business_id: int, staff_id: int, body: StaffLoginSetup, db: Session = Depends(get_db),
               user: models.User = Depends(current_user)):
    """Create or reset a staff member's login. They sign in with their phone number and this PIN."""
    from app.routers.auth import STAFF_DOMAIN
    from app.security import hash_password

    owner_only(db, user, business_id)
    s = _own_staff(db, business_id, staff_id)
    phone = debtors.kenyan_phone(body.phone)
    if not phone:
        raise HTTPException(status_code=422, detail="Use a Kenyan mobile number, like 0712 345 678.")
    if len(set(body.pin)) == 1 or body.pin in ("123456", "654321", "012345"):
        raise HTTPException(status_code=422, detail="Pick a PIN that's harder to guess.")
    m = db.query(models.BusinessMember).filter_by(business_id=business_id, staff_id=s.id).first()
    taken = db.query(models.User).filter_by(phone=phone).first()
    if taken and (not m or taken.id != m.user_id):
        raise HTTPException(status_code=409, detail="That phone number already has a Wexlo login.")
    if m:
        u = db.get(models.User, m.user_id)
        u.phone, u.name, u.password_hash = phone, s.name, hash_password(body.pin)
    else:
        u = models.User(email=f"{phone}{STAFF_DOMAIN}", name=s.name, phone=phone, password_hash=hash_password(body.pin),
                        currency="KES")
        db.add(u)
        db.flush()
        db.add(models.BusinessMember(business_id=business_id, user_id=u.id, role="staff", staff_id=s.id))
    s.phone = s.phone or body.phone
    db.commit()
    return _staff_read(db, s)


@router.delete("/{business_id}/staff/{staff_id}/login", response_model=StaffRead)
def remove_login(business_id: int, staff_id: int, db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    owner_only(db, user, business_id)
    s = _own_staff(db, business_id, staff_id)
    m = db.query(models.BusinessMember).filter_by(business_id=business_id, staff_id=s.id).first()
    if m:
        db.delete(m)  # the login stays but opens nothing; giving a login again re-links it
        db.commit()
    return _staff_read(db, s)
