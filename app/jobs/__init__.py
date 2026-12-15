"""Scheduled jobs (APScheduler; Decisions 2026-12-15 M5a #48).

cancel_unpaid_orders: an ONLINE order whose CHARGE is not SUCCESS 30 minutes after placed_at has its
shop orders CANCELLED by SYSTEM and their reservations RELEASED, once (ERD §8). No start date: the first
run also sweeps orders placed before the job existed (#43). Each order is handled in its own transaction,
locking ORDERS → PAYMENT_TXN → SHOP_ORDER, and the CHARGE status is re-read after the lock."""

import logging

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy import exists, select

from app.core import clock
from app.core.db import new_session
from app.models import Order, PaymentTxn, ShopOrder
from app.models.enums import CancelledBy, PaymentMethod, ResultStatus, ShopOrderStatus, TxnType
from app.modules.orders import lifecycle
from app.modules.payments.service import PAYMENT_WINDOW, UNPAID_REASON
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


def build_scheduler() -> BackgroundScheduler:
    scheduler = BackgroundScheduler(timezone=clock.vn_tz())
    scheduler.add_job(cancel_unpaid_orders, "interval", minutes=1, id="cancel_unpaid_orders",
                      max_instances=1, coalesce=True)
    return scheduler


def run_all_once() -> dict[str, int]:
    return {"cancel_unpaid_orders": cancel_unpaid_orders()}
