"""Builders for M4 tests: a buyer with an address, products on sale from one or two shops, a cart
and its quotes."""

import itertools
from datetime import date, timedelta

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models import Seller
from tests.factories import login, register_buyer
from tests.product_factories import active_seller, add_label_photos, create_product, decide, product_reference

FAR = (date.today() + timedelta(days=200)).isoformat()
_keys = itertools.count(1)


def buyer(client, email: str = "an@example.com", province: str = "TP. Hồ Chí Minh") -> tuple[dict[str, str], int]:
    register_buyer(client, email=email)
    h = login(client, "buyer", email)
    r = client.post("/buyers/me/addresses", headers=h, json={
        "recipient_name": "Nguyễn An", "phone": "0901234567", "street": "5 Nguyễn Huệ", "ward": "Bến Nghé",
        "province": province, "is_default": True})
    assert r.status_code == 201, r.text
    return h, r.json()["address_id"]


def add_address(client, h, province: str) -> int:
    r = client.post("/buyers/me/addresses", headers=h, json={
        "recipient_name": "Nguyễn An", "phone": "0901234567", "street": "1 Trần Phú", "ward": "Phường 1", "province": province})
    assert r.status_code == 201, r.text
    return r.json()["address_id"]


def set_pickup(session: Session, seller_id: int, pickup_address: str) -> None:
    session.execute(update(Seller).where(Seller.seller_id == seller_id).values(pickup_address=pickup_address))
    session.commit()


def on_sale(client, h, ref, ocr, price: int = 30000, batches=((FAR, 10),), **content) -> int:
    """A product approved and stocked; returns product_id."""
    product = create_product(client, h, ref, price=price, **content)
    product_id, version_id = product["product_id"], product["latest_version"]["version_id"]
    add_label_photos(client, h, version_id, ocr)
    assert client.post(f"/sellers/me/versions/{version_id}/submit", headers=h).status_code == 200
    assert decide(client, version_id, "APPROVE").status_code == 200
    for expiry, qty in batches:
        r = client.post(f"/sellers/me/products/{product_id}/batches", headers=h,
                        json={"batch_code": f"L{next(_keys)}", "expiry_date": expiry, "quantity_on_hand": qty})
        assert r.status_code == 201, r.text
    return product_id


def market(client, session, ocr) -> dict:
    """Two ACTIVE shops with one product each, and a buyer with an address in TP. Hồ Chí Minh."""
    ref = product_reference(session)
    s1, h1 = active_seller(client, session, ref)
    s2, h2 = active_seller(client, session, ref, email="shop2@example.com", shop_name="Bếp Xanh", tax_code="0312345679")
    set_pickup(session, s1, "12 Lê Lợi, Bến Nghé, Thành phố Hồ Chí Minh")
    set_pickup(session, s2, "3 Trần Hưng Đạo, Hoàn Kiếm, Hà Nội")
    p1 = on_sale(client, h1, ref, ocr, price=30000, product_name="Nước tương")
    p2 = on_sale(client, h2, ref, ocr, price=45000, product_name="Tương ớt")
    hb, address_id = buyer(client)
    return {"ref": ref, "s1": s1, "h1": h1, "s2": s2, "h2": h2, "p1": p1, "p2": p2, "hb": hb, "address_id": address_id}


def put_item(client, h, product_id: int, quantity: int):
    return client.put(f"/buyers/me/cart/items/{product_id}", headers=h, json={"quantity": quantity})


def quote(client, h, address_id: int):
    return client.post("/buyers/me/quotes", headers=h, json={"address_id": address_id})


def place(client, h, address_id: int, payment_method: str = "COD", request_key: str | None = None):
    return client.post("/buyers/me/orders", headers=h, json={
        "address_id": address_id, "payment_method": payment_method, "request_key": request_key or f"key-{next(_keys):06d}"})


def ready_cart(client, m: dict, q1: int = 2, q2: int = 1) -> dict:
    assert put_item(client, m["hb"], m["p1"], q1).status_code == 200
    if q2:
        assert put_item(client, m["hb"], m["p2"], q2).status_code == 200
    r = quote(client, m["hb"], m["address_id"])
    assert r.status_code == 200 and r.json()["ready"], r.text
    return r.json()
