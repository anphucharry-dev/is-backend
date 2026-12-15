"""UC05 · Place an order (ERD §8 quotes, reservations, request_key; Decisions 2026-12-15 M4)."""

from datetime import date, timedelta

import pytest
from sqlalchemy import func, select, update

from app.core import clock
from app.models import AuditLog, CartItem, DeliveryQuote, Order, ShopOrder, StockReservation
from tests.order_factories import buyer, market, on_sale, place, put_item, quote, ready_cart


@pytest.fixture
def m(client, session, fake_ocr):
    return market(client, session, fake_ocr)


def _count(session, model) -> int:
    session.expire_all()
    return session.scalar(select(func.count()).select_from(model))


def test_place_order_splits_per_shop_snapshots_and_reserves(client, session, m):
    ready_cart(client, m, q1=2, q2=1)
    r = place(client, m["hb"], m["address_id"], request_key="first-order-0001")
    assert r.status_code == 201, r.text
    order = r.json()
    assert order["payment_method"] == "COD" and order["placed_at"].endswith("+07:00")
    assert (order["ship_name"], order["ship_phone"]) == ("Nguyễn An", "0901234567")
    assert order["ship_address"] == "5 Nguyễn Huệ, Bến Nghé, TP. Hồ Chí Minh"
    assert (order["goods_total"], order["delivery_total"], order["grand_total"]) == (105000, 55000, 160000)
    shops = {s["seller_id"]: s for s in order["shop_orders"]}
    assert set(shops) == {m["s1"], m["s2"]} and all(s["status"] == "PLACED" for s in shops.values())
    s1 = shops[m["s1"]]
    assert s1["shop_order_id"] > 0 and s1["delivery_fee"] == 20000 and s1["goods_total"] == 60000
    assert [(ln["product_id"], ln["quantity"], ln["unit_price"]) for ln in s1["lines"]] == [(m["p1"], 2, 30000)]
    assert s1["lines"][0]["version_id"] and s1["status_updated_at"].endswith("+07:00")
    # reserved, cart emptied, audited
    assert client.get("/buyers/me/cart", headers=m["hb"]).json()["shops"] == []
    session.expire_all()
    assert session.scalar(select(func.sum(StockReservation.quantity)).where(StockReservation.status == "RESERVED")) == 3
    assert session.scalar(select(func.count()).select_from(AuditLog).where(
        AuditLog.entity_name == "ORDER", AuditLog.action == "PLACE")) == 1
    detail = client.get(f"/products/{m['p1']}").json()
    assert detail["available_quantity"] == 8


def test_online_order_stays_placed(client, m):
    ready_cart(client, m, q2=0)
    order = place(client, m["hb"], m["address_id"], payment_method="ONLINE").json()
    assert order["payment_method"] == "ONLINE" and order["shop_orders"][0]["status"] == "PLACED"


def test_reservation_takes_earliest_expiry_first_and_splits(client, session, m, fake_ocr):
    soon = (date.today() + timedelta(days=20)).isoformat()
    far = (date.today() + timedelta(days=300)).isoformat()
    p = on_sale(client, m["h1"], m["ref"], fake_ocr, product_name="Mì chay", batches=((far, 10), (soon, 2)))
    put_item(client, m["hb"], p, 3)
    quote(client, m["hb"], m["address_id"])
    order = place(client, m["hb"], m["address_id"]).json()
    line_id = order["shop_orders"][0]["lines"][0]["line_id"]
    rows = session.execute(select(StockReservation.quantity).where(StockReservation.line_id == line_id)
                           .order_by(StockReservation.batch_id.desc())).scalars().all()
    assert rows == [2, 1]  # 2 from the batch expiring soon (created second), 1 from the far one


# --- request_key ----------------------------------------------------------------------------------

def test_same_request_key_returns_the_same_order(client, session, m):
    ready_cart(client, m)
    first = place(client, m["hb"], m["address_id"], request_key="retry-key-0001")
    again = place(client, m["hb"], m["address_id"], request_key="retry-key-0001")
    assert first.status_code == 201 and again.status_code == 200
    assert again.json()["order_id"] == first.json()["order_id"] and _count(session, Order) == 1


def test_request_key_of_another_buyer_is_refused(client, m, fake_ocr):
    ready_cart(client, m)
    assert place(client, m["hb"], m["address_id"], request_key="shared-key-0001").status_code == 201
    other, other_address = buyer(client, email="binh@example.com")
    put_item(client, other, m["p1"], 1)
    quote(client, other, other_address)
    r = place(client, other, other_address, request_key="shared-key-0001")
    assert r.status_code == 409 and r.json()["error"]["code"] == "REQUEST_KEY_TAKEN"
    assert "order_id" not in str(r.json())


def test_second_confirm_with_another_key_finds_an_empty_cart(client, m):
    ready_cart(client, m)
    assert place(client, m["hb"], m["address_id"]).status_code == 201
    r = place(client, m["hb"], m["address_id"])
    assert r.status_code == 422 and r.json()["error"]["code"] == "CART_EMPTY"


# --- re-checks at confirmation -----------------------------------------------------------------------

def test_price_change_needs_confirmation_and_a_new_quote(client, session, m):
    ready_cart(client, m, q2=0)
    client.patch(f"/sellers/me/products/{m['p1']}", headers=m["h1"], json={"current_price": 31000})
    r = place(client, m["hb"], m["address_id"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "PRICE_CHANGED"
    assert r.json()["error"]["details"] == [{"product_id": m["p1"], "price_at_add": 30000, "current_price": 31000}]
    client.post("/buyers/me/cart/confirm-prices", headers=m["hb"])
    r = place(client, m["hb"], m["address_id"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "QUOTE_REQUIRED"  # the price is in the signature
    quote(client, m["hb"], m["address_id"])
    order = place(client, m["hb"], m["address_id"]).json()
    assert order["shop_orders"][0]["lines"][0]["unit_price"] == 31000
    assert _count(session, Order) == 1


def test_unpurchasable_line_refuses_the_whole_cart(client, session, m):
    ready_cart(client, m)
    client.patch(f"/sellers/me/products/{m['p2']}", headers=m["h2"], json={"seller_hidden": True})
    r = place(client, m["hb"], m["address_id"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "CART_HAS_UNAVAILABLE_ITEMS"
    assert r.json()["error"]["details"] == [{"product_id": m["p2"]}]
    assert _count(session, Order) == 0 and _count(session, StockReservation) == 0 and _count(session, CartItem) == 2


def test_stock_short_at_confirmation(client, session, m):
    ready_cart(client, m, q1=5, q2=0)
    batch_id = client.get(f"/sellers/me/products/{m['p1']}", headers=m["h1"]).json()["batches"][0]["batch_id"]
    client.patch(f"/sellers/me/batches/{batch_id}", headers=m["h1"], json={"quantity_on_hand": 4})
    r = place(client, m["hb"], m["address_id"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "INSUFFICIENT_STOCK"
    assert r.json()["error"]["details"] == [{"product_id": m["p1"], "requested": 5, "available": 4}]
    assert _count(session, Order) == 0


def test_missing_expired_or_stale_quote_is_refused(client, session, m):
    put_item(client, m["hb"], m["p1"], 1)
    r = place(client, m["hb"], m["address_id"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "QUOTE_REQUIRED"
    assert r.json()["error"]["details"] == [{"seller_id": m["s1"]}]
    body = quote(client, m["hb"], m["address_id"]).json()
    put_item(client, m["hb"], m["p1"], 2)  # cart changed after the quote: signature differs
    assert place(client, m["hb"], m["address_id"]).json()["error"]["code"] == "QUOTE_REQUIRED"
    body = quote(client, m["hb"], m["address_id"]).json()
    session.execute(update(DeliveryQuote).where(DeliveryQuote.quote_id == body["shops"][0]["quote_id"])
                    .values(expires_at=clock.now() - timedelta(seconds=1)))
    session.commit()
    assert place(client, m["hb"], m["address_id"]).json()["error"]["code"] == "QUOTE_REQUIRED"
    session.expire_all()
    assert session.get(DeliveryQuote, body["shops"][0]["quote_id"]).status == "EXPIRED"


def test_a_quote_used_by_a_shop_order_cannot_be_used_again(client, session, m):
    ready_cart(client, m, q2=0)
    first = place(client, m["hb"], m["address_id"]).json()
    put_item(client, m["hb"], m["p1"], 2)  # same cart again: same signature as the used quote
    r = place(client, m["hb"], m["address_id"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "QUOTE_REQUIRED"
    session.expire_all()
    assert session.scalar(select(func.count()).select_from(ShopOrder)) == len(first["shop_orders"])


def test_order_needs_own_address_and_valid_payment_method(client, m):
    ready_cart(client, m)
    _, other_address = buyer(client, email="binh@example.com")
    r = place(client, m["hb"], other_address)
    assert r.status_code == 404 and r.json()["error"]["code"] == "ADDRESS_NOT_FOUND"
    assert place(client, m["hb"], m["address_id"], payment_method="CARD").status_code == 422
    assert place(client, m["hb"], m["address_id"], request_key="short").status_code == 422


# --- reading orders ------------------------------------------------------------------------------------

def test_buyer_and_seller_see_only_their_orders(client, m):
    ready_cart(client, m)
    order = place(client, m["hb"], m["address_id"]).json()
    mine = client.get("/buyers/me/orders", headers=m["hb"]).json()
    assert [o["order_id"] for o in mine] == [order["order_id"]]
    assert client.get(f"/buyers/me/orders/{order['order_id']}", headers=m["hb"]).json() == order
    other, _ = buyer(client, email="binh@example.com")
    r = client.get(f"/buyers/me/orders/{order['order_id']}", headers=other)
    assert r.status_code == 404 and r.json()["error"]["code"] == "ORDER_NOT_FOUND"
    assert client.get("/buyers/me/orders", headers=other).json() == []
    seller_view = client.get("/sellers/me/orders", headers=m["h1"]).json()
    assert [(o["seller_id"], o["ship_address"]) for o in seller_view] == [(m["s1"], order["ship_address"])]
    assert [ln["product_id"] for ln in seller_view[0]["lines"]] == [m["p1"]]
