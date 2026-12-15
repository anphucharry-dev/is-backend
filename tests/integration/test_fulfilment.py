"""UC07 · Shop accepts or rejects, waybill, delivery milestones (Decisions 2026-12-15 M5b: #50–#54,
shipment status mapping)."""

from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.core import clock
from app.integrations import delivery
from app.models import AuditLog, Refund, Shipment, ShopOrder, StockReservation
from tests.fulfilment_factories import accept, demo_event, placed, reject, seller_event, shipped, waybill


@pytest.fixture
def p(client, session, fake_ocr):
    return placed(client, session, fake_ocr)


def _so(session, shop_order_id) -> ShopOrder:
    session.expire_all()
    return session.get(ShopOrder, shop_order_id)


def _reservations(session, shop_order_id) -> set[str]:
    from app.models import OrderLine
    session.expire_all()
    return set(session.scalars(select(StockReservation.status).join(OrderLine, OrderLine.line_id == StockReservation.line_id)
                               .where(OrderLine.shop_order_id == shop_order_id)))


# --- accept / reject ----------------------------------------------------------------------------------

def test_cod_order_is_accepted_at_once(client, session, p):
    r = accept(client, p["h1"], p["so1"])
    assert r.status_code == 200 and r.json()["status"] == "ACCEPTED" and r.json()["status_updated_at"].endswith("+07:00")
    assert session.scalar(select(func.count()).select_from(AuditLog).where(
        AuditLog.entity_name == "SHOP_ORDER", AuditLog.action == "ACCEPT")) == 1
    r = accept(client, p["h1"], p["so1"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "SHOP_ORDER_STATUS_CONFLICT"


def test_online_order_is_accepted_only_after_payment(client, session, fake_ocr):
    from tests.integration.test_payments import callback, pay
    p = placed(client, session, fake_ocr, method="ONLINE")
    r = accept(client, p["h1"], p["so1"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "PAYMENT_NOT_CONFIRMED"
    txn = pay(client, p["hb"], p["order"]["order_id"]).json()
    callback(client, txn["request_ref"], txn["amount"])
    assert accept(client, p["h1"], p["so1"]).status_code == 200


def test_reject_needs_a_reason_and_releases_stock(client, session, p):
    assert client.post(f"/sellers/me/shop-orders/{p['so1']}/reject", headers=p["h1"], json={"reason": ""}).status_code == 422
    r = reject(client, p["h1"], p["so1"])
    assert r.status_code == 200 and r.json()["status"] == "REJECTED"
    so = _so(session, p["so1"])
    assert so.reject_reason == "Hết hàng tại kho" and _reservations(session, p["so1"]) == {"RELEASED"}
    assert reject(client, p["h1"], p["so1"]).status_code == 409


def test_shop_sees_only_its_own_shop_orders(client, p):
    r = accept(client, p["h2"], p["so1"])
    assert r.status_code == 404 and r.json()["error"]["code"] == "SHOP_ORDER_NOT_FOUND"
    assert reject(client, p["h2"], p["so1"]).status_code == 404


# --- waybill ------------------------------------------------------------------------------------------

def test_waybill_after_accept_only_one_live_and_same_ref_returns_it(client, session, p):
    r = waybill(client, p["h1"], p["so1"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "SHOP_ORDER_STATUS_CONFLICT"  # not accepted yet
    accept(client, p["h1"], p["so1"])
    first = waybill(client, p["h1"], p["so1"], request_ref="ship-ref-0001")
    assert first.status_code == 201, first.text
    s = first.json()
    assert s["status"] == "CREATED" and s["send_status"] == "SENT" and s["waybill_code"] and s["partner_name"]
    created = clock.as_vn(session.get(Shipment, s["shipment_id"]).created_at)
    assert s["promised_at"] == (created + timedelta(days=3)).isoformat()
    again = waybill(client, p["h1"], p["so1"], request_ref="ship-ref-0001")
    assert again.status_code == 200 and again.json()["shipment_id"] == s["shipment_id"]
    other = waybill(client, p["h1"], p["so1"], request_ref="ship-ref-0002")
    assert other.status_code == 409 and other.json()["error"]["code"] == "SHIPMENT_EXISTS"
    session.expire_all()
    assert session.scalar(select(func.count()).select_from(Shipment)) == 1


def test_send_failed_waybill_can_be_requested_again(client, session, p):
    class Down:
        def create_waybill(self, request):
            raise ConnectionError("partner down")

        def request_cancel(self, waybill_code):
            return "PENDING"

    accept(client, p["h1"], p["so1"])
    delivery.set_waybill_partner(Down())
    try:
        r = waybill(client, p["h1"], p["so1"])
    finally:
        delivery.set_waybill_partner(None)
    assert r.status_code == 201 and r.json()["send_status"] == "SEND_FAILED" and r.json()["waybill_code"] is None
    assert waybill(client, p["h1"], p["so1"]).status_code == 201


# --- milestones ---------------------------------------------------------------------------------------

def test_seller_records_picked_up_order_becomes_shipping(client, session, p):
    shipment_id = shipped(client, p["h1"], p["so1"])
    r = seller_event(client, p["h1"], shipment_id)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "IN_TRANSIT" and [(e["milestone"], e["source"]) for e in body["events"]] == [("PICKED_UP", "SELLER")]
    assert _so(session, p["so1"]).status == "SHIPPING"
    r = seller_event(client, p["h1"], shipment_id)
    assert r.status_code == 409 and r.json()["error"]["code"] == "MILESTONE_EXISTS"
    assert seller_event(client, p["h1"], shipment_id, milestone="DELIVERED").status_code == 422  # seller: PICKED_UP only
    assert seller_event(client, p["h2"], shipment_id).status_code == 404


def test_event_time_not_in_future_and_not_before_previous(client, session, demo_client, fake_ocr):
    p = placed(demo_client, session, fake_ocr, q2=0)
    shipment_id = shipped(demo_client, p["h1"], p["so1"])
    future = (clock.now_vn() + timedelta(minutes=5)).isoformat()
    r = seller_event(demo_client, p["h1"], shipment_id, event_time=future)
    assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID_EVENT_TIME"
    picked = clock.now_vn() - timedelta(hours=2)
    assert seller_event(demo_client, p["h1"], shipment_id, event_time=picked.isoformat()).status_code == 200
    r = demo_event(demo_client, p["h1"], shipment_id, "IN_TRANSIT", event_time=(picked - timedelta(minutes=1)).isoformat())
    assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID_EVENT_TIME"
    assert demo_event(demo_client, p["h1"], shipment_id, "IN_TRANSIT", event_time=picked.isoformat()).status_code == 200


def test_milestones_in_order_delivered_fulfils(client, session, demo_client, fake_ocr):
    p = placed(demo_client, session, fake_ocr, q2=0)
    shipment_id = shipped(demo_client, p["h1"], p["so1"])
    r = demo_event(demo_client, p["h1"], shipment_id, "DELIVERED")
    assert r.status_code == 409 and r.json()["error"]["code"] == "INVALID_MILESTONE"  # before PICKED_UP
    for milestone in ("PICKED_UP", "IN_TRANSIT", "DELIVERED"):
        r = demo_event(demo_client, p["h1"], shipment_id, milestone)
        assert r.status_code == 200, r.text
    assert r.json()["status"] == "DELIVERED" and {e["source"] for e in r.json()["events"]} == {"SIMULATED"}
    assert _so(session, p["so1"]).status == "DELIVERED"
    assert _reservations(session, p["so1"]) == {"FULFILLED"}
    assert demo_event(demo_client, p["h1"], shipment_id, "FAILED").status_code == 409


def test_failed_delivery_cancels_by_system_and_releases(client, session, demo_client, fake_ocr):
    p = placed(demo_client, session, fake_ocr, q2=0)
    shipment_id = shipped(demo_client, p["h1"], p["so1"])
    demo_event(demo_client, p["h1"], shipment_id, "PICKED_UP")
    r = demo_event(demo_client, p["h1"], shipment_id, "FAILED")
    assert r.status_code == 200 and r.json()["status"] == "FAILED"
    so = _so(session, p["so1"])
    assert (so.status, so.cancelled_by, so.cancel_reason) == ("CANCELLED", "SYSTEM", "delivery failed")
    assert _reservations(session, p["so1"]) == {"RELEASED"}
    assert session.scalar(select(func.count()).select_from(Refund)) == 0  # COD: nothing collected


def test_failed_delivery_of_a_paid_online_order_opens_a_refund(client, session, demo_client, fake_ocr):
    from tests.integration.test_payments import callback, pay
    p = placed(demo_client, session, fake_ocr, method="ONLINE", q2=0)
    txn = pay(demo_client, p["hb"], p["order"]["order_id"]).json()
    callback(demo_client, txn["request_ref"], txn["amount"])
    shipment_id = shipped(demo_client, p["h1"], p["so1"])
    demo_event(demo_client, p["h1"], shipment_id, "PICKED_UP")
    demo_event(demo_client, p["h1"], shipment_id, "FAILED")
    session.expire_all()
    refunds = session.scalars(select(Refund)).all()
    assert [(r.shop_order_id, int(r.amount), r.status) for r in refunds] == [(p["so1"], 80000, "UNDER_REVIEW")]


def test_demo_shipment_routes_need_demo_mode_and_the_shops_seller(client, session, demo_client, fake_ocr):
    p = placed(demo_client, session, fake_ocr)
    shipment_id = shipped(demo_client, p["h1"], p["so1"])
    assert demo_event(client, p["h1"], shipment_id, "PICKED_UP").status_code == 404  # route absent without DEMO_MODE
    r = demo_event(demo_client, p["h2"], shipment_id, "PICKED_UP")
    assert r.status_code == 404 and r.json()["error"]["code"] == "SHIPMENT_NOT_FOUND"
