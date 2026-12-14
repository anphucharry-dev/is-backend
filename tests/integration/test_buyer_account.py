"""UC11 · Manage account and addresses."""

from sqlalchemy import select

from app.models import AuditLog
from tests.factories import PASSWORD, login, register_buyer

ADDR = {"recipient_name": "Nguyễn An", "phone": "0901234567", "street": "5 Nguyễn Huệ", "ward": "Bến Nghé", "province": "TP.HCM"}


def _buyer(client, email="an@example.com"):
    register_buyer(client, email=email)
    return login(client, "buyer", email)


def test_register_rejects_duplicate_email_case_insensitively(client):
    register_buyer(client, email="an@example.com")
    r = client.post("/buyers", json={"full_name": "B", "email": "AN@example.com", "password": PASSWORD})
    assert r.status_code == 409 and r.json()["error"]["code"] == "EMAIL_TAKEN"


def test_missing_fields_are_named(client):
    r = client.post("/buyers", json={"email": "not-an-email", "password": "123"})
    assert r.status_code == 422
    fields = {d["field"] for d in r.json()["error"]["details"]}
    assert {"full_name", "email", "password"} <= fields


def test_bad_phone_is_rejected(client):
    r = client.post("/buyers", json={"full_name": "A", "email": "a@example.com", "phone": "12ab", "password": PASSWORD})
    assert r.status_code == 422 and r.json()["error"]["details"][0]["field"] == "phone"


def test_update_profile_writes_audit(client, session):
    h = _buyer(client)
    r = client.patch("/buyers/me", headers=h, json={"full_name": "Nguyễn Văn An", "phone": "0912345678"})
    assert r.status_code == 200 and r.json()["full_name"] == "Nguyễn Văn An"
    row = session.scalars(select(AuditLog).where(AuditLog.action == "UPDATE_PROFILE")).one()
    assert row.actor_type == "BUYER" and "Nguyễn Văn An" in row.new_value


def test_change_password_needs_current_password(client):
    h = _buyer(client)
    bad = client.post("/buyers/me/password", headers=h, json={"current_password": "sai", "new_password": "Moi-12345"})
    assert bad.status_code == 403
    ok = client.post("/buyers/me/password", headers=h, json={"current_password": PASSWORD, "new_password": "Moi-12345"})
    assert ok.status_code == 204
    login(client, "buyer", "an@example.com", "Moi-12345")


def test_first_address_becomes_default_and_only_one_default(client):
    h = _buyer(client)
    a1 = client.post("/buyers/me/addresses", headers=h, json=ADDR).json()
    assert a1["is_default"] is True
    a2 = client.post("/buyers/me/addresses", headers=h, json={**ADDR, "street": "9 Pasteur", "is_default": True}).json()
    listed = client.get("/buyers/me/addresses", headers=h).json()
    defaults = [a["address_id"] for a in listed if a["is_default"]]
    assert defaults == [a2["address_id"]]


def test_update_and_delete_own_address(client):
    h = _buyer(client)
    a = client.post("/buyers/me/addresses", headers=h, json=ADDR).json()
    r = client.patch(f"/buyers/me/addresses/{a['address_id']}", headers=h, json={"ward": "Đa Kao"})
    assert r.status_code == 200 and r.json()["ward"] == "Đa Kao"
    assert client.delete(f"/buyers/me/addresses/{a['address_id']}", headers=h).status_code == 204
    assert client.get("/buyers/me/addresses", headers=h).json() == []


def test_deleting_default_address_promotes_another(client):
    h = _buyer(client)
    a1 = client.post("/buyers/me/addresses", headers=h, json=ADDR).json()
    a2 = client.post("/buyers/me/addresses", headers=h, json={**ADDR, "street": "9 Pasteur"}).json()
    client.delete(f"/buyers/me/addresses/{a1['address_id']}", headers=h)
    listed = client.get("/buyers/me/addresses", headers=h).json()
    assert [(a["address_id"], a["is_default"]) for a in listed] == [(a2["address_id"], True)]


def test_cannot_touch_another_buyers_address(client):
    h1 = _buyer(client, "an@example.com")
    h2 = _buyer(client, "binh@example.com")
    a = client.post("/buyers/me/addresses", headers=h1, json=ADDR).json()
    assert client.patch(f"/buyers/me/addresses/{a['address_id']}", headers=h2, json={"ward": "X"}).status_code == 404
    assert client.delete(f"/buyers/me/addresses/{a['address_id']}", headers=h2).status_code == 404
    assert client.get("/buyers/me/addresses", headers=h2).json() == []


def test_address_missing_fields_are_named(client):
    h = _buyer(client)
    r = client.post("/buyers/me/addresses", headers=h, json={"recipient_name": "A"})
    assert r.status_code == 422
    assert {"phone", "street", "ward", "province"} <= {d["field"] for d in r.json()["error"]["details"]}
