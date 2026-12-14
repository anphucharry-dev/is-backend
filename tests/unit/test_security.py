from datetime import timedelta

import pytest

from app.core.errors import Unauthorized
from app.core.security import (
    AccountKind,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def test_password_is_hashed_not_stored_plain():
    h = hash_password("Matkhau-123")
    assert h != "Matkhau-123"
    assert h.startswith("$2")
    assert verify_password("Matkhau-123", h)
    assert not verify_password("matkhau-123", h)


def test_verify_password_tolerates_garbage_hash():
    assert verify_password("x", "not-a-hash") is False


def test_token_round_trip_keeps_kind_and_id():
    token = create_access_token(AccountKind.SELLER, 42)
    claims = decode_access_token(token)
    assert claims.kind is AccountKind.SELLER
    assert claims.account_id == 42


def test_expired_token_is_rejected():
    token = create_access_token(AccountKind.BUYER, 1, expires_in=timedelta(seconds=-5))
    with pytest.raises(Unauthorized):
        decode_access_token(token)


def test_tampered_token_is_rejected():
    token = create_access_token(AccountKind.BUYER, 1)
    with pytest.raises(Unauthorized):
        decode_access_token(token[:-2] + ("aa" if token[-2:] != "aa" else "bb"))
