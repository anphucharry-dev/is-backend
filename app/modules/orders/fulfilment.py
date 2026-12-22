"""UC07 (shop accepts or rejects, waybill, milestones), UC13 (buyer cancellation) and receipt
(ERD §8; Decisions 2026-12-15 M5b #1, #3, #4, #50–#54, shipment status mapping, multi-shop money).

Every state change locks ORDERS → PAYMENT_TXN → SHOP_ORDER → SHIPMENT, then re-reads the status."""

import logging
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.errors import Conflict, Invalid, NotFound
from app.integrations import delivery
from app.models import Order, OrderLine, PaymentTxn, Seller, Shipment, ShipmentEvent, ShopOrder, StockReservation
from app.models.enums import (
    CancelledBy,
    EventSource,
    FulfillmentType,
    Milestone,
    PaymentMethod,
    ReservationStatus,
    ResultStatus,
    SendStatus,
    ShipmentStatus,
    ShopOrderStatus,
)
from app.modules.orders import lifecycle, schemas
from app.modules.orders import service as orders
from app.shared.audit import Actor, record
from app.shared.notify import notify

logger = logging.getLogger(__name__)
FAILED_REASON = "delivery failed"
REFUND_REASONS = {
    "BUYER": "Người mua hủy đơn đã thanh toán",
    "REJECT": "Shop từ chối đơn đã thanh toán",
    "FAILED": "Giao hàng thất bại với đơn đã thanh toán",
    "NO_SHOW": "Người mua không đến nhận hàng tại cửa hàng (đơn đã thanh toán)",
}
COMPLETE_AFTER_DAYS = 3
PICKUP_WAIT_DAYS = 3  # an ACCEPTED PICKUP shop order not collected within this many days is cancelled by SYSTEM
NO_SHOW_REASON = "pickup not collected"
_DEAD = {ShipmentStatus.CANCELLED.value, ShipmentStatus.FAILED.value}


def _not_found() -> NotFound:
    return NotFound("SHOP_ORDER_NOT_FOUND", "Không tìm thấy đơn của shop.")


def _status_conflict() -> Conflict:
    return Conflict("SHOP_ORDER_STATUS_CONFLICT", "Trạng thái hiện tại của đơn không cho phép thao tác này.")


def _lock_chain(session: Session, order_id: int, shop_order_id: int) -> tuple[Order, list[PaymentTxn], ShopOrder]:
    order = lifecycle.lock_order(session, order_id)              # 1. ORDERS
    charges = lifecycle.lock_charges(session, order_id)          # 2. PAYMENT_TXN
    so = lifecycle.lock_shop_order(session, shop_order_id)       # 3. SHOP_ORDER
    return order, charges, so


def _seller_shop_order(session: Session, seller_id: int, shop_order_id: int) -> ShopOrder:
    so = session.get(ShopOrder, shop_order_id)
    if so is None or so.seller_id != seller_id:
        raise _not_found()
    return so


def _buyer_shop_order(session: Session, buyer_id: int, shop_order_id: int) -> ShopOrder:
    so = session.get(ShopOrder, shop_order_id)
    if so is None or session.get(Order, so.order_id).buyer_id != buyer_id:
        raise _not_found()
    return so


def _set_status(session: Session, so: ShopOrder, status: str, action: str, actor: Actor, now: datetime,
                reason: str | None = None) -> None:
    old = so.status
    so.status, so.status_updated_at = status, now
    session.flush()
    record(session, actor, "SHOP_ORDER", so.shop_order_id, action, old={"status": old}, new={"status": status}, reason=reason)


# --- tracking -----------------------------------------------------------------------------------------

def _events(session: Session, shipment_id: int) -> list[ShipmentEvent]:
    return list(session.scalars(select(ShipmentEvent).where(ShipmentEvent.shipment_id == shipment_id)
                                .order_by(ShipmentEvent.event_time, ShipmentEvent.event_id)))


def event_out(e: ShipmentEvent) -> schemas.EventOut:
    return schemas.EventOut(event_id=e.event_id, milestone=e.milestone, event_time=e.event_time, source=e.source,
                            recorded_at=e.recorded_at)


def shipment_out(session: Session, sh: Shipment) -> schemas.ShipmentOut:
    return schemas.ShipmentOut(shipment_id=sh.shipment_id, shop_order_id=sh.shop_order_id, request_ref=sh.request_ref,
                               waybill_code=sh.waybill_code, partner_name=sh.partner_name, send_status=sh.send_status,
                               status=sh.status, promised_at=sh.promised_at, created_at=sh.created_at,
                               events=[event_out(e) for e in _events(session, sh.shipment_id)])


def tracking_fields(session: Session, so: ShopOrder) -> dict:
    """UC08: shipments with their milestone history; the latest milestone is the last event by event_time."""
    shipments = [shipment_out(session, sh) for sh in session.scalars(
        select(Shipment).where(Shipment.shop_order_id == so.shop_order_id).order_by(Shipment.shipment_id))]
    events = sorted((e for sh in shipments for e in sh.events), key=lambda e: (e.event_time, e.event_id))
    return {"reject_reason": so.reject_reason, "shipments": shipments, "latest_milestone": events[-1] if events else None}


def seller_view(session: Session, so: ShopOrder) -> schemas.SellerShopOrderOut:
    order = session.get(Order, so.order_id)
    return schemas.SellerShopOrderOut(**orders._shop_order_fields(session, so), order_id=order.order_id,
                                      payment_method=order.payment_method,
                                      placed_at=order.placed_at,
                                      ship_name=order.ship_name, ship_phone=order.ship_phone, ship_address=order.ship_address)


def buyer_view(session: Session, so: ShopOrder) -> schemas.ShopOrderOut:
    return schemas.ShopOrderOut(**orders._shop_order_fields(session, so))


# --- UC07 seller side ---------------------------------------------------------------------------------

def accept(session: Session, seller_id: int, shop_order_id: int) -> schemas.SellerShopOrderOut:
    found = _seller_shop_order(session, seller_id, shop_order_id)
    order, charges, so = _lock_chain(session, found.order_id, shop_order_id)
    if so.status != ShopOrderStatus.PLACED.value:
        raise _status_conflict()
    if order.payment_method == PaymentMethod.ONLINE.value and not any(
            t.result_status == ResultStatus.SUCCESS.value for t in charges):
        raise Conflict("PAYMENT_NOT_CONFIRMED", "Đơn thanh toán online chưa được xác nhận đã trả tiền.")
    _set_status(session, so, ShopOrderStatus.ACCEPTED.value, "ACCEPT", Actor.seller(seller_id), clock.now())
    notify("BUYER", order.buyer_id, "SHOP_ORDER_ACCEPTED", {"shop_order_id": so.shop_order_id})
    return seller_view(session, so)


def reject(session: Session, seller_id: int, shop_order_id: int, reason: str) -> schemas.SellerShopOrderOut:
    found = _seller_shop_order(session, seller_id, shop_order_id)
    order, charges, so = _lock_chain(session, found.order_id, shop_order_id)
    if so.status != ShopOrderStatus.PLACED.value:
        raise _status_conflict()
    now = clock.now()
    so.reject_reason = reason
    lifecycle.release_reservations(session, so.shop_order_id, now)
    _set_status(session, so, ShopOrderStatus.REJECTED.value, "REJECT", Actor.seller(seller_id), now, reason)
    lifecycle.refund_if_paid(session, order, charges, so, REFUND_REASONS["REJECT"], now)
    notify("BUYER", order.buyer_id, "SHOP_ORDER_REJECTED", {"shop_order_id": so.shop_order_id})
    return seller_view(session, so)


def is_pickup(so: ShopOrder) -> bool:
    """Per shop order (migration 002): one order may hold a DELIVERY and a PICKUP shop order."""
    return so.fulfillment_type == FulfillmentType.PICKUP.value


def _no_shipment() -> Conflict:
    return Conflict("PICKUP_NO_SHIPMENT", "Đơn nhận tại cửa hàng không tạo vận đơn.")


def request_shipment(session: Session, seller_id: int, shop_order_id: int, request_ref: str) -> tuple[schemas.ShipmentOut, bool]:
    """#50: one live waybill per shop order; the same request_ref returns the shipment already made. PICKUP: none."""
    found = _seller_shop_order(session, seller_id, shop_order_id)
    if is_pickup(found):
        raise _no_shipment()
    existing = session.scalars(select(Shipment).where(Shipment.request_ref == request_ref)).first()
    if existing is not None:
        if existing.shop_order_id != shop_order_id:
            raise Conflict("REQUEST_KEY_TAKEN", "Mã yêu cầu đã được dùng.")
        return shipment_out(session, existing), False
    order, _, so = _lock_chain(session, found.order_id, shop_order_id)
    if so.status != ShopOrderStatus.ACCEPTED.value:
        raise _status_conflict()
    shipments = lifecycle.lock_shipments(session, shop_order_id)       # 4. SHIPMENT
    if any(sh.status not in _DEAD and sh.send_status != SendStatus.SEND_FAILED.value for sh in shipments):
        raise Conflict("SHIPMENT_EXISTS", "Đơn này đã có vận đơn đang hiệu lực.")
    now = clock.now()
    sh = Shipment(shop_order_id=shop_order_id, request_ref=request_ref, partner_name=delivery.PARTNER_NAME,
                  send_status=SendStatus.NOT_SENT.value, status=ShipmentStatus.REQUESTED.value, created_at=now)
    session.add(sh)
    session.flush()  # request_ref is saved before the partner is asked (§8)
    item_count = sum(session.scalars(select(OrderLine.quantity).where(OrderLine.shop_order_id == shop_order_id)))
    try:
        answer = delivery.get_waybill_partner().create_waybill(delivery.WaybillRequest(
            request_ref=request_ref, pickup_address=session.get(Seller, so.seller_id).pickup_address or "",
            ship_address=order.ship_address, item_count=item_count))
        sh.waybill_code, sh.partner_name = answer.waybill_code, answer.partner_name
        sh.send_status, sh.status, sh.promised_at = SendStatus.SENT.value, ShipmentStatus.CREATED.value, now + delivery.PROMISE
    except Exception:  # noqa: BLE001 - any partner problem leaves a SEND_FAILED request the seller may repeat
        logger.exception("waybill request %s could not be sent", request_ref)
        sh.send_status = SendStatus.SEND_FAILED.value
    session.flush()
    record(session, Actor.seller(seller_id), "SHIPMENT", sh.shipment_id, "CREATE",
           new={"shop_order_id": shop_order_id, "send_status": sh.send_status, "waybill_code": sh.waybill_code})
    if sh.waybill_code:
        notify("BUYER", order.buyer_id, "WAYBILL_CREATED", {"shop_order_id": shop_order_id, "waybill_code": sh.waybill_code})
    return shipment_out(session, sh), True


def _locked_shipment(session: Session, seller_id: int, shipment_id: int) -> tuple[Order, list[PaymentTxn], ShopOrder, Shipment]:
    found = session.get(Shipment, shipment_id)
    if found is None or session.get(ShopOrder, found.shop_order_id).seller_id != seller_id:
        raise NotFound("SHIPMENT_NOT_FOUND", "Không tìm thấy vận đơn.")
    so_found = session.get(ShopOrder, found.shop_order_id)
    order, charges, so = _lock_chain(session, so_found.order_id, so_found.shop_order_id)
    sh = next(s for s in lifecycle.lock_shipments(session, so.shop_order_id) if s.shipment_id == shipment_id)
    return order, charges, so, sh


def _allowed(milestone: str, sh: Shipment, so: ShopOrder, recorded: set[str]) -> bool:
    """#52: PICKED_UP from a CREATED waybill of an ACCEPTED shop order; IN_TRANSIT, DELIVERED, FAILED after it."""
    if milestone == Milestone.PICKED_UP.value:
        return sh.status == ShipmentStatus.CREATED.value and so.status == ShopOrderStatus.ACCEPTED.value
    return Milestone.PICKED_UP.value in recorded and sh.status == ShipmentStatus.IN_TRANSIT.value


def record_event(session: Session, seller_id: int, shipment_id: int, milestone: str, event_time: datetime | None,
                 source: str) -> schemas.ShipmentOut:
    order, charges, so, sh = _locked_shipment(session, seller_id, shipment_id)
    if is_pickup(so):  # cannot happen (no waybill is ever made for PICKUP); kept as a guard
        raise _no_shipment()
    events = _events(session, shipment_id)
    recorded = {e.milestone for e in events}
    if milestone in recorded:
        raise Conflict("MILESTONE_EXISTS", "Mốc giao hàng này đã được ghi.")
    if not _allowed(milestone, sh, so, recorded):
        raise Conflict("INVALID_MILESTONE", "Mốc giao hàng không hợp lệ với trạng thái hiện tại của vận đơn.")
    now = clock.now()
    at = clock.to_db(event_time) if event_time is not None else now
    if at > now or (events and at < events[-1].event_time):
        raise Invalid("INVALID_EVENT_TIME", "Thời điểm của mốc không được ở tương lai hoặc trước mốc trước đó.",
                      details=[{"field": "event_time", "message": "must be ≤ now and ≥ the previous milestone"}])
    session.add(ShipmentEvent(shipment_id=shipment_id, milestone=milestone, event_time=at, source=source, recorded_at=now))
    actor = Actor.seller(seller_id) if source == EventSource.SELLER.value else Actor.partner()
    if milestone in (Milestone.PICKED_UP.value, Milestone.IN_TRANSIT.value):
        sh.status = ShipmentStatus.IN_TRANSIT.value
    else:
        sh.status = milestone  # DELIVERED → DELIVERED, FAILED → FAILED
    session.flush()
    record(session, actor, "SHIPMENT", shipment_id, "EVENT", new={"milestone": milestone, "source": source,
                                                                  "event_time": at.isoformat()})
    if milestone == Milestone.PICKED_UP.value:
        _set_status(session, so, ShopOrderStatus.SHIPPING.value, "SHIP", actor, now)
    elif milestone == Milestone.DELIVERED.value:
        _fulfil_reservations(session, so, now)
        _set_status(session, so, ShopOrderStatus.DELIVERED.value, "DELIVER", actor, now)
    elif milestone == Milestone.FAILED.value:  # #1: cancelled by SYSTEM, no second attempt
        lifecycle.cancel_shop_order(session, so, CancelledBy.SYSTEM.value, FAILED_REASON, Actor.system(), now, order.buyer_id)
        lifecycle.refund_if_paid(session, order, charges, so, REFUND_REASONS["FAILED"], now)
    notify("BUYER", order.buyer_id, "SHIPMENT_MILESTONE", {"shop_order_id": so.shop_order_id, "milestone": milestone})
    return shipment_out(session, sh)


def _fulfil_reservations(session: Session, so: ShopOrder, now: datetime) -> None:
    session.execute(StockReservation.__table__.update()
                    .where(StockReservation.line_id.in_(select(OrderLine.line_id).where(OrderLine.shop_order_id == so.shop_order_id)),
                           StockReservation.status == ReservationStatus.RESERVED.value)
                    .values(status=ReservationStatus.FULFILLED.value, closed_at=now))


def _same_code(given: str, expected: str) -> bool:
    given = given.strip().upper()
    prefix = orders.PICKUP_PREFIX
    return given == expected.upper() or (not given.startswith(prefix) and prefix + given == expected.upper())


def pickup_confirm(session: Session, seller_id: int, shop_order_id: int, code: str) -> schemas.SellerShopOrderOut:
    """PICKUP (merge/integration C.10): the buyer shows the pickup code at the shop. ACCEPTED → DELIVERED (no SHIPPING).
    ONLINE orders were paid before ACCEPT; COD money counts as collected now, as for a COD DELIVERED order."""
    found = _seller_shop_order(session, seller_id, shop_order_id)
    order, charges, so = _lock_chain(session, found.order_id, shop_order_id)
    if not is_pickup(so):
        raise Conflict("NOT_PICKUP_ORDER", "Đơn này giao tận nơi, không xác nhận nhận tại cửa hàng.")
    if so.status != ShopOrderStatus.ACCEPTED.value:
        raise _status_conflict()
    if order.payment_method == PaymentMethod.ONLINE.value and not any(
            t.result_status == ResultStatus.SUCCESS.value for t in charges):
        raise Conflict("PAYMENT_NOT_CONFIRMED", "Đơn thanh toán online chưa được xác nhận đã trả tiền.")
    expected = orders.pickup_code(session, so)
    if expected is None or not _same_code(code, expected):
        raise Invalid("PICKUP_CODE_INVALID", "Mã nhận hàng không đúng.", details=[{"field": "code", "message": "does not match"}])
    now = clock.now()
    _fulfil_reservations(session, so, now)
    _set_status(session, so, ShopOrderStatus.DELIVERED.value, "PICKUP_CONFIRM", Actor.seller(seller_id), now)
    notify("BUYER", order.buyer_id, "PICKUP_COLLECTED", {"shop_order_id": so.shop_order_id})
    return seller_view(session, so)


def cancel_pickup_no_show(session: Session, order: Order, charges: list[PaymentTxn], so: ShopOrder, now: datetime) -> bool:
    """Job: an ACCEPTED PICKUP shop order not collected in time → CANCELLED by SYSTEM, reservations released, REFUND
    if it was paid online (the failed-delivery path of open-issue #1). Re-checks the state after the lock."""
    if not is_pickup(so) or so.status != ShopOrderStatus.ACCEPTED.value:
        return False
    lifecycle.cancel_shop_order(session, so, CancelledBy.SYSTEM.value, NO_SHOW_REASON, Actor.system(), now, order.buyer_id)
    lifecycle.refund_if_paid(session, order, charges, so, REFUND_REASONS["NO_SHOW"], now)
    return True


# --- UC13 buyer cancellation --------------------------------------------------------------------------

def _not_allowed() -> Conflict:
    return Conflict("CANCEL_NOT_ALLOWED", "Đơn ở trạng thái này không hủy được; sau khi nhận hàng có thể khiếu nại.")


def _cancel_now(session: Session, order: Order, charges: list[PaymentTxn], so: ShopOrder, reason: str, now: datetime) -> None:
    lifecycle.cancel_shop_order(session, so, CancelledBy.BUYER.value, reason, Actor.buyer(order.buyer_id), now)
    lifecycle.refund_if_paid(session, order, charges, so, REFUND_REASONS["BUYER"], now)


def cancel_by_buyer(session: Session, buyer_id: int, shop_order_id: int, reason: str) -> schemas.ShopOrderOut:
    """§8: PLACED, or ACCEPTED without a waybill → at once; ACCEPTED with a waybill → CANCEL_PENDING until the
    partner answers (#3, #51); SHIPPING and later → no cancellation."""
    found = _buyer_shop_order(session, buyer_id, shop_order_id)
    order, charges, so = _lock_chain(session, found.order_id, shop_order_id)
    now = clock.now()
    if so.status == ShopOrderStatus.PLACED.value:
        _cancel_now(session, order, charges, so, reason, now)
    elif so.status == ShopOrderStatus.ACCEPTED.value:
        waybill = next((sh for sh in lifecycle.lock_shipments(session, shop_order_id)
                        if sh.status == ShipmentStatus.CREATED.value and sh.waybill_code), None)
        if waybill is None:
            _cancel_now(session, order, charges, so, reason, now)
        else:
            answer = delivery.get_waybill_partner().request_cancel(waybill.waybill_code)
            if answer == "REFUSED":
                raise _not_allowed()
            if answer == "CONFIRMED":
                _waybill_cancelled(session, waybill, now)
                _cancel_now(session, order, charges, so, reason, now)
            else:
                waybill.status = ShipmentStatus.CANCEL_REQUESTED.value
                so.cancel_reason = reason
                _set_status(session, so, ShopOrderStatus.CANCEL_PENDING.value, "CANCEL_REQUEST", Actor.buyer(buyer_id), now,
                            reason)
                notify("SELLER", so.seller_id, "CANCEL_REQUESTED", {"shop_order_id": so.shop_order_id})
    else:
        raise _not_allowed()
    return buyer_view(session, so)


def _waybill_cancelled(session: Session, sh: Shipment, now: datetime) -> None:
    sh.status = ShipmentStatus.CANCELLED.value
    session.add(ShipmentEvent(shipment_id=sh.shipment_id, milestone=Milestone.CANCELLED.value, event_time=now,
                              source=EventSource.SIMULATED.value, recorded_at=now))
    session.flush()
    record(session, Actor.partner(), "SHIPMENT", sh.shipment_id, "EVENT", new={"milestone": Milestone.CANCELLED.value})


def partner_cancellation(session: Session, seller_id: int, shipment_id: int, answer: str) -> schemas.ShipmentOut:
    """DEMO (#51): the partner's answer to a waybill cancellation. CONFIRM → shop order CANCELLED (by the buyer
    who asked); REFUSE → back to ACCEPTED, the waybill stays valid (#3)."""
    order, charges, so, sh = _locked_shipment(session, seller_id, shipment_id)
    if sh.status != ShipmentStatus.CANCEL_REQUESTED.value or so.status != ShopOrderStatus.CANCEL_PENDING.value:
        raise _status_conflict()
    now = clock.now()
    if answer == "CONFIRM":
        _waybill_cancelled(session, sh, now)
        _cancel_now(session, order, charges, so, so.cancel_reason or "", now)
    else:
        sh.status = ShipmentStatus.CREATED.value
        so.cancel_reason = None
        _set_status(session, so, ShopOrderStatus.ACCEPTED.value, "CANCEL_REFUSED", Actor.partner(), now)
        notify("BUYER", order.buyer_id, "CANCEL_REFUSED", {"shop_order_id": so.shop_order_id})
    return shipment_out(session, sh)


# --- completion (#54) ---------------------------------------------------------------------------------

def complete(session: Session, so: ShopOrder, actor: Actor, now: datetime) -> bool:
    if so.status != ShopOrderStatus.DELIVERED.value:
        return False
    _set_status(session, so, ShopOrderStatus.COMPLETED.value, "COMPLETE", actor, now)
    return True


def confirm_receipt(session: Session, buyer_id: int, shop_order_id: int) -> schemas.ShopOrderOut:
    found = _buyer_shop_order(session, buyer_id, shop_order_id)
    _, _, so = _lock_chain(session, found.order_id, shop_order_id)
    if not complete(session, so, Actor.buyer(buyer_id), clock.now()):
        raise _status_conflict()
    notify("SELLER", so.seller_id, "SHOP_ORDER_COMPLETED", {"shop_order_id": so.shop_order_id})
    return buyer_view(session, so)
