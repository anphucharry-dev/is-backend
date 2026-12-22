"""PICKUP (nhận tại cửa hàng), merge/integration section C: quote fee 0, pickup code, seller confirmation,
no waybill, 3-day no-show cancellation, completion, complaints. No new columns or statuses."""

import pytest
from sqlalchemy import func, select

from app import jobs
from app.models import AuditLog, Order, OrderLine, Refund, ShopOrder, StockReservation
from tests.fulfilment_factories import accept, waybill
from tests.order_factories import market, place, put_item, quote


def _pickup_quote(client, m):
    return client.post("/buyers/me/quotes", headers=m["hb"], json={"address_id": m["address_id"], "fulfillment_type": "PICKUP"})


def _place_pickup(client, m, method="COD"):
    return client.post("/buyers/me/orders", headers=m["hb"], json={
        "address_id": m["address_id"], "payment_method": method, "fulfillment_type": "PICKUP",
        "request_key": f"pickup-{method}-{m['p1']}"})


def _pickup_order(client, session, ocr, method="COD") -> dict:
    m = market(client, session, ocr)
    assert put_item(client, m["hb"], m["p1"], 2).status_code == 200
    r = _pickup_quote(client, m)
    assert r.status_code == 200 and r.json()["ready"], r.text
    r = _place_pickup(client, m, method)
    assert r.status_code == 201, r.text
    order = r.json()
    return {**m, "order": order, "so": order["shop_orders"][0]["shop_order_id"]}


def _detail(client, p):
    return client.get(f"/buyers/me/orders/{p['order']['order_id']}", headers=p["hb"]).json()


def _confirm(client, p, code):
    return client.post(f"/sellers/me/shop-orders/{p['so']}/pickup-confirm", headers=p["h1"], json={"code": code})


def _paid(client, p):
    from tests.integration.test_payments import callback, pay
    txn = pay(client, p["hb"], p["order"]["order_id"]).json()
    assert callback(client, txn["request_ref"], txn["amount"]).status_code == 200


def _so(session, shop_order_id) -> ShopOrder:
    session.expire_all()
    return session.get(ShopOrder, shop_order_id)


def _reservations(session, shop_order_id) -> set[str]:
    session.expire_all()
    return set(session.scalars(select(StockReservation.status).join(OrderLine, OrderLine.line_id == StockReservation.line_id)
                               .where(OrderLine.shop_order_id == shop_order_id)))


def test_pickup_quote_costs_nothing_and_cannot_pay_for_a_delivery_order(client, session, fake_ocr):
    m = market(client, session, fake_ocr)
    put_item(client, m["hb"], m["p1"], 1)
    r = _pickup_quote(client, m)
    body = r.json()
    assert r.status_code == 200 and body["fulfillment_type"] == "PICKUP" and body["delivery_total"] == 0
    assert body["shops"][0]["fee"] == 0 and body["shops"][0]["pickup_address"]
    r = place(client, m["hb"], m["address_id"])  # DELIVERY order (field left out) must not use the free PICKUP quote
    assert r.status_code == 409 and r.json()["error"]["code"] == "QUOTE_REQUIRED"


def test_old_order_payload_without_fulfillment_type_is_delivery(client, session, fake_ocr):
    m = market(client, session, fake_ocr)
    put_item(client, m["hb"], m["p1"], 1)
    assert quote(client, m["hb"], m["address_id"]).json()["fulfillment_type"] == "DELIVERY"
    r = place(client, m["hb"], m["address_id"])
    assert r.status_code == 201 and r.json()["fulfillment_type"] == "DELIVERY"
    assert r.json()["shop_orders"][0]["pickup_address"] is None and r.json()["shop_orders"][0]["pickup_code"] is None
    so = r.json()["shop_orders"][0]["shop_order_id"]
    accept(client, m["h1"], so)
    r = client.post(f"/sellers/me/shop-orders/{so}/pickup-confirm", headers=m["h1"], json={"code": "PICKUP-1234"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "NOT_PICKUP_ORDER"


def test_cod_pickup_lifecycle_to_completed(client, session, fake_ocr):
    p = _pickup_order(client, session, fake_ocr)
    assert p["order"]["fulfillment_type"] == "PICKUP" and p["order"]["delivery_total"] == 0
    detail = _detail(client, p)["shop_orders"][0]
    code = detail["pickup_code"]
    assert code.startswith("PICKUP-") and detail["pickup_address"]
    listed = client.get("/buyers/me/orders", headers=p["hb"]).json()[0]["shop_orders"][0]
    assert listed["pickup_code"] is None and listed["pickup_address"] == detail["pickup_address"]  # code: detail only
    seller_row = next(o for o in client.get("/sellers/me/orders", headers=p["h1"]).json() if o["shop_order_id"] == p["so"])
    assert seller_row["fulfillment_type"] == "PICKUP" and seller_row["pickup_code"] is None

    assert _confirm(client, p, code).status_code == 409  # still PLACED
    r = accept(client, p["h1"], p["so"])
    assert r.status_code == 200 and r.json()["fulfillment_type"] == "PICKUP"
    r = _confirm(client, p, "PICKUP-WRONG000")
    assert r.status_code == 422 and r.json()["error"]["code"] == "PICKUP_CODE_INVALID"
    assert _so(session, p["so"]).status == "ACCEPTED"

    r = _confirm(client, p, code)
    assert r.status_code == 200 and r.json()["status"] == "DELIVERED"
    assert _reservations(session, p["so"]) == {"FULFILLED"}
    log = session.scalars(select(AuditLog).where(AuditLog.entity_name == "SHOP_ORDER", AuditLog.entity_id == str(p["so"]),
                                                 AuditLog.action == "PICKUP_CONFIRM")).one()
    assert log.actor_type == "SELLER" and log.seller_id == p["s1"]
    assert _confirm(client, p, code).status_code == 409  # once
    r = client.post(f"/buyers/me/shop-orders/{p['so']}/confirm-receipt", headers=p["hb"])
    assert r.status_code == 200 and r.json()["status"] == "COMPLETED"


def test_online_pickup_lifecycle_code_without_prefix_and_completion_job(client, session, fake_ocr, fixed_clock):
    p = _pickup_order(client, session, fake_ocr, method="ONLINE")
    _paid(client, p)
    assert accept(client, p["h1"], p["so"]).status_code == 200
    code = _detail(client, p)["shop_orders"][0]["pickup_code"]
    assert _confirm(client, p, " " + code.removeprefix("PICKUP-").lower()).status_code == 200
    fixed_clock.advance(days=3, seconds=-1)
    assert jobs.complete_delivered_orders() == 0
    fixed_clock.advance(seconds=1)
    assert jobs.complete_delivered_orders() == 1
    assert _so(session, p["so"]).status == "COMPLETED"


def test_pickup_shop_order_has_no_waybill(client, session, fake_ocr):
    p = _pickup_order(client, session, fake_ocr)
    accept(client, p["h1"], p["so"])
    r = waybill(client, p["h1"], p["so"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "PICKUP_NO_SHIPMENT"


def test_uncollected_paid_pickup_is_cancelled_after_3_days_and_refunded(client, session, fake_ocr, fixed_clock):
    p = _pickup_order(client, session, fake_ocr, method="ONLINE")
    _paid(client, p)
    accept(client, p["h1"], p["so"])
    fixed_clock.advance(days=3, seconds=-1)
    assert jobs.cancel_pickup_no_shows() == 0
    fixed_clock.advance(seconds=1)
    assert jobs.cancel_pickup_no_shows() == 1
    assert jobs.cancel_pickup_no_shows() == 0
    so = _so(session, p["so"])
    assert (so.status, so.cancelled_by) == ("CANCELLED", "SYSTEM")
    assert _reservations(session, p["so"]) == {"RELEASED"}
    assert session.scalar(select(func.count()).select_from(Refund).where(Refund.shop_order_id == p["so"])) == 1


def test_uncollected_cod_pickup_is_cancelled_without_refund(client, session, fake_ocr, fixed_clock):
    p = _pickup_order(client, session, fake_ocr)
    accept(client, p["h1"], p["so"])
    fixed_clock.advance(days=3)
    assert jobs.cancel_pickup_no_shows() == 1
    assert session.scalar(select(func.count()).select_from(Refund).where(Refund.shop_order_id == p["so"])) == 0


def test_buyer_cancels_an_accepted_pickup_at_once(client, session, fake_ocr):
    from tests.fulfilment_factories import cancel
    p = _pickup_order(client, session, fake_ocr)
    accept(client, p["h1"], p["so"])
    r = cancel(client, p["hb"], p["so"])
    assert r.status_code == 200 and r.json()["status"] == "CANCELLED"


@pytest.mark.parametrize("issue_type, expected", [("NOT_RECEIVED", 409), ("DAMAGED", 201)])
def test_not_received_complaint_is_refused_for_pickup(client, session, fake_ocr, issue_type, expected):
    from tests.support_factories import complain
    p = _pickup_order(client, session, fake_ocr)
    accept(client, p["h1"], p["so"])
    _confirm(client, p, _detail(client, p)["shop_orders"][0]["pickup_code"])
    r = complain(client, p["hb"], p["so"], issue_type=issue_type)
    assert r.status_code == expected, r.text
    if expected == 409:
        assert r.json()["error"]["code"] == "COMPLAINT_NOT_ALLOWED"


def test_order_row_keeps_pickup(session, client, fake_ocr):
    p = _pickup_order(client, session, fake_ocr)
    assert session.get(Order, p["order"]["order_id"]).fulfillment_type == "PICKUP"
