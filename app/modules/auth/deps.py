"""Who is calling. Every request re-reads the account, so a LOCKED buyer or an inactive
staff member loses access at once, even with a token issued earlier."""

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.core.errors import Forbidden, Unauthorized
from app.core.security import AccountKind, TokenClaims, decode_access_token
from app.models import Buyer, Seller, Staff
from app.models.enums import AccountStatus

_bearer = HTTPBearer(auto_error=False)


def _claims(credentials: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> TokenClaims:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise Unauthorized("NOT_AUTHENTICATED", "Bạn cần đăng nhập.")
    return decode_access_token(credentials.credentials)


def _require_kind(claims: TokenClaims, kind: AccountKind) -> None:
    if claims.kind is not kind:
        raise Forbidden("WRONG_ACCOUNT_KIND", "Tài khoản này không dùng được chức năng này.")


def current_buyer(claims: TokenClaims = Depends(_claims), session: Session = Depends(get_session, scope="function")) -> Buyer:
    _require_kind(claims, AccountKind.BUYER)
    buyer = session.get(Buyer, claims.account_id)
    if buyer is None:
        raise Unauthorized("INVALID_TOKEN", "Phiên đăng nhập không hợp lệ hoặc đã hết hạn.")
    if buyer.account_status == AccountStatus.LOCKED:
        raise Forbidden("ACCOUNT_LOCKED", "Tài khoản đã bị khóa.")
    return buyer


def current_seller(claims: TokenClaims = Depends(_claims), session: Session = Depends(get_session, scope="function")) -> Seller:
    _require_kind(claims, AccountKind.SELLER)
    seller = session.get(Seller, claims.account_id)
    if seller is None:
        raise Unauthorized("INVALID_TOKEN", "Phiên đăng nhập không hợp lệ hoặc đã hết hạn.")
    return seller


def current_staff(claims: TokenClaims = Depends(_claims), session: Session = Depends(get_session, scope="function")) -> Staff:
    _require_kind(claims, AccountKind.STAFF)
    staff = session.get(Staff, claims.account_id)
    if staff is None:
        raise Unauthorized("INVALID_TOKEN", "Phiên đăng nhập không hợp lệ hoặc đã hết hạn.")
    if not staff.is_active:
        raise Forbidden("ACCOUNT_INACTIVE", "Tài khoản nhân viên đã ngừng hoạt động.")
    return staff


_LOADERS = {AccountKind.BUYER: current_buyer, AccountKind.SELLER: current_seller, AccountKind.STAFF: current_staff}


def account_of(*kinds: AccountKind):
    """Dependency for an endpoint several account kinds may call: returns (kind, account), with the
    same checks as current_buyer / current_seller / current_staff for that kind."""

    def dependency(claims: TokenClaims = Depends(_claims),
                   session: Session = Depends(get_session, scope="function")) -> tuple[AccountKind, Buyer | Seller | Staff]:
        if claims.kind not in kinds:
            raise Forbidden("WRONG_ACCOUNT_KIND", "Tài khoản này không dùng được chức năng này.")
        return claims.kind, _LOADERS[claims.kind](claims, session)

    return dependency


def optional_account_of(*kinds: AccountKind):
    """Like account_of, but an anonymous caller gets None instead of 401 (public resources that
    signed-in accounts may also see more of, e.g. label photos)."""

    def dependency(credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
                   session: Session = Depends(get_session, scope="function")) -> tuple[AccountKind, Buyer | Seller | Staff] | None:
        if credentials is None:
            return None
        claims = _claims(credentials)
        if claims.kind not in kinds:
            raise Forbidden("WRONG_ACCOUNT_KIND", "Tài khoản này không dùng được chức năng này.")
        return claims.kind, _LOADERS[claims.kind](claims, session)

    return dependency
