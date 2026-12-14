from fastapi import APIRouter, Depends
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.core.errors import VALIDATION, Forbidden, Unauthorized, error_responses
from app.core.security import (
    AccountKind,
    burn_password_check,
    create_access_token,
    verify_password,
)
from app.models import Buyer, Seller, Staff
from app.models.enums import AccountStatus

router = APIRouter(prefix="/auth", tags=["auth"])

_TABLES = {
    AccountKind.BUYER: (Buyer, Buyer.buyer_id),
    AccountKind.SELLER: (Seller, Seller.seller_id),
    AccountKind.STAFF: (Staff, Staff.staff_id),
}


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=72)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    kind: AccountKind


def _login(session: Session, kind: AccountKind, body: LoginIn) -> TokenOut:
    model, pk = _TABLES[kind]
    account = session.scalars(select(model).where(func.lower(model.email) == body.email.lower())).first()
    if account is None:
        burn_password_check(body.password)
        raise Unauthorized("INVALID_CREDENTIALS", "Email hoặc mật khẩu không đúng.")
    if not verify_password(body.password, account.password_hash):
        raise Unauthorized("INVALID_CREDENTIALS", "Email hoặc mật khẩu không đúng.")
    if kind is AccountKind.BUYER and account.account_status == AccountStatus.LOCKED:
        raise Forbidden("ACCOUNT_LOCKED", "Tài khoản đã bị khóa.")
    if kind is AccountKind.STAFF and not account.is_active:
        raise Forbidden("ACCOUNT_INACTIVE", "Tài khoản nhân viên đã ngừng hoạt động.")
    account_id = getattr(account, pk.key)
    return TokenOut(access_token=create_access_token(kind, account_id), kind=kind)


@router.post("/buyer/login", response_model=TokenOut,
             responses=error_responses("INVALID_CREDENTIALS", "ACCOUNT_LOCKED", VALIDATION))
def buyer_login(body: LoginIn, session: Session = Depends(get_session, scope="function")):
    return _login(session, AccountKind.BUYER, body)


@router.post("/seller/login", response_model=TokenOut, responses=error_responses("INVALID_CREDENTIALS", VALIDATION))
def seller_login(body: LoginIn, session: Session = Depends(get_session, scope="function")):
    return _login(session, AccountKind.SELLER, body)


@router.post("/staff/login", response_model=TokenOut,
             responses=error_responses("INVALID_CREDENTIALS", "ACCOUNT_INACTIVE", VALIDATION))
def staff_login(body: LoginIn, session: Session = Depends(get_session, scope="function")):
    return _login(session, AccountKind.STAFF, body)
