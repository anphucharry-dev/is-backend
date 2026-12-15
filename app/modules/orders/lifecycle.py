"""Shop order state changes shared by payments (M5a), the jobs and M5b. Callers hold the locks in the
fixed order ORDERS → PAYMENT_TXN → SHOP_ORDER (Decisions 2026-12-15 M5a)."""

from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import Order, OrderLine, PaymentTxn, ShopOrder, StockReservation
from app.models.enums import ReservationStatus, ShopOrderStatus, TxnType
from app.shared.audit import Actor, record
from app.shared.notify import notify


def lock_order(session: Session, order_id: int) -> Order | None:
    return session.scalars(select(Order).where(Order.order_id == order_id).with_for_update()
                           .execution_options(populate_existing=True)).first()


def lock_charges(session: Session, order_id: int) -> list[PaymentTxn]:
    return list(session.scalars(
        select(PaymentTxn).where(PaymentTxn.order_id == order_id, PaymentTxn.txn_type == TxnType.CHARGE.value)
        .order_by(PaymentTxn.txn_id).with_for_update().execution_options(populate_existing=True)))


def lock_shop_orders(session: Session, order_id: int) -> list[ShopOrder]:
    return list(session.scalars(
        select(ShopOrder).where(ShopOrder.order_id == order_id).order_by(ShopOrder.shop_order_id)
        .with_for_update().execution_options(populate_existing=True)))


def release_reservations(session: Session, shop_order_id: int, now: datetime) -> None:
    """RESERVED → RELEASED, once: rows already RELEASED or FULFILLED are not touched (§8)."""
    lines = select(OrderLine.line_id).where(OrderLine.shop_order_id == shop_order_id).scalar_subquery()
    session.execute(update(StockReservation)
                    .where(StockReservation.line_id.in_(lines), StockReservation.status == ReservationStatus.RESERVED.value)
                    .values(status=ReservationStatus.RELEASED.value, closed_at=now))


def cancel_shop_order(session: Session, shop_order: ShopOrder, cancelled_by: str, reason: str, actor: Actor,
                      now: datetime, buyer_id: int | None = None) -> bool:
    """Cancel once: sets cancelled_by and cancel_reason, releases the reservations, audits. Returns
    False when the shop order was already CANCELLED."""
    if shop_order.status == ShopOrderStatus.CANCELLED.value:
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
