"""UC04 · Update price and batch (Decisions 2026-12-15, #23–#25)."""

from datetime import date, timedelta

import pytest
from sqlalchemy import select, text

from app.core import clock
from app.models import AuditLog, StockReservation
from tests.product_factories import active_seller, create_product, product_reference

FUTURE = (date.today() + timedelta(days=120)).isoformat()


@pytest.fixture
def ref(session):
    return product_reference(session)


@pytest.fixture
def product(client, session, ref):
    seller_id, h = active_seller(client, session, ref)
    return seller_id, h, create_product(client, h, ref)["product_id"]


def _batch(client, h, product_id, code="AL01-2611", expiry=FUTURE, qty=300):
    return client.post(f"/sellers/me/products/{product_id}/batches", headers=h,
                       json={"batch_code": code, "expiry_date": expiry, "quantity_on_hand": qty})


def test_batch_can_be_added_before_approval_and_is_audited(client, session, product):
    seller_id, h, product_id = product
    r = _batch(client, h, product_id)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body == {**body, "batch_code": "AL01-2611", "expiry_date": FUTURE, "quantity_on_hand": 300, "reserved_quantity": 0,
                    "available_quantity": 300, "is_locked": False, "is_expired": False, "is_sellable": True}
    log = session.scalars(select(AuditLog).where(AuditLog.entity_name == "BATCH")).one()
    assert log.action == "CREATE" and log.seller_id == seller_id
    detail = client.get(f"/sellers/me/products/{product_id}", headers=h).json()
    assert [b["batch_code"] for b in detail["batches"]] == ["AL01-2611"] and detail["available_quantity"] == 300


def test_expired_batch_can_be_created_but_never_sells_p40(client, product):
    _, h, product_id = product
    body = _batch(client, h, product_id, code="CB40-2509", expiry=(date.today() - timedelta(days=20)).isoformat(), qty=60).json()
    assert body["is_expired"] is True and body["is_sellable"] is False
    assert client.get(f"/sellers/me/products/{product_id}", headers=h).json()["available_quantity"] == 0


def test_batch_code_is_unique_per_product(client, session, ref, product):
    _, h, product_id = product
    _batch(client, h, product_id)
    r = _batch(client, h, product_id)
    assert r.status_code == 409 and r.json()["error"]["code"] == "BATCH_CODE_TAKEN"
    other = create_product(client, h, ref, product_name="Tương ớt")["product_id"]
    assert _batch(client, h, other).status_code == 201  # same code on another product is fine


@pytest.mark.parametrize("body", [
    {"batch_code": "X", "expiry_date": FUTURE, "quantity_on_hand": -1},
    {"batch_code": "", "expiry_date": FUTURE, "quantity_on_hand": 1},
    {"batch_code": "X", "expiry_date": "31/12/2027", "quantity_on_hand": 1},
    {"batch_code": "X", "expiry_date": FUTURE},
])
def test_invalid_batch_input_names_the_fields(client, product, body):
    _, h, product_id = product
    r = client.post(f"/sellers/me/products/{product_id}/batches", headers=h, json=body)
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR" and r.json()["error"]["details"]


def test_update_quantity_and_expiry_but_not_code_or_lock(client, session, product):
    _, h, product_id = product
    batch_id = _batch(client, h, product_id).json()["batch_id"]
    r = client.patch(f"/sellers/me/batches/{batch_id}", headers=h, json={"quantity_on_hand": 250, "expiry_date": "2027-06-30"})
    assert r.status_code == 200 and r.json()["quantity_on_hand"] == 250 and r.json()["expiry_date"] == "2027-06-30"
    log = session.scalars(select(AuditLog).where(AuditLog.entity_name == "BATCH", AuditLog.action == "UPDATE")).one()
    assert '"quantity_on_hand": 300' in log.old_value and '"quantity_on_hand": 250' in log.new_value
    for forbidden in ({"batch_code": "NEW"}, {"is_locked": True}):
        r = client.patch(f"/sellers/me/batches/{batch_id}", headers=h, json=forbidden)
        assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"


def test_quantity_cannot_drop_below_reserved(client, session, product):
    _, h, product_id = product
    batch_id = _batch(client, h, product_id, qty=10).json()["batch_id"]
    session.execute(text("SET FOREIGN_KEY_CHECKS = 0"))  # ORDER_LINE arrives in M4
    session.add(StockReservation(line_id=7, batch_id=batch_id, quantity=4, status="RESERVED", reserved_at=clock.now()))
    session.commit()
    session.execute(text("SET FOREIGN_KEY_CHECKS = 1"))
    r = client.patch(f"/sellers/me/batches/{batch_id}", headers=h, json={"quantity_on_hand": 3})
    assert r.status_code == 409 and r.json()["error"]["code"] == "QUANTITY_BELOW_RESERVED"
    assert r.json()["error"]["details"] == {"reserved_quantity": 4}
    r = client.patch(f"/sellers/me/batches/{batch_id}", headers=h, json={"quantity_on_hand": 4})
    assert r.status_code == 200 and r.json()["available_quantity"] == 0 and r.json()["is_sellable"] is False


def test_other_sellers_batches_look_missing(client, session, ref, product):
    _, h, product_id = product
    batch_id = _batch(client, h, product_id).json()["batch_id"]
    _, other = active_seller(client, session, ref, email="other@example.com", shop_name="Shop Khác", tax_code="0399999999")
    r = client.patch(f"/sellers/me/batches/{batch_id}", headers=other, json={"quantity_on_hand": 1})
    assert r.status_code == 404 and r.json()["error"]["code"] == "BATCH_NOT_FOUND"
    r = _batch(client, other, product_id, code="Z")
    assert r.status_code == 404 and r.json()["error"]["code"] == "PRODUCT_NOT_FOUND"
