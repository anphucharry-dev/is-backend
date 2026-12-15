"""UC12 · Cart and per-shop delivery quotes (Decisions 2026-12-15 M4: #36–#38, #40, #41, addresses)."""

from datetime import datetime, timedelta

import pytest
from sqlalchemy import func, select, update

from app.integrations import delivery
from app.models import DeliveryQuote, Product
from tests.order_factories import add_address, buyer, market, place, put_item, quote, ready_cart, set_pickup


@pytest.fixture
def m(client, session, fake_ocr):
    return market(client, session, fake_ocr)


# --- cart -----------------------------------------------------------------------------------------

def test_add_change_and_remove_items_grouped_by_shop(client, m):
    r = put_item(client, m["hb"], m["p1"], 2)
    assert r.status_code == 200
    put_item(client, m["hb"], m["p2"], 1)
    cart = put_item(client, m["hb"], m["p1"], 3).json()
    assert [s["shop_name"] for s in cart["shops"]] == ["Chay An", "Bếp Xanh"]
    line = cart["shops"][0]["lines"][0]
    assert (line["quantity"], line["price_at_add"], line["current_price"], line["price_changed"]) == (3, 30000, 30000, False)
    assert cart["shops"][0]["goods_total"] == 90000 and cart["goods_total"] == 135000
    assert client.delete(f"/buyers/me/cart/items/{m['p2']}", headers=m["hb"]).status_code == 200
    assert [s["shop_name"] for s in client.get("/buyers/me/cart", headers=m["hb"]).json()["shops"]] == ["Chay An"]
    r = client.delete(f"/buyers/me/cart/items/{m['p2']}", headers=m["hb"])
    assert r.status_code == 404 and r.json()["error"]["code"] == "CART_ITEM_NOT_FOUND"


def test_only_purchasable_products_with_enough_stock_can_be_added(client, session, m):
    r = put_item(client, m["hb"], m["p1"], 11)  # 10 in stock
    assert r.status_code == 409 and r.json()["error"]["code"] == "INSUFFICIENT_STOCK"
    session.execute(update(Product).where(Product.product_id == m["p1"]).values(staff_hidden=True))
    session.commit()
    r = put_item(client, m["hb"], m["p1"], 1)
    assert r.status_code == 409 and r.json()["error"]["code"] == "PRODUCT_NOT_PURCHASABLE"
    r = put_item(client, m["hb"], 999, 1)
    assert r.status_code == 404 and r.json()["error"]["code"] == "PRODUCT_NOT_FOUND"
    assert put_item(client, m["hb"], m["p2"], 0).status_code == 422


def test_cart_flags_price_change_and_unpurchasable_lines_then_confirm_prices(client, m):
    put_item(client, m["hb"], m["p1"], 2)
    put_item(client, m["hb"], m["p2"], 1)
    client.patch(f"/sellers/me/products/{m['p1']}", headers=m["h1"], json={"current_price": 33000})
    client.patch(f"/sellers/me/products/{m['p2']}", headers=m["h2"], json={"seller_hidden": True})
    cart = client.get("/buyers/me/cart", headers=m["hb"]).json()
    l1, l2 = cart["shops"][0]["lines"][0], cart["shops"][1]["lines"][0]
    assert (l1["price_at_add"], l1["current_price"], l1["price_changed"]) == (30000, 33000, True)
    assert l2["purchasable"] is False and l1["purchasable"] is True
    cart = client.post("/buyers/me/cart/confirm-prices", headers=m["hb"]).json()
    assert cart["shops"][0]["lines"][0]["price_at_add"] == 33000 and not cart["shops"][0]["lines"][0]["price_changed"]


def test_cart_flags_a_short_line(client, session, m):
    put_item(client, m["hb"], m["p1"], 5)
    batch_id = client.get(f"/sellers/me/products/{m['p1']}", headers=m["h1"]).json()["batches"][0]["batch_id"]
    assert client.patch(f"/sellers/me/batches/{batch_id}", headers=m["h1"], json={"quantity_on_hand": 3}).status_code == 200
    line = client.get("/buyers/me/cart", headers=m["hb"]).json()["shops"][0]["lines"][0]
    assert line["short"] is True and line["available_quantity"] == 3


def test_each_buyer_sees_only_their_cart(client, m):
    put_item(client, m["hb"], m["p1"], 2)
    other, _ = buyer(client, email="binh@example.com")
    assert client.get("/buyers/me/cart", headers=other).json()["shops"] == []
    r = client.delete(f"/buyers/me/cart/items/{m['p1']}", headers=other)
    assert r.status_code == 404


# --- quotes ---------------------------------------------------------------------------------------

def test_quote_per_shop_same_and_inter_province_fees(client, session, m):
    body = ready_cart(client, m)
    fees = {s["shop_name"]: s["fee"] for s in body["shops"]}
    assert fees == {"Chay An": 20000, "Bếp Xanh": 35000}  # HCM buyer: HCM shop vs Hà Nội shop
    assert body["goods_total"] == 105000 and body["delivery_total"] == 55000 and body["grand_total"] == 160000
    s = body["shops"][0]
    assert s["status"] == "QUOTED" and s["expires_at"].endswith("+07:00")
    expires = datetime.fromisoformat(s["expires_at"]).replace(tzinfo=None)
    q = session.get(DeliveryQuote, s["quote_id"])
    assert expires - q.requested_at == timedelta(minutes=30)
    assert q.request_ref and q.partner_ref and len(q.cart_signature) == 64


def test_province_names_are_normalised_and_unreadable_pickup_is_inter_province(client, session, m):
    hanoi = add_address(client, m["hb"], "Thành phố Hà Nội")
    put_item(client, m["hb"], m["p2"], 1)
    assert quote(client, m["hb"], hanoi).json()["shops"][0]["fee"] == 20000
    set_pickup(session, m["s2"], "Kho số 3")  # no comma: the province cannot be read
    assert quote(client, m["hb"], hanoi).json()["shops"][0]["fee"] == 35000


def test_thu_duc_pickup_written_tp_hcm_is_the_same_province_as_a_ho_chi_minh_buyer(client, session, m):
    """Demo seller Vườn Chay An Lạc writes its pickup as '..., TP. Thủ Đức, TP.HCM'; the buyer's province is 'TP. Hồ Chí Minh'."""
    put_item(client, m["hb"], m["p1"], 1)
    hcm = add_address(client, m["hb"], "TP. Hồ Chí Minh")
    for pickup in ("12 Đường số 5, P. Linh Tây, TP. Thủ Đức, TP.HCM", "45 Nguyễn Văn Linh, Q.7, TP.HCM", "8 Hẻm 120, Q.3, TPHCM", "1 Lê Lợi, HCM"):
        set_pickup(session, m["s1"], pickup)
        assert quote(client, m["hb"], hcm).json()["shops"][0]["fee"] == 20000, pickup


def test_quote_needs_a_cart_and_own_address(client, m):
    r = quote(client, m["hb"], m["address_id"])
    assert r.status_code == 422 and r.json()["error"]["code"] == "CART_EMPTY"
    other, other_address = buyer(client, email="binh@example.com")
    put_item(client, m["hb"], m["p1"], 1)
    r = quote(client, m["hb"], other_address)
    assert r.status_code == 404 and r.json()["error"]["code"] == "ADDRESS_NOT_FOUND"


@pytest.mark.parametrize("answer", ["AWAITING", "FAILED"])
def test_shop_without_a_fee_yet_is_shown_and_the_cart_is_not_ready(client, m, answer):
    class Partner:
        def quote(self, request):
            return delivery.QuoteAnswer(status=answer, fee=None, partner_ref=None)

    delivery.set_partner(Partner())
    try:
        put_item(client, m["hb"], m["p1"], 1)
        body = quote(client, m["hb"], m["address_id"]).json()
    finally:
        delivery.set_partner(None)
    assert body["shops"][0]["status"] == answer and body["shops"][0]["fee"] is None
    assert body["ready"] is False and body["delivery_total"] is None and body["grand_total"] is None


# --- addresses and quotes ---------------------------------------------------------------------------

def test_deleting_an_address_removes_its_unused_quotes(client, session, m):
    other = add_address(client, m["hb"], "Hà Nội")
    put_item(client, m["hb"], m["p1"], 1)
    quote(client, m["hb"], other)
    assert client.delete(f"/buyers/me/addresses/{other}", headers=m["hb"]).status_code == 204
    assert session.scalar(select(func.count()).select_from(DeliveryQuote).where(DeliveryQuote.address_id == other)) == 0


def test_address_used_by_a_shop_order_cannot_be_deleted(client, m):
    ready_cart(client, m)
    assert place(client, m["hb"], m["address_id"]).status_code == 201
    r = client.delete(f"/buyers/me/addresses/{m['address_id']}", headers=m["hb"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "ADDRESS_IN_USE"
