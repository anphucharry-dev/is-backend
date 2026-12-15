"""ERD §8 "Purchasable product" through rules.is_purchasable (Decisions 2026-12-15), reused by M3 and M5."""

from datetime import date, timedelta

import pytest
from sqlalchemy import update

from app.core import clock
from app.models import Batch, Product, Seller, SellerScope, StockReservation
from app.modules.products import rules
from tests.product_factories import active_seller, decide, product_reference, submitted_version


@pytest.fixture
def ref(session):
    return product_reference(session)


@pytest.fixture
def on_sale(client, session, ref, fake_ocr):
    """An ACTIVE seller's product with version 1 APPROVED and one sellable batch."""
    seller_id, h = active_seller(client, session, ref)
    product_id, v1 = submitted_version(client, h, ref, fake_ocr)
    assert decide(client, v1, "APPROVE").status_code == 200
    r = client.post(f"/sellers/me/products/{product_id}/batches", headers=h,
                    json={"batch_code": "L1", "expiry_date": (date.today() + timedelta(days=90)).isoformat(), "quantity_on_hand": 10})
    assert r.status_code == 201
    return {"seller_id": seller_id, "headers": h, "product_id": product_id, "v1": v1, "batch_id": r.json()["batch_id"]}


def _blocks(session, product_id):
    session.expire_all()
    return rules.purchase_blocks(session, session.get(Product, product_id), clock.today())


def _purchasable(session, product_id):
    session.expire_all()
    return rules.is_purchasable(session, session.get(Product, product_id), clock.today())


def test_approved_product_with_a_sellable_batch_is_purchasable(client, session, on_sale):
    assert _purchasable(session, on_sale["product_id"])
    body = client.get(f"/sellers/me/products/{on_sale['product_id']}", headers=on_sale["headers"]).json()
    assert body["is_purchasable"] is True and body["purchase_blocks"] == [] and body["available_quantity"] == 10
    assert body["approved_version_no"] == 1


def test_submitting_version_2_takes_the_product_off_sale_until_it_is_approved(client, session, on_sale):
    """FR-016: version 1 is still APPROVED, but the latest submitted version decides."""
    h, product_id = on_sale["headers"], on_sale["product_id"]
    v2 = client.post(f"/sellers/me/products/{product_id}/versions", headers=h).json()["version_id"]
    assert _purchasable(session, product_id)  # a DRAFT is not submitted: still on sale
    client.patch(f"/sellers/me/versions/{v2}", headers=h, json={"ingredients_text": "Nước, đậu nành, muối, đường, ớt"})
    assert client.post(f"/sellers/me/versions/{v2}/submit", headers=h).status_code == 200
    assert _blocks(session, product_id) == ["LATEST_VERSION_NOT_APPROVED"]
    assert client.get(f"/sellers/me/products/{product_id}", headers=h).json()["approved_version_no"] == 1
    assert decide(client, v2, "APPROVE").status_code == 200
    assert _purchasable(session, product_id)


def test_version_2_rejected_keeps_the_product_off_sale(client, session, on_sale):
    h, product_id = on_sale["headers"], on_sale["product_id"]
    v2 = client.post(f"/sellers/me/products/{product_id}/versions", headers=h).json()["version_id"]
    client.post(f"/sellers/me/versions/{v2}/submit", headers=h)
    decide(client, v2, "REJECT")
    assert _blocks(session, product_id) == ["LATEST_VERSION_NOT_APPROVED"]


def test_seller_not_active_or_scope_lost(client, session, on_sale, ref):
    session.execute(update(Seller).values(selling_status="TEMP_SUSPENDED"))
    session.commit()
    assert _blocks(session, on_sale["product_id"]) == ["SELLER_NOT_ACTIVE"]
    session.execute(update(Seller).values(selling_status="ACTIVE"))
    session.execute(update(SellerScope).where(SellerScope.category_id == ref["cat_sauce"]).values(scope_status="REFUSED"))
    session.commit()
    assert _blocks(session, on_sale["product_id"]) == ["CATEGORY_NOT_GRANTED"]


def test_hidden_by_seller_or_staff(client, session, on_sale):
    session.execute(update(Product).values(seller_hidden=True, staff_hidden=True))
    session.commit()
    assert _blocks(session, on_sale["product_id"]) == ["SELLER_HIDDEN", "STAFF_HIDDEN"]


@pytest.mark.parametrize("change", [
    {"is_locked": True},
    {"expiry_date": date.today() - timedelta(days=1)},
    {"quantity_on_hand": 0},
])
def test_no_sellable_batch(client, session, on_sale, change):
    session.execute(update(Batch).values(**change))
    session.commit()
    assert _blocks(session, on_sale["product_id"]) == ["NO_SELLABLE_BATCH"]


def test_batch_expiring_today_still_sells(client, session, on_sale):
    session.execute(update(Batch).values(expiry_date=date.today()))
    session.commit()
    assert _purchasable(session, on_sale["product_id"])


def test_reserved_quantity_is_not_available(client, session, on_sale):
    from sqlalchemy import text
    session.execute(text("SET FOREIGN_KEY_CHECKS = 0"))  # ORDER_LINE arrives in M4
    session.add(StockReservation(line_id=1, batch_id=on_sale["batch_id"], quantity=10, status="RESERVED", reserved_at=clock.now()))
    session.commit()
    session.execute(text("SET FOREIGN_KEY_CHECKS = 1"))
    assert _blocks(session, on_sale["product_id"]) == ["NO_SELLABLE_BATCH"]
    session.execute(update(StockReservation).values(status="RELEASED"))
    session.commit()
    assert _purchasable(session, on_sale["product_id"])


def test_never_approved_product_is_not_purchasable(client, session, ref, fake_ocr):
    _, h = active_seller(client, session, ref)
    product_id, _ = submitted_version(client, h, ref, fake_ocr)
    client.post(f"/sellers/me/products/{product_id}/batches", headers=h,
                json={"batch_code": "L1", "expiry_date": "2099-01-01", "quantity_on_hand": 5})
    assert _blocks(session, product_id) == ["LATEST_VERSION_NOT_APPROVED"]
