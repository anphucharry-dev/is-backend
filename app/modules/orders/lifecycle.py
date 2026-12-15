"""Shop order state changes shared by payments (M5a), the jobs and M5b. Callers hold the locks in the
fixed order ORDERS → PAYMENT_TXN → SHOP_ORDER (Decisions 2026-12-15 M5a)."""

from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import AuditLog, Order, OrderLine, PaymentTxn, Refund, Shipment, ShopOrder, StockReservation
from app.models.enums import RefundStatus, ReservationStatus, ResultStatus, ShopOrderStatus, TxnType
from app.shared.audit import Actor, record
from app.shared.notify import notify


def lock_order(session: Session, order_id: int) -> Order | None:
    return session.scalars(select(Order).where(Order.order_id == order_id).with_for_update()
                           .execution_options(populate_existing=True)).first()


def lock_charges(session: Session, order_id: int) -> list[PaymentTxn]:
    return list(session.scalars(
        select(PaymentTxn).where(PaymentTxn.order_id == order_id, PaymentTxn.txn_type == TxnType.CHARGE.value)
        .order_by(PaymentTxn.txn_id).with_for_update().execution_options(populate_existing=True)))


def lock_txns(session: Session, order_id: int) -> list[PaymentTxn]:
    """Every PAYMENT_TXN of the order (charges and refund payouts) in one fixed order, for refund writes."""
    return list(session.scalars(select(PaymentTxn).where(PaymentTxn.order_id == order_id).order_by(PaymentTxn.txn_id)
                                .with_for_update().execution_options(populate_existing=True)))


def lock_shop_orders(session: Session, order_id: int) -> list[ShopOrder]:
    return list(session.scalars(
        select(ShopOrder).where(ShopOrder.order_id == order_id).order_by(ShopOrder.shop_order_id)
        .with_for_update().execution_options(populate_existing=True)))


def lock_shop_order(session: Session, shop_order_id: int) -> ShopOrder | None:
    return session.scalars(select(ShopOrder).where(ShopOrder.shop_order_id == shop_order_id).with_for_update()
                           .execution_options(populate_existing=True)).first()


def lock_shipments(session: Session, shop_order_id: int) -> list[Shipment]:
    return list(session.scalars(select(Shipment).where(Shipment.shop_order_id == shop_order_id)
                                .order_by(Shipment.shipment_id).with_for_update().execution_options(populate_existing=True)))


CLOSED = {ShopOrderStatus.CANCELLED.value, ShopOrderStatus.REJECTED.value}


def included_in_charge(session: Session, txn: PaymentTxn, shop_orders: list[ShopOrder]) -> list[ShopOrder]:
    """Shop orders the CHARGE paid for: all but those already CANCELLED or REJECTED when it was requested.
    DATETIME has one-second precision, so the order of events is read from AUDIT_LOG.log_id."""
    created = session.scalar(select(AuditLog.log_id).where(
        AuditLog.entity_name == "PAYMENT_TXN", AuditLog.entity_id == str(txn.txn_id), AuditLog.action == "CREATE"))
    closed_before = set()
    if created is not None:
        closed_before = {int(e) for e in session.scalars(select(AuditLog.entity_id).where(
            AuditLog.entity_name == "SHOP_ORDER", AuditLog.action.in_(("CANCEL", "REJECT")), AuditLog.log_id < created,
            AuditLog.entity_id.in_([str(so.shop_order_id) for so in shop_orders])))}
    return [so for so in shop_orders if so.shop_order_id not in closed_before]


def needs_check(session: Session, txn: PaymentTxn, why: str) -> None:
    """A gateway answer that does not add up: kept for staff to settle (#49, reconciliation)."""
    import logging

    txn.result_status = ResultStatus.NEEDS_CHECK.value
    session.flush()
    logging.getLogger(__name__).warning("payment %s NEEDS_CHECK: %s", txn.request_ref, why)
    record(session, Actor.system(), "PAYMENT_TXN", txn.txn_id, "NEEDS_CHECK", reason=why)


def open_refund(session: Session, order: Order, so: ShopOrder, reason: str, now: datetime) -> bool:
    """One REFUND (lines + quote fee, UNDER_REVIEW) per shop order; a second call does nothing."""
    from app.modules.orders import service as orders  # service imports this module

    if session.scalar(select(Refund.refund_id).where(Refund.shop_order_id == so.shop_order_id)) is not None:
        return False
    fields = orders._shop_order_fields(session, so)
    refund = Refund(shop_order_id=so.shop_order_id, amount=fields["goods_total"] + fields["delivery_fee"], reason=reason,
                    status=RefundStatus.UNDER_REVIEW.value, opened_at=now)
    session.add(refund)
    session.flush()
    record(session, Actor.system(), "REFUND", refund.refund_id, "OPEN", new={"amount": int(refund.amount)}, reason=reason)
    notify("BUYER", order.buyer_id, "REFUND_OPENED", {"refund_id": refund.refund_id, "shop_order_id": so.shop_order_id})
    return True


def refund_if_paid(session: Session, order: Order, charges: list[PaymentTxn], so: ShopOrder, reason: str,
                   now: datetime) -> bool:
    """A paid ONLINE shop order that is closed (cancelled, rejected, failed delivery) gets its REFUND."""
    paid = next((t for t in charges if t.result_status == ResultStatus.SUCCESS.value), None)
    if paid is None or so not in included_in_charge(session, paid, [so]):
        return False
    return open_refund(session, order, so, reason, now)


def release_reservations(session: Session, shop_order_id: int, now: datetime) -> None:
    """RESERVED → RELEASED, once: rows already RELEASED or FULFILLED are not touched (§8)."""
    lines = select(OrderLine.line_id).where(OrderLine.shop_order_id == shop_order_id).scalar_subquery()
    session.execute(update(StockReservation)
                    .where(StockReservation.line_id.in_(lines), StockReservation.status == ReservationStatus.RESERVED.value)
                    .values(status=ReservationStatus.RELEASED.value, closed_at=now))


def cancel_shop_order(session: Session, shop_order: ShopOrder, cancelled_by: str, reason: str, actor: Actor,
                      now: datetime, buyer_id: int | None = None) -> bool:
    """Cancel once: sets cancelled_by and cancel_reason, releases the reservations, audits. Returns
    False when the shop order was already CANCELLED or REJECTED."""
    if shop_order.status in CLOSED:
        return False
    old = shop_order.status
    shop_order.status = ShopOrderStatus.CANCELLED.value
    shop_order.cancelled_by, shop_order.cancel_reason, shop_order.status_updated_at = cancelled_by, reason, now
    release_reservations(session, shop_order.shop_order_id, now)
    session.flush()
    record(session, actor, "SHOP_ORDER", shop_order.shop_order_id, "CANCEL", old={"status": old},
           new={"status": shop_order.status, "cancelled_by": cancelled_by}, reason=reason)
    notify("SELLER", shop_order.seller_id, "SHOP_ORDER_CANCELLED", {"shop_order_id": shop_order.shop_order_id})
    if buyer_id is not None:
        notify("BUYER", buyer_id, "SHOP_ORDER_CANCELLED", {"shop_order_id": shop_order.shop_order_id})
    return True
