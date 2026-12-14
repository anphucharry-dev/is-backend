"""Login for the three account kinds, token checks, locked/inactive accounts."""

from datetime import timedelta

from sqlalchemy import update

from app.core.security import AccountKind, create_access_token
from app.models import Buyer
from tests.factories import (
    PASSWORD,
    create_staff,
    login,
    register_buyer,
    register_seller,
    seed_roles,
    seller_reference_data,
)


def test_buyer_registers_and_logs_in(client, session):
    body = register_buyer(client)
    assert body["account_status"] == "ACTIVE"
    assert "password" not in body and "password_hash" not in body
    stored = session.get(Buyer, body["buyer_id"])
    assert stored.password_hash != PASSWORD
    headers = login(client, "buyer", "an@example.com")
    assert client.get("/buyers/me", headers=headers).status_code == 200


def test_login_email_is_case_insensitive(client):
    register_buyer(client, email="An@Example.com")
    login(client, "buyer", "an@example.com")


def test_wrong_password_and_unknown_email_give_same_401(client):
    register_buyer(client)
    r1 = client.post("/auth/buyer/login", json={"email": "an@example.com", "password": "sai-mat-khau"})
    r2 = client.post("/auth/buyer/login", json={"email": "khong-co@example.com", "password": "sai-mat-khau"})
    assert r1.status_code == r2.status_code == 401
    assert r1.json()["error"]["code"] == r2.json()["error"]["code"] == "INVALID_CREDENTIALS"


def test_accounts_of_one_kind_cannot_log_in_as_another(client, session):
    register_buyer(client)
    r = client.post("/auth/seller/login", json={"email": "an@example.com", "password": PASSWORD})
    assert r.status_code == 401


def test_locked_buyer_cannot_log_in_or_use_old_token(client, session):
    body = register_buyer(client)
    headers = login(client, "buyer", "an@example.com")
    session.execute(update(Buyer).where(Buyer.buyer_id == body["buyer_id"]).values(account_status="LOCKED"))
    session.commit()
    r = client.post("/auth/buyer/login", json={"email": "an@example.com", "password": PASSWORD})
    assert r.status_code == 403 and r.json()["error"]["code"] == "ACCOUNT_LOCKED"
    assert client.get("/buyers/me", headers=headers).status_code == 403


def test_seller_can_log_in_while_pending(client, session):
    ref = seller_reference_data(session)
    assert register_seller(client, ref).status_code == 201
    headers = login(client, "seller", "shop@example.com")
    me = client.get("/sellers/me", headers=headers)
    assert me.status_code == 200 and me.json()["selling_status"] == "PENDING"


def test_inactive_staff_cannot_log_in(client, session):
    seed_roles(session)
    create_staff(session, "mod@san.vn", ["Moderator"], is_active=False)
    r = client.post("/auth/staff/login", json={"email": "mod@san.vn", "password": PASSWORD})
    assert r.status_code == 403 and r.json()["error"]["code"] == "ACCOUNT_INACTIVE"


def test_staff_me_lists_roles_and_permissions(client, session):
    seed_roles(session)
    create_staff(session, "mod@san.vn", ["Moderator", "Support"])
    me = client.get("/staff/me", headers=login(client, "staff", "mod@san.vn")).json()
    assert sorted(me["roles"]) == ["Moderator", "Support"]
    assert "SELLER_REVIEW" in me["permissions"] and "REFUND_APPROVE" in me["permissions"]


def test_missing_bad_or_expired_token_is_401(client):
    assert client.get("/buyers/me").status_code == 401
    assert client.get("/buyers/me", headers={"Authorization": "Bearer abc"}).status_code == 401
    expired = create_access_token(AccountKind.BUYER, 1, expires_in=timedelta(seconds=-1))
    assert client.get("/buyers/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401


def test_token_of_wrong_kind_is_403(client, session):
    register_buyer(client)
    buyer_headers = login(client, "buyer", "an@example.com")
    r = client.get("/sellers/me", headers=buyer_headers)
    assert r.status_code == 403 and r.json()["error"]["code"] == "WRONG_ACCOUNT_KIND"
    assert client.get("/staff/me", headers=buyer_headers).status_code == 403


def test_token_for_deleted_account_id_is_401(client):
    token = create_access_token(AccountKind.BUYER, 999)
    assert client.get("/buyers/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401
