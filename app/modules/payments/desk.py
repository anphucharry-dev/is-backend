"""UC15 · the page that settles NEEDS_CHECK transactions: what the gateway said, and what each answer will do. Nothing here
writes; the rules are those service.reconcile() carries out."""

import json
from collections import defaultdict
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import clock
from app.models import AuditLog, Order, PaymentTxn, Refund, Seller, ShopOrder
from app.models.enums import ResultStatus, ShopOrderStatus, TxnType
from app.modules.orders import lifecycle
from app.modules.payments import schemas, service
from app.modules.refunds import service as refunds


def _grouped(rows, key) -> dict:
    out = defaultdict(list)
    for row in rows:
        out[key(row)].append(row)
    return out


def _story(logs: list[AuditLog]) -> tuple[list[str], int | None, bool]:
    """(every cause since staff last settled it, the amount the gateway reported, whether it counted as paid before)."""
    causes, reported, paid = {}, None, False
    for log in logs:
        if log.action == "NEEDS_CHECK":
            cause, amount = lifecycle.check_cause(log.reason)
            causes[cause] = True  # each once, in the order they came
            reported = amount if amount is not None else reported
        elif log.action == "RECONCILE":
            causes, reported = {}, None
            paid = json.loads(log.new_value)["result_status"] == ResultStatus.SUCCESS.value
        else:
            paid = log.action == ResultStatus.SUCCESS.value
    return list(causes), reported, paid


def _if_confirmed(order: Order, shop_orders: list[ShopOrder], covered: set[int], has_refund: set[int], blocked: bool,
                  arrived: datetime) -> schemas.IfConfirmedOut:
    if blocked:
        return schemas.IfConfirmedOut(outcome="BLOCKED_ALREADY_PAID")
    plan = service.plan_charge(order, shop_orders, covered, has_refund, arrived)
    closed = any(so.status in lifecycle.CLOSED and so.shop_order_id in covered for so in shop_orders)
    outcome = "LATE" if plan.late else "ALREADY_CLOSED" if not plan.kept else "MIXED" if closed else "ORDER_PAID"
    return schemas.IfConfirmedOut(outcome=outcome, orders_kept=len(plan.kept), orders_cancelled=len(plan.cancelled),
                                  refunds_opened=len(plan.refunded))


def _if_failed(order: Order, shop_orders: list[ShopOrder], others: list[PaymentTxn], blocked: bool, was_paid: bool, now: datetime) -> str:
    """The first that fits. Only PLACED shop orders are cancelled by the job; an open charge stops create_charge()."""
    if blocked:
        return "STAYS_PAID"
    if was_paid:
        return "BECOMES_UNPAID"
    if all(so.status != ShopOrderStatus.PLACED.value for so in shop_orders):
        return "NOTHING_LEFT"
    if any(t.result_status == ResultStatus.NEEDS_CHECK.value for t in others):
        return "OTHER_CHARGE_OPEN"  # the job waits for that one, also after the 30 minutes
    if not service.window_open(order, now):
        return "UNPAID_WILL_CANCEL"
    return "OTHER_CHARGE_OPEN" if any(t.result_status in service.LIVE for t in others) else "CAN_PAY_AGAIN"


def board(session: Session, page: int, page_size: int) -> schemas.PaymentBoard:
    """The oldest first."""
    waiting, now = PaymentTxn.result_status == ResultStatus.NEEDS_CHECK.value, clock.now()
    txns = list(session.scalars(select(PaymentTxn).where(waiting).order_by(PaymentTxn.txn_id).limit(page_size).offset((page - 1) * page_size)))
    order_ids, is_charge = {t.order_id for t in txns}, PaymentTxn.txn_type == TxnType.CHARGE.value
    orders = {o.order_id: o for o in session.scalars(select(Order).where(Order.order_id.in_(order_ids)))}
    charges = _grouped(session.scalars(select(PaymentTxn).where(PaymentTxn.order_id.in_(order_ids), is_charge)), lambda t: t.order_id)
    sold = list(session.execute(select(ShopOrder, Seller.shop_name).join(Seller, Seller.seller_id == ShopOrder.seller_id)
                                .where(ShopOrder.order_id.in_(order_ids)).order_by(ShopOrder.shop_order_id)))
    shop_orders, shop_of = _grouped((so for so, _ in sold), lambda so: so.order_id), {so.shop_order_id: shop for so, shop in sold}
    has_refund = set(session.scalars(select(Refund.shop_order_id).where(Refund.shop_order_id.in_(shop_of))))
    paid_out = {r.refund_id: r for r in session.scalars(select(Refund).where(Refund.refund_id.in_({t.refund_id for t in txns if t.refund_id})))}
    tries = dict(session.execute(select(PaymentTxn.refund_id, func.count()).where(PaymentTxn.refund_id.in_(paid_out)).group_by(PaymentTxn.refund_id)).all())
    covered = lifecycle.covered_by_charges(session, {t.txn_id: [so.shop_order_id for so in shop_orders[t.order_id]]
                                                     for t in txns if t.txn_type == TxnType.CHARGE.value})
    logs = _grouped(session.scalars(select(AuditLog).where(
        AuditLog.entity_name == "PAYMENT_TXN", AuditLog.entity_id.in_([str(t.txn_id) for t in txns]),
        AuditLog.action.in_(("NEEDS_CHECK", "RECONCILE", "SUCCESS", "FAILED"))).order_by(AuditLog.log_id)), lambda log: int(log.entity_id))

    def item(t: PaymentTxn) -> schemas.PaymentBoardItem:
        causes, reported, was_paid = _story(logs[t.txn_id])
        refund = paid_out.get(t.refund_id)
        if refund is not None:
            moves, about = refunds.payout_moves(refund.status), {refund.shop_order_id}
            yes = schemas.IfConfirmedOut(outcome="REFUND_COMPLETED" if moves else "REFUND_UNCHANGED")
            no = "REFUND_FAILED" if moves else "REFUND_UNCHANGED"
        else:
            order, parts, about = orders[t.order_id], shop_orders[t.order_id], covered[t.txn_id]
            blocked = service.paid_by_another(charges[t.order_id], t)
            yes = _if_confirmed(order, parts, about, has_refund, blocked, service.arrival(session, t, now))
            others = [c for c in charges[t.order_id] if c.txn_id != t.txn_id]
            no = _if_failed(order, parts, others, blocked, was_paid, now)
        return schemas.PaymentBoardItem(
            txn_id=t.txn_id, txn_type=t.txn_type, order_id=t.order_id, refund_id=t.refund_id, refund_status=refund.status if refund else None,
            shop_names=[shop for i, shop in shop_of.items() if i in about], amount=int(t.amount),
            reported_amount=reported, request_ref=t.request_ref, gateway_ref=t.gateway_ref, causes=causes,
            requested_at=t.requested_at, confirmed_at=t.confirmed_at, is_simulated=t.is_simulated, if_confirmed=yes,
            if_failed=schemas.IfFailedOut(outcome=no), other_payouts=tries[t.refund_id] - 1 if refund else 0)

    return schemas.PaymentBoard(items=[item(t) for t in txns], page=page, page_size=page_size,
                                total=session.scalar(select(func.count()).select_from(PaymentTxn).where(waiting)))
