"""Per-shop fulfillment (migration 002): each shop order is DELIVERY or PICKUP on its own. orders.fulfillment_type is a
derived summary (DELIVERY / PICKUP / MIXED) written once, with the shop orders, in place_order."""

import re
from pathlib import Path

from sqlalchemy import func, select, text

from app import jobs
from app.core.db import get_engine
from app.dbtools import split_sql
from app.models import Order, Refund, ShopOrder
from app.modules.refunds import service as refunds
from tests.fulfilment_factories import accept, waybill
from tests.order_factories import market, put_item

ROOT = Path(__file__).resolve().parents[2]


def _cart(client, session, ocr) -> dict:
    m = market(client, session, ocr)
    assert put_item(client, m["hb"], m["p1"], 2).status_code == 200
    assert put_item(client, m["hb"], m["p2"], 1).status_code == 200
    return m


def _quote(client, m, shops=None, default=None):
    body = {"address_id": m["address_id"]}
    if default:
        body["fulfillment_type"] = default
    if shops is not None:
        body["shops"] = {str(k): v for k, v in shops.items()}
    return client.post("/buyers/me/quotes", headers=m["hb"], json=body)


def _order(client, m, shops=None, method="COD", key="mixed-0001", default=None):
    body = {"address_id": m["address_id"], "payment_method": method, "request_key": key}
    if default:
        body["fulfillment_type"] = default
    if shops is not None:
        body["shops"] = {str(k): v for k, v in shops.items()}
    return client.post("/buyers/me/orders", headers=m["hb"], json=body)


def _mixed(client, session, ocr, method="COD") -> dict:
    """Shop 1 delivers, shop 2 is collected at the shop."""
    m = _cart(client, session, ocr)
    shops = {m["s1"]: "DELIVERY", m["s2"]: "PICKUP"}
    q = _quote(client, m, shops)
    assert q.status_code == 200 and q.json()["ready"], q.text
    r = _order(client, m, shops, method)
    assert r.status_code == 201, r.text
    order = r.json()
    by_seller = {s["seller_id"]: s for s in order["shop_orders"]}
    return {**m, "quote": q.json(), "order": order, "so1": by_seller[m["s1"]]["shop_order_id"],
            "so2": by_seller[m["s2"]]["shop_order_id"]}


def _detail(client, p) -> dict:
    return client.get(f"/buyers/me/orders/{p['order']['order_id']}", headers=p["hb"]).json()


def _so(session, shop_order_id) -> ShopOrder:
    session.expire_all()
    return session.get(ShopOrder, shop_order_id)


def _summary(kinds: set[str]) -> str:
    return kinds.pop() if len(kinds) == 1 else "MIXED"


def _assert_summaries(session):
    """orders.fulfillment_type always equals the summary of its shop orders (controlled redundancy)."""
    session.expire_all()
    orders = session.scalars(select(Order)).all()
    assert orders
    for o in orders:
        kinds = set(session.scalars(select(ShopOrder.fulfillment_type).where(ShopOrder.order_id == o.order_id)))
        assert o.fulfillment_type == _summary(kinds), o.order_id


# --- quotes -----------------------------------------------------------------------------------------------

def test_mixed_quote_gives_each_shop_its_own_kind_fee_and_pickup_address(client, session, fake_ocr):
    m = _cart(client, session, fake_ocr)
    body = _quote(client, m, {m["s2"]: "PICKUP"}).json()  # shop 1 left out: the default, DELIVERY
    shops = {s["seller_id"]: s for s in body["shops"]}
    assert body["fulfillment_type"] == "MIXED" and body["ready"]
    assert shops[m["s1"]]["fulfillment_type"] == "DELIVERY" and shops[m["s1"]]["fee"] > 0
    assert shops[m["s1"]]["pickup_address"] is None
    assert shops[m["s2"]]["fulfillment_type"] == "PICKUP" and shops[m["s2"]]["fee"] == 0
    assert shops[m["s2"]]["pickup_address"] == "3 Trần Hưng Đạo, Hoàn Kiếm, Hà Nội"
    assert body["delivery_total"] == shops[m["s1"]]["fee"]
    assert body["grand_total"] == body["goods_total"] + shops[m["s1"]]["fee"]


def test_old_quote_payload_applies_one_kind_to_every_shop(client, session, fake_ocr):
    m = _cart(client, session, fake_ocr)
    body = _quote(client, m, default="PICKUP").json()
    assert body["fulfillment_type"] == "PICKUP" and {s["fulfillment_type"] for s in body["shops"]} == {"PICKUP"}
    assert body["delivery_total"] == 0


def test_a_shop_not_in_the_cart_is_refused(client, session, fake_ocr):
    m = market(client, session, fake_ocr)
    put_item(client, m["hb"], m["p1"], 1)  # only shop 1 in the cart
    r = _quote(client, m, {m["s2"]: "PICKUP"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "SHOP_NOT_IN_CART"
    assert r.json()["error"]["details"] == [{"seller_id": m["s2"]}]
    assert _quote(client, m, {m["s1"]: "PICKUP"}).status_code == 200
    r = _order(client, m, {m["s1"]: "PICKUP", m["s2"]: "PICKUP"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "SHOP_NOT_IN_CART"


# --- placing the order --------------------------------------------------------------------------------------

def test_mixed_cod_order_stores_the_choice_per_shop(client, session, fake_ocr):
    p = _mixed(client, session, fake_ocr)
    o = p["order"]
    fees = {s["seller_id"]: s["fee"] for s in p["quote"]["shops"]}
    assert o["fulfillment_type"] == "MIXED"
    assert o["delivery_total"] == fees[p["s1"]] and o["grand_total"] == p["quote"]["grand_total"]
    shops = {s["seller_id"]: s for s in _detail(client, p)["shop_orders"]}
    one, two = shops[p["s1"]], shops[p["s2"]]
    assert (one["fulfillment_type"], one["delivery_fee"], one["pickup_address"], one["pickup_code"]) == ("DELIVERY", fees[p["s1"]], None, None)
    assert (two["fulfillment_type"], two["delivery_fee"]) == ("PICKUP", 0)
    assert two["pickup_address"] and two["pickup_code"].startswith("PICKUP-")
    assert _so(session, p["so1"]).fulfillment_type == "DELIVERY" and _so(session, p["so2"]).fulfillment_type == "PICKUP"
    seller_rows = {r["shop_order_id"]: r for h in (p["h1"], p["h2"]) for r in client.get("/sellers/me/orders", headers=h).json()}
    assert seller_rows[p["so1"]]["fulfillment_type"] == "DELIVERY" and seller_rows[p["so2"]]["fulfillment_type"] == "PICKUP"
    _assert_summaries(session)


def test_a_delivery_choice_never_uses_a_free_pickup_quote(client, session, fake_ocr):
    """The teammate's earlier bug: the page showed 0đ (pickup) while the order was a delivery."""
    m = _cart(client, session, fake_ocr)
    _quote(client, m, {m["s1"]: "DELIVERY", m["s2"]: "PICKUP"})
    r = _order(client, m, {m["s1"]: "DELIVERY", m["s2"]: "DELIVERY"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "QUOTE_REQUIRED"
    assert r.json()["error"]["details"] == [{"seller_id": m["s2"]}]


def test_switching_a_tab_needs_the_new_quote_even_if_an_older_one_matches(client, session, fake_ocr):
    m = _cart(client, session, fake_ocr)
    assert _quote(client, m, {m["s2"]: "DELIVERY"}).json()["ready"]      # older: both DELIVERY, still unexpired
    assert _quote(client, m, {m["s2"]: "PICKUP"}).json()["ready"]        # latest: shop 2 PICKUP
    r = _order(client, m, {m["s2"]: "DELIVERY"})                         # stale choice: refused, not the old fee
    assert r.status_code == 409 and r.json()["error"]["code"] == "QUOTE_REQUIRED"
    r = _order(client, m, {m["s2"]: "PICKUP"}, key="mixed-0002")
    assert r.status_code == 201 and r.json()["fulfillment_type"] == "MIXED"


def test_an_expired_mixed_quote_is_refused(client, session, fake_ocr, fixed_clock):
    m = _cart(client, session, fake_ocr)
    _quote(client, m, {m["s2"]: "PICKUP"})
    fixed_clock.advance(minutes=31)
    r = _order(client, m, {m["s2"]: "PICKUP"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "QUOTE_REQUIRED"


# --- per-shop rules after the order -------------------------------------------------------------------------

def test_pickup_confirm_and_waybill_follow_each_shop_order(client, session, fake_ocr):
    p = _mixed(client, session, fake_ocr)
    accept(client, p["h1"], p["so1"])
    accept(client, p["h2"], p["so2"])
    code = {s["seller_id"]: s for s in _detail(client, p)["shop_orders"]}[p["s2"]]["pickup_code"]
    r = client.post(f"/sellers/me/shop-orders/{p['so1']}/pickup-confirm", headers=p["h1"], json={"code": code})
    assert r.status_code == 409 and r.json()["error"]["code"] == "NOT_PICKUP_ORDER"
    r = waybill(client, p["h2"], p["so2"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "PICKUP_NO_SHIPMENT"
    assert waybill(client, p["h1"], p["so1"]).status_code == 201
    r = client.post(f"/sellers/me/shop-orders/{p['so2']}/pickup-confirm", headers=p["h2"], json={"code": code})
    assert r.status_code == 200 and r.json()["status"] == "DELIVERED" and r.json()["fulfillment_type"] == "PICKUP"


def test_cod_money_of_the_pickup_shop_counts_as_collected_only_at_pickup_confirm(client, session, fake_ocr):
    p = _mixed(client, session, fake_ocr)
    accept(client, p["h1"], p["so1"])
    accept(client, p["h2"], p["so2"])
    two = {s["seller_id"]: s for s in _detail(client, p)["shop_orders"]}[p["s2"]]
    assert refunds.collected(session, _so(session, p["so2"])) == 0
    assert refunds.collected(session, _so(session, p["so1"])) == 0
    client.post(f"/sellers/me/shop-orders/{p['so2']}/pickup-confirm", headers=p["h2"], json={"code": two["pickup_code"]})
    assert refunds.collected(session, _so(session, p["so2"])) == two["goods_total"]  # fee 0
    assert refunds.collected(session, _so(session, p["so1"])) == 0  # the delivery is still on its way


def test_no_show_cancels_and_refunds_only_the_pickup_shop_of_a_paid_mixed_order(client, session, fake_ocr, fixed_clock):
    from tests.integration.test_payments import callback, pay
    p = _mixed(client, session, fake_ocr, method="ONLINE")
    txn = pay(client, p["hb"], p["order"]["order_id"]).json()
    assert txn["amount"] == p["quote"]["grand_total"]
    assert callback(client, txn["request_ref"], txn["amount"]).status_code == 200
    accept(client, p["h1"], p["so1"])
    accept(client, p["h2"], p["so2"])
    fixed_clock.advance(days=3)
    assert jobs.cancel_pickup_no_shows() == 1
    one, two = _so(session, p["so1"]), _so(session, p["so2"])
    assert (two.status, two.cancelled_by) == ("CANCELLED", "SYSTEM")
    assert one.status == "ACCEPTED" and one.cancelled_by is None
    pickup_goods = {s["seller_id"]: s for s in p["order"]["shop_orders"]}[p["s2"]]["goods_total"]
    assert session.scalars(select(Refund.amount).where(Refund.shop_order_id == p["so2"])).all() == [pickup_goods]
    assert session.scalar(select(func.count()).select_from(Refund).where(Refund.shop_order_id == p["so1"])) == 0
    _assert_summaries(session)  # the summary is never rewritten when a shop order changes


def test_not_received_complaint_is_refused_only_for_the_pickup_shop(demo_client, session, fake_ocr):
    from tests.fulfilment_factories import demo_event, seller_event, shipped
    from tests.support_factories import complain
    client = demo_client
    p = _mixed(client, session, fake_ocr)
    shipment_id = shipped(client, p["h1"], p["so1"])
    assert seller_event(client, p["h1"], shipment_id, "PICKED_UP").status_code == 200
    assert demo_event(client, p["h1"], shipment_id, "IN_TRANSIT").status_code == 200
    assert demo_event(client, p["h1"], shipment_id, "DELIVERED").status_code == 200
    accept(client, p["h2"], p["so2"])
    code = {s["seller_id"]: s for s in _detail(client, p)["shop_orders"]}[p["s2"]]["pickup_code"]
    client.post(f"/sellers/me/shop-orders/{p['so2']}/pickup-confirm", headers=p["h2"], json={"code": code})
    r = complain(client, p["hb"], p["so2"], issue_type="NOT_RECEIVED")
    assert r.status_code == 409 and r.json()["error"]["code"] == "COMPLAINT_NOT_ALLOWED"
    r = complain(client, p["hb"], p["so1"], issue_type="NOT_RECEIVED")
    assert r.status_code == 201, r.text


# --- the derived summary ------------------------------------------------------------------------------------

def test_order_summary_matches_its_shop_orders_for_every_kind(client, session, fake_ocr):
    m = _cart(client, session, fake_ocr)
    for i, shops in enumerate(({}, {m["s1"]: "PICKUP", m["s2"]: "PICKUP"}, {m["s2"]: "PICKUP"})):
        if i:
            put_item(client, m["hb"], m["p1"], 1)
            put_item(client, m["hb"], m["p2"], 1)
        assert _quote(client, m, shops).json()["ready"]
        r = _order(client, m, shops, key=f"summary-{i:04d}")
        assert r.status_code == 201, r.text
        assert r.json()["fulfillment_type"] == ("DELIVERY", "PICKUP", "MIXED")[i]
    _assert_summaries(session)


def test_the_summary_is_written_only_where_the_order_is_created():
    """No code path updates orders.fulfillment_type after place_order (controlled redundancy)."""
    writes = []
    for path in (ROOT / "app").rglob("*.py"):
        src = path.read_text(encoding="utf-8")
        writes += [(path.name, w) for w in re.findall(r"\b(?:order|o)\.fulfillment_type\s*=(?!=)", src)]
        writes += [(path.name, "update") for _ in re.findall(r"update\(Order\)[^\n]*fulfillment_type", src)]
    assert writes == []
    service = (ROOT / "app" / "modules" / "orders" / "service.py").read_text(encoding="utf-8")
    assert len(re.findall(r"\bOrder\(", service)) == 1


# --- migration 002 -------------------------------------------------------------------------------------------

def test_migration_002_upgrades_an_old_database_and_runs_twice(client, session, fake_ocr, db_ready):
    m = _cart(client, session, fake_ocr)
    _quote(client, m, default="PICKUP")
    assert _order(client, m, default="PICKUP").status_code == 201
    sql = (ROOT / "db" / "migrations" / "002_shop_order_fulfillment.sql").read_text(encoding="utf-8")
    col = ("SELECT COLUMN_TYPE FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() "
           "AND TABLE_NAME = :t AND COLUMN_NAME = 'fulfillment_type'")
    try:
        with get_engine().begin() as conn:  # back to the shape before 002
            conn.execute(text("ALTER TABLE shop_order DROP COLUMN fulfillment_type"))
            conn.execute(text("ALTER TABLE orders MODIFY COLUMN fulfillment_type ENUM('DELIVERY', 'PICKUP') NOT NULL "
                              "DEFAULT 'DELIVERY'"))
    finally:
        for _ in range(2):
            with get_engine().begin() as conn:
                for stmt in split_sql(sql):
                    conn.execute(text(stmt))
    with get_engine().connect() as conn:
        assert conn.execute(text(col), {"t": "orders"}).scalar() == "enum('DELIVERY','PICKUP','MIXED')"
        assert conn.execute(text(col), {"t": "shop_order"}).scalar() == "enum('DELIVERY','PICKUP')"
        assert [r[0] for r in conn.execute(text("SELECT fulfillment_type FROM shop_order"))] == ["PICKUP", "PICKUP"]
    _assert_summaries(session)
