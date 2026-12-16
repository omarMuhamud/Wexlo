"""Sign up, sign in, sign out, and who am I."""

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app import models, settings
from app.database import get_db
from app.security import (COOKIE_NAME, TOKEN_TTL, check_not_locked, clear_failures, create_token,
                          current_user, hash_password, record_failure, verify_password)

router = APIRouter()

EMAIL = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
STAFF_DOMAIN = "@staff.wexlo.invalid"  # staff accounts have no email; this placeholder can never receive mail


class SignupIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    email: str = Field(pattern=EMAIL, max_length=254)
    password: str = Field(min_length=10, max_length=128)


class LoginIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=128)


class StaffLoginIn(BaseModel):
    phone: str = Field(max_length=20)
    pin: str = Field(pattern=r"^\d{4,8}$")


class Me(BaseModel):
    id: int
    name: str
    email: str


class Session_(BaseModel):
    user: Me
    token: str  # also set as an httpOnly cookie; returned for scripts/curl


def _start_session(response: Response, user: models.User) -> Session_:
    token = create_token(user.id)
    response.set_cookie(
        COOKIE_NAME, token, httponly=True, samesite="lax",
        secure=settings.COOKIE_SECURE,  # on in production (HTTPS only)
        max_age=int(TOKEN_TTL.total_seconds()), path="/",
    )
    return Session_(user=Me(id=user.id, name=user.name, email=user.email), token=token)


@router.post("/signup", response_model=Session_, status_code=201)
def signup(body: SignupIn, response: Response, db: Session = Depends(get_db)):
    email = body.email.lower()
    if db.query(models.User).filter(func.lower(models.User.email) == email).first():
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    user = models.User(email=email, name=body.name.strip(), password_hash=hash_password(body.password))
    db.add(user)
    db.commit()
    db.refresh(user)
    return _start_session(response, user)


@router.post("/login", response_model=Session_)
def login(body: LoginIn, response: Response, db: Session = Depends(get_db)):
    email = body.email.lower()
    check_not_locked(email)
    user = db.query(models.User).filter(func.lower(models.User.email) == email).first()
    if user and user.email.endswith(STAFF_DOMAIN):
        user = None  # staff sign in with their phone and PIN, never here
    if not user or not verify_password(body.password, user.password_hash):
        record_failure(email)
        raise HTTPException(status_code=401, detail="Email or password is incorrect")
    clear_failures(email)
    return _start_session(response, user)


@router.post("/staff-login", response_model=Session_)
def staff_login(body: StaffLoginIn, response: Response, db: Session = Depends(get_db)):
    from app.business.debtors import kenyan_phone

    phone = kenyan_phone(body.phone)
    key = f"phone:{phone or body.phone}"
    check_not_locked(key)
    user = db.query(models.User).filter_by(phone=phone).first() if phone else None
    member = db.query(models.BusinessMember).filter_by(user_id=user.id, role="staff").first() if user else None
    if not user or not member or not verify_password(body.pin, user.password_hash):
        record_failure(key)
        raise HTTPException(status_code=401, detail="Phone number or PIN is incorrect")
    clear_failures(key)
    return _start_session(response, user)


@router.post("/logout", status_code=204)
def logout(response: Response):
    response.delete_cookie(COOKIE_NAME, path="/", httponly=True, samesite="lax", secure=settings.COOKIE_SECURE)


@router.get("/me", response_model=Me)
def me(user: models.User = Depends(current_user)):
    return Me(id=user.id, name=user.name, email=user.email)
