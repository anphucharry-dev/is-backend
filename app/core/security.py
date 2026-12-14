"""Password hashing (NFR-005: never plain text) and access tokens for the three account kinds."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum

import bcrypt
import jwt

from app.core.config import get_settings
from app.core.errors import Unauthorized


class AccountKind(str, Enum):
    BUYER = "BUYER"
    SELLER = "SELLER"
    STAFF = "STAFF"


def hash_password(plain: str) -> str:
    # bcrypt only reads the first 72 bytes; passwords are limited to 72 bytes in the schemas.
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("ascii"))
    except ValueError:
        return False


# A fixed hash so a login for an unknown email costs the same time as a wrong password.
_DUMMY_HASH = bcrypt.hashpw(b"timing-equaliser", bcrypt.gensalt()).decode("ascii")


def burn_password_check(plain: str) -> None:
    verify_password(plain, _DUMMY_HASH)


@dataclass(frozen=True)
class TokenClaims:
    kind: AccountKind
    account_id: int


def create_access_token(kind: AccountKind, account_id: int, expires_in: timedelta | None = None) -> str:
    settings = get_settings()
    issued = datetime.now(timezone.utc)
    exp = issued + (expires_in if expires_in is not None else timedelta(minutes=settings.jwt_expire_minutes))
    payload = {"sub": str(account_id), "kind": kind.value, "iat": issued, "exp": exp}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> TokenClaims:
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm], options={"require": ["exp", "sub"]})
        return TokenClaims(kind=AccountKind(payload["kind"]), account_id=int(payload["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise Unauthorized("INVALID_TOKEN", "Phiên đăng nhập không hợp lệ hoặc đã hết hạn.") from exc
