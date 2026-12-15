"""UC13 · Buyer cancellation by status (§8 Buyer cancellation; Decisions 2026-12-15 M5b: #51, multi-shop
money, 30-minute job never overwrites REJECTED)."""

from sqlalchemy import func, select

from app.models import AuditLog, OrderLine, Refund, Shipment, ShopOrder, StockReservation
from tests.fulfilment_factories import accept, cancel, demo_event, placed, reject, seller_event, shipped
from tests.integration.test_payments import callback, pay


def _so(session, shop_order_id) -> ShopOrder:
    session.expire_all()
    return session.get(ShopOrder, shop_order_id)


def _reservations(session, shop_order_id) -> set[str]:
    session.expire_all()
    return set(session.scalars(select(StockReservation.status).join(OrderLine, OrderLine.line_id == StockReservation.line_id)
                               .where(OrderLine.shop_order_id == shop_order_id)))


def _refunds(session) -> list[tuple[int, int, str]]:
    session.expire_all()
    return [(r.shop_order_id, int(r.amount), r.status) for r in session.scalars(select(Refund).order_by(Refund.refund_id))]


def _cancellation(client, h, shipment_id: int, answer: str):
    return client.post(f"/demo/shipments/{shipment_id}/cancellation", headers=h, json={"answer": answer})


# --- by status ----------------------------------------------------------------------------------------

def test_placed_shop_order_is_cancelled_at_once(client, session, fake_ocr):
    p = placed(client, session, fake_ocr)
    r = cancel(client, p["hb"], p["so1"], reason="Đặt nhầm")
    assert r.status_code == 200 and r.json()["status"] == "CANCELLED" and r.json()["cancelled_by"] == "BUYER"
    so = _so(session, p["so1"])
    assert so.cancel_reason == "Đặt nhầm" and _reservations(session, p["so1"]) == {"RELEASED"}
    assert _so(session, p["so2"]).status == "PLACED"  # the other shop's part is untouched
    assert session.scalar(select(func.count()).select_from(AuditLog).where(
        AuditLog.entity_name == "SHOP_ORDER", AuditLog.action == "CANCEL", AuditLog.actor_type == "BUYER")) == 1
    r = cancel(client, p["hb"], p["so1"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "CANCEL_NOT_ALLOWED"


def test_accepted_without_waybill_is_cancelled_at_once(client, session, fake_ocr):
    p = placed(client, session, fake_ocr)
    accept(client, p["h1"], p["so1"])
    assert cancel(client, p["hb"], p["so1"]).json()["status"] == "CANCELLED"
    assert _reservations(session, p["so1"]) == {"RELEASED"}


def test_accepted_with_waybill_waits_for_the_partner_then_confirmed(demo_client, session, fake_ocr):
    p = placed(demo_client, session, fake_ocr, q2=0)
    shipment_id = shipped(demo_client, p["h1"], p["so1"])
    r = cancel(demo_client, p["hb"], p["so1"])
    assert r.status_code == 200 and r.json()["status"] == "CANCEL_PENDING"
    session.expire_all()
    assert session.get(Shipment, shipment_id).status == "CANCEL_REQUESTED"
    assert _reservations(session, p["so1"]) == {"RESERVED"}  # kept while pending
    assert cancel(demo_client, p["hb"], p["so1"]).status_code == 409
    r = _cancellation(demo_client, p["h1"], shipment_id, "CONFIRM")
    assert r.status_code == 200 and r.json()["status"] == "CANCELLED"
    assert [e["milestone"] for e in r.json()["events"]] == ["CANCELLED"]
    so = _so(session, p["so1"])
    assert (so.status, so.cancelled_by) == ("CANCELLED", "BUYER") and _reservations(session, p["so1"]) == {"RELEASED"}
    assert _cancellation(demo_client, p["h1"], shipment_id, "CONFIRM").status_code == 409


def test_partner_refuses_waybill_cancellation_back_to_accepted(demo_client, session, fake_ocr):
    p = placed(demo_client, session, fake_ocr, q2=0)
    shipment_id = shipped(demo_client, p["h1"], p["so1"])
    cancel(demo_client, p["hb"], p["so1"])
    r = _cancellation(demo_client, p["h1"], shipment_id, "REFUSE")
    assert r.status_code == 200 and r.json()["status"] == "CREATED"
    so = _so(session, p["so1"])
    assert (so.status, so.cancelled_by) == ("ACCEPTED", None) and _reservations(session, p["so1"]) == {"RESERVED"}
    assert seller_event(demo_client, p["h1"], shipment_id).status_code == 200  # delivery goes on


def test_no_buyer_cancellation_from_shipping(demo_client, session, fake_ocr):
    p = placed(demo_client, session, fake_ocr, q2=0)
    shipment_id = shipped(demo_client, p["h1"], p["so1"])
    demo_event(demo_client, p["h1"], shipment_id, "PICKED_UP")
    r = cancel(demo_client, p["hb"], p["so1"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "CANCEL_NOT_ALLOWED"
    assert _so(session, p["so1"]).status == "SHIPPING"


def test_buyer_cancels_only_their_own_shop_orders(client, session, fake_ocr):
    from tests.order_factories import buyer
    p = placed(client, session, fake_ocr)
    other, _ = buyer(client, email="binh@example.com")
    r = cancel(client, other, p["so1"])
    assert r.status_code == 404 and r.json()["error"]["code"] == "SHOP_ORDER_NOT_FOUND"
    assert cancel(client, p["hb"], 999999).status_code == 404


def test_cancel_reason_is_required(client, session, fake_ocr):
    p = placed(client, session, fake_ocr)
    assert client.post(f"/buyers/me/shop-orders/{p['so1']}/cancel", headers=p["hb"], json={"reason": " "}).status_code == 422


# --- money across shops -------------------------------------------------------------------------------

def test_two_shops_one_rejected_before_payment_one_cancelled_after(client, session, fake_ocr):
    p = placed(client, session, fake_ocr, method="ONLINE")
    assert reject(client, p["h2"], p["so2"]).status_code == 200
    txn = pay(client, p["hb"], p["order"]["order_id"]).json()
    assert txn["amount"] == 80000  # shop 1 only: 2 × 30 000 + 20 000
    callback(client, txn["request_ref"], txn["amount"])
    assert _refunds(session) == []  # shop 2 was not part of the charge
    assert accept(client, p["h1"], p["so1"]).status_code == 200
    assert cancel(client, p["hb"], p["so1"]).status_code == 200
    assert _refunds(session) == [(p["so1"], 80000, "UNDER_REVIEW")]
    assert session.scalar(select(func.count()).select_from(AuditLog).where(
        AuditLog.entity_name == "REFUND", AuditLog.action == "OPEN")) == 1


def test_shop_order_rejected_after_the_charge_is_refunded_on_success(client, session, fake_ocr):
    p = placed(client, session, fake_ocr, method="ONLINE")
    txn = pay(client, p["hb"], p["order"]["order_id"]).json()
    assert txn["amount"] == 160000
    reject(client, p["h2"], p["so2"])
    callback(client, txn["request_ref"], txn["amount"])
    assert _refunds(session) == [(p["so2"], 80000, "UNDER_REVIEW")]
    assert _so(session, p["so1"]).status == "PLACED"  # paid in time: shop 1 goes on
    assert accept(client, p["h1"], p["so1"]).status_code == 200


def test_nothing_to_pay_when_every_shop_order_is_closed(client, session, fake_ocr):
    p = placed(client, session, fake_ocr, method="ONLINE")
    reject(client, p["h1"], p["so1"])
    cancel(client, p["hb"], p["so2"])
    r = pay(client, p["hb"], p["order"]["order_id"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "NOTHING_TO_PAY"


def test_cancelling_an_unpaid_online_shop_order_opens_no_refund(client, session, fake_ocr):
    p = placed(client, session, fake_ocr, method="ONLINE")
    cancel(client, p["hb"], p["so1"])
    assert _refunds(session) == []
