"""Scheduled jobs (APScheduler; Decisions 2026-12-15 M5a #48).

cancel_unpaid_orders: an ONLINE order whose CHARGE is not SUCCESS 30 minutes after placed_at has its
shop orders CANCELLED by SYSTEM and their reservations RELEASED, once (ERD §8). No start date: the first
run also sweeps orders placed before the job existed (#43). Each order is handled in its own transaction,
locking ORDERS → PAYMENT_TXN → SHOP_ORDER, and the CHARGE status is re-read after the lock. Only shop
orders still PLACED are cancelled; REJECTED ones are never overwritten.

complete_delivered_orders: a DELIVERED shop order becomes COMPLETED (by SYSTEM) 3 days after the
event_time of its DELIVERED milestone (§8; Decisions 2026-12-15 M5b #54). A PICKUP shop order has no shipment:
its 3 days run from the pickup confirmation (status_updated_at of DELIVERED).

cancel_pickup_no_shows: a PICKUP shop order still ACCEPTED 3 days after acceptance (status_updated_at) is CANCELLED by
SYSTEM, its reservations released and a REFUND opened when it was paid online (merge/integration C.12).

expire_documents (daily): a VALID document past its expiry_date becomes EXPIRED; when that leaves a mandatory seller
document uncovered, an ACTIVE seller becomes TEMP_SUSPENDED with an AUTO_SUSPEND decision (UC18, M7)."""

import logging
from datetime import timedelta

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy import exists, select

from app.core import clock
from app.core.db import new_session
from app.models import Document, Order, PaymentTxn, Shipment, ShipmentEvent, ShopOrder
from app.models.enums import (
    CancelledBy,
    CheckStatus,
    FulfillmentType,
    Milestone,
    PaymentMethod,
    ResultStatus,
    ShopOrderStatus,
    TxnType,
)
from app.modules.orders import fulfilment, lifecycle
from app.modules.payments.service import PAYMENT_WINDOW, UNPAID_REASON
from app.modules.selling import service as selling
from app.shared.audit import Actor

logger = logging.getLogger(__name__)


def _due_orders(now) -> list[int]:
    s = new_session()
    try:
        paid = exists().where(PaymentTxn.order_id == Order.order_id, PaymentTxn.txn_type == TxnType.CHARGE.value,
                              PaymentTxn.result_status == ResultStatus.SUCCESS.value)
        open_shop_order = exists().where(ShopOrder.order_id == Order.order_id, ShopOrder.status == ShopOrderStatus.PLACED.value)
        return list(s.scalars(select(Order.order_id).where(
            Order.payment_method == PaymentMethod.ONLINE.value, Order.placed_at <= now - PAYMENT_WINDOW,
            open_shop_order, ~paid).order_by(Order.order_id)))
    finally:
        s.close()


def cancel_unpaid_orders() -> int:
    """Returns the number of orders cancelled in this run."""
    now = clock.now()
    cancelled = 0
    for order_id in _due_orders(now):
        s = new_session()
        try:
            order = lifecycle.lock_order(s, order_id)
            charges = lifecycle.lock_charges(s, order_id)
            if any(t.result_status == ResultStatus.SUCCESS.value for t in charges):
                s.rollback()
                continue  # paid meanwhile
            if any(t.result_status == ResultStatus.NEEDS_CHECK.value for t in charges):
                logger.warning("order %s has a NEEDS_CHECK charge; cancelling it anyway (reconciliation: M6)", order_id)
            changed = [lifecycle.cancel_shop_order(s, so, CancelledBy.SYSTEM.value, UNPAID_REASON, Actor.system(), now,
                                                   order.buyer_id)
                       for so in lifecycle.lock_shop_orders(s, order_id) if so.status == ShopOrderStatus.PLACED.value]
            s.commit()
            cancelled += any(changed)
        except Exception:
            s.rollback()
            logger.exception("cancel job failed for order %s", order_id)
        finally:
            s.close()
    if cancelled:
        logger.info("cancel job: %s unpaid ONLINE order(s) cancelled", cancelled)
    return cancelled


def _delivered_due(now) -> list[tuple[int, int]]:
    s = new_session()
    try:
        cutoff = now - timedelta(days=fulfilment.COMPLETE_AFTER_DAYS)
        return list(s.execute(
            select(ShopOrder.order_id, ShopOrder.shop_order_id).join(Shipment, Shipment.shop_order_id == ShopOrder.shop_order_id)
            .join(ShipmentEvent, ShipmentEvent.shipment_id == Shipment.shipment_id)
            .where(ShopOrder.status == ShopOrderStatus.DELIVERED.value, ShipmentEvent.milestone == Milestone.DELIVERED.value,
                   ShipmentEvent.event_time <= cutoff)
            .distinct().order_by(ShopOrder.shop_order_id)).tuples()) + list(s.execute(
            select(ShopOrder.order_id, ShopOrder.shop_order_id).join(Order, Order.order_id == ShopOrder.order_id)
            .where(Order.fulfillment_type == FulfillmentType.PICKUP.value, ShopOrder.status == ShopOrderStatus.DELIVERED.value,
                   ShopOrder.status_updated_at <= cutoff)
            .order_by(ShopOrder.shop_order_id)).tuples())
    finally:
        s.close()


def complete_delivered_orders() -> int:
    """Returns the number of shop orders completed in this run."""
    now = clock.now()
    done = 0
    for order_id, shop_order_id in _delivered_due(now):
        s = new_session()
        try:
            lifecycle.lock_order(s, order_id)
            lifecycle.lock_charges(s, order_id)
            so = lifecycle.lock_shop_order(s, shop_order_id)
            done += fulfilment.complete(s, so, Actor.system(), now)  # re-checks DELIVERED after the lock
            s.commit()
        except Exception:
            s.rollback()
            logger.exception("completion job failed for shop order %s", shop_order_id)
        finally:
            s.close()
    if done:
        logger.info("completion job: %s shop order(s) completed", done)
    return done


def _pickup_no_shows(now) -> list[tuple[int, int]]:
    s = new_session()
    try:
        cutoff = now - timedelta(days=fulfilment.PICKUP_WAIT_DAYS)
        return list(s.execute(
            select(ShopOrder.order_id, ShopOrder.shop_order_id).join(Order, Order.order_id == ShopOrder.order_id)
            .where(Order.fulfillment_type == FulfillmentType.PICKUP.value, ShopOrder.status == ShopOrderStatus.ACCEPTED.value,
                   ShopOrder.status_updated_at <= cutoff)
            .order_by(ShopOrder.shop_order_id)).tuples())
    finally:
        s.close()


def cancel_pickup_no_shows() -> int:
    """Returns the number of PICKUP shop orders cancelled in this run. Locks ORDERS → PAYMENT_TXN → SHOP_ORDER."""
    now = clock.now()
    done = 0
    for order_id, shop_order_id in _pickup_no_shows(now):
        s = new_session()
        try:
            order = lifecycle.lock_order(s, order_id)
            charges = lifecycle.lock_charges(s, order_id)
            so = lifecycle.lock_shop_order(s, shop_order_id)
            done += fulfilment.cancel_pickup_no_show(s, order, charges, so, now)
            s.commit()
        except Exception:
            s.rollback()
            logger.exception("pickup no-show job failed for shop order %s", shop_order_id)
        finally:
            s.close()
    if done:
        logger.info("pickup job: %s uncollected PICKUP shop order(s) cancelled", done)
    return done


def _sellers_with_expired_documents(today) -> list[int]:
    s = new_session()
    try:
        return list(s.scalars(select(Document.seller_id).where(
            Document.check_status == CheckStatus.VALID.value, Document.expiry_date < today).distinct().order_by(Document.seller_id)))
    finally:
        s.close()


def expire_documents() -> int:
    """Returns the number of documents marked EXPIRED in this run. Idempotent (UC18; Decisions 2026-12-15 M7 #78–#79)."""
    today, now = clock.today(), clock.now()
    expired = 0
    for seller_id in _sellers_with_expired_documents(today):
        s = new_session()
        try:
            expired += selling.expire_documents_of(s, seller_id, today, now)
            s.commit()
        except Exception:
            s.rollback()
            logger.exception("document expiry job failed for seller %s", seller_id)
        finally:
            s.close()
    if expired:
        logger.info("document job: %s document(s) expired", expired)
    return expired


def build_scheduler() -> BackgroundScheduler:
    scheduler = BackgroundScheduler(timezone=clock.vn_tz())
    scheduler.add_job(cancel_unpaid_orders, "interval", minutes=1, id="cancel_unpaid_orders",
                      max_instances=1, coalesce=True)
    scheduler.add_job(complete_delivered_orders, "interval", minutes=10, id="complete_delivered_orders",
                      max_instances=1, coalesce=True)
    scheduler.add_job(cancel_pickup_no_shows, "interval", minutes=10, id="cancel_pickup_no_shows",
                      max_instances=1, coalesce=True)
    scheduler.add_job(expire_documents, "cron", hour=0, minute=5, id="expire_documents", max_instances=1, coalesce=True)
    return scheduler


def run_all_once() -> dict[str, int]:
    return {"cancel_unpaid_orders": cancel_unpaid_orders(), "complete_delivered_orders": complete_delivered_orders(),
            "cancel_pickup_no_shows": cancel_pickup_no_shows(), "expire_documents": expire_documents()}
