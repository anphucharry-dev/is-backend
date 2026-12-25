"""UC06 · Pay online (ERD §8; Decisions 2026-12-15 M5a).

Locks always in the order ORDERS → PAYMENT_TXN → SHOP_ORDER. The callback checks the 30-minute deadline
itself: a SUCCESS at or after placed_at + 30 min is a late payment (shop orders cancelled by SYSTEM if
still open), whether or not the cancel job has run. After a SUCCESS, every shop order included in the
charge that is CANCELLED or REJECTED gets one REFUND in UNDER_REVIEW (Decisions 2026-12-15 M5b)."""

import json
import logging
import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.errors import Conflict, Invalid, NotFound, Unauthorized
from app.integrations import payment
from app.models import AuditLog, Order, PaymentTxn, Refund, ShopOrder
from app.models.enums import (
    CancelledBy,
    PaymentMethod,
    ResultStatus,
    SendStatus,
    TxnType,
)
from app.modules.orders import lifecycle
from app.modules.orders import service as orders
from app.modules.payments import schemas
from app.modules.refunds import service as refunds
from app.shared.audit import Actor, record
from app.shared.notify import notify

logger = logging.getLogger(__name__)
PAYMENT_WINDOW = orders.PAYMENT_WINDOW
LIVE = {ResultStatus.PENDING.value, ResultStatus.SUCCESS.value, ResultStatus.NEEDS_CHECK.value}
UNPAID_REASON = "Không thanh toán thành công trong 30 phút sau khi đặt"
LATE_REFUND_REASON = "Thanh toán đến sau khi đơn đã hủy"


def window_open(order: Order, at: datetime) -> bool:
    return at < order.placed_at + PAYMENT_WINDOW


def paid_by_another(charges: list[PaymentTxn], txn: PaymentTxn) -> bool:
    return any(t.result_status == ResultStatus.SUCCESS.value for t in charges if t.txn_id != txn.txn_id)


def arrival(session: Session, txn: PaymentTxn, now: datetime) -> datetime:
    """When the gateway's answer came, however late staff settle it. Rows from before 2026-12-25 have no time for a reused
    gateway_ref: then it is the moment the answer was set aside for a check."""
    return txn.confirmed_at or session.scalar(select(func.min(AuditLog.logged_at)).where(
        AuditLog.entity_name == "PAYMENT_TXN", AuditLog.entity_id == str(txn.txn_id), AuditLog.action == "NEEDS_CHECK")) or now


@dataclass(frozen=True)
class ChargePlan:
    """What a successful CHARGE does to the shop orders of its order."""
    late: bool
    kept: list[ShopOrder]
    cancelled: list[ShopOrder]
    refunded: list[ShopOrder]


def plan_charge(order: Order, shop_orders: list[ShopOrder], covered: set[int], has_refund: set[int], arrived: datetime) -> ChargePlan:
    """Decides, changes nothing: apply_charge_success() carries it out and the reconciliation page announces it.
    `covered`: the shop orders the charge paid for; `has_refund`: those with a refund already."""
    late = not window_open(order, arrived)
    live = [so for so in shop_orders if so.status not in lifecycle.CLOSED]
    kept, cancelled = ([], live) if late else (live, [])
    # Every shop order the charge paid for that is now CANCELLED or REJECTED gets one REFUND (#47, M5b).
    return ChargePlan(late, kept, cancelled, [so for so in shop_orders if so not in kept and so.shop_order_id in covered
                                              and so.shop_order_id not in has_refund])


def create_charge(session: Session, buyer_id: int, order_id: int) -> schemas.PaymentOut:
    order = lifecycle.lock_order(session, order_id)
    if order is None or order.buyer_id != buyer_id:
        raise NotFound("ORDER_NOT_FOUND", "Không tìm thấy đơn hàng.")
    if order.payment_method != PaymentMethod.ONLINE.value:
        raise Conflict("NOT_ONLINE_ORDER", "Đơn này thanh toán khi nhận hàng (COD), không thanh toán online.")
    charges = lifecycle.lock_charges(session, order_id)
    if any(t.result_status in LIVE for t in charges):
        raise Conflict("PAYMENT_EXISTS", "Đơn đã có một giao dịch thanh toán đang xử lý hoặc đã thành công.")
    shop_orders = lifecycle.lock_shop_orders(session, order_id)
    now = clock.now()
    if not window_open(order, now):
        raise Conflict("PAYMENT_WINDOW_CLOSED", "Đã quá 30 phút kể từ lúc đặt hoặc đơn đã hủy, không thanh toán được nữa.")
    live = [so for so in shop_orders if so.status not in lifecycle.CLOSED]
    if not live:
        raise Conflict("NOTHING_TO_PAY", "Mọi đơn của shop trong đơn hàng này đã hủy hoặc bị từ chối, không còn gì để thanh toán.")
    amount = 0  # multi-shop money: lines + fee of the shop orders still open (Decisions 2026-12-15 M5b)
    for so in live:
        fields = orders._shop_order_fields(session, so)
        amount += fields["goods_total"] + fields["delivery_fee"]
    txn = PaymentTxn(order_id=order_id, txn_type=TxnType.CHARGE.value, request_ref=uuid.uuid4().hex, amount=amount,
                     send_status=SendStatus.NOT_SENT.value, result_status=ResultStatus.PENDING.value, is_simulated=True,
                     requested_at=now)
    session.add(txn)
    session.flush()  # request_ref is saved before the gateway is asked (§8)
    page = None
    try:
        page = payment.get_gateway().create_payment(txn.request_ref, txn.amount).reference
        txn.send_status = SendStatus.SENT.value
    except Exception:  # noqa: BLE001 - any gateway problem leaves a SEND_FAILED charge the buyer may retry
        logger.exception("payment request %s could not be sent", txn.request_ref)
        txn.send_status, txn.result_status = SendStatus.SEND_FAILED.value, ResultStatus.FAILED.value
    session.flush()
    record(session, Actor.buyer(buyer_id), "PAYMENT_TXN", txn.txn_id, "CREATE",
           new={"order_id": order_id, "amount": amount, "send_status": txn.send_status})
    return orders.payment_out(txn, page)


def parse_callback(raw: bytes, signature: str | None) -> schemas.CallbackIn:
    if not payment.verify(raw, signature):
        raise Unauthorized("INVALID_SIGNATURE", "Chữ ký của cổng thanh toán không hợp lệ.")
    try:
        return schemas.CallbackIn.model_validate(json.loads(raw))
    except ValueError as exc:  # json.JSONDecodeError and pydantic.ValidationError are ValueErrors
        raise Invalid("VALIDATION_ERROR", "Dữ liệu chưa hợp lệ, vui lòng sửa các trường được nêu.",
                      details=[{"field": "body", "message": str(exc)[:300]}]) from None


_needs_check = lifecycle.needs_check


def apply_charge_success(session: Session, order: Order, charges: list[PaymentTxn], shop_orders: list[ShopOrder],
                         txn: PaymentTxn, arrived: datetime, now: datetime) -> None:
    """The SUCCESS branch of a CHARGE answer, shared by the gateway callback and by staff reconciliation (#62):
    the deadline is judged by when the money arrived, and a payment after cancellation opens its refunds."""
    txn.result_status = ResultStatus.SUCCESS.value
    session.flush()
    record(session, Actor.system(), "PAYMENT_TXN", txn.txn_id, "SUCCESS", new={"gateway_ref": txn.gateway_ref})
    ids = [so.shop_order_id for so in shop_orders]
    plan = plan_charge(order, shop_orders, lifecycle.covered_by_charges(session, {txn.txn_id: ids})[txn.txn_id],
                       set(session.scalars(select(Refund.shop_order_id).where(Refund.shop_order_id.in_(ids)))), arrived)
    for so in plan.cancelled:
        lifecycle.cancel_shop_order(session, so, CancelledBy.SYSTEM.value, UNPAID_REASON, Actor.system(), now, order.buyer_id)
    for so in plan.kept:
        notify("SELLER", so.seller_id, "SHOP_ORDER_PAID", {"shop_order_id": so.shop_order_id})
    for so in plan.refunded:
        lifecycle.open_refund(session, order, so, LATE_REFUND_REASON, now)


def handle_callback(session: Session, data: schemas.CallbackIn) -> schemas.PaymentOut:
    found = session.scalars(select(PaymentTxn).where(PaymentTxn.request_ref == data.request_ref)).first()
    if found is None:
        raise NotFound("PAYMENT_NOT_FOUND", "Không tìm thấy giao dịch thanh toán.")
    if found.txn_type == TxnType.REFUND.value:
        return refunds.handle_payout_callback(session, found, data)
    order = lifecycle.lock_order(session, found.order_id)                          # 1. ORDERS
    charges = lifecycle.lock_charges(session, order.order_id)                       # 2. PAYMENT_TXN
    shop_orders = lifecycle.lock_shop_orders(session, order.order_id)               # 3. SHOP_ORDER
    txn = next(t for t in charges if t.txn_id == found.txn_id)
    now = clock.now()

    if txn.gateway_ref is not None:
        if txn.gateway_ref != data.gateway_ref:
            _needs_check(session, txn, lifecycle.SECOND_ANSWER)
        return orders.payment_out(txn)  # the same answer again is recorded once
    if session.scalars(select(PaymentTxn.txn_id).where(PaymentTxn.gateway_ref == data.gateway_ref)).first() is not None:
        txn.confirmed_at = txn.confirmed_at or now  # the reference is not kept, the time of the answer is
        _needs_check(session, txn, lifecycle.REFERENCE_REUSED)
        return orders.payment_out(txn)
    txn.gateway_ref, txn.confirmed_at = data.gateway_ref, now
    if data.amount != int(txn.amount):
        _needs_check(session, txn, lifecycle.amount_differs(data.amount, int(txn.amount)))
        return orders.payment_out(txn)
    if data.result == ResultStatus.FAILED.value:
        txn.result_status = ResultStatus.FAILED.value
        session.flush()
        record(session, Actor.system(), "PAYMENT_TXN", txn.txn_id, "FAILED")
        return orders.payment_out(txn)
    if paid_by_another(charges, txn):
        _needs_check(session, txn, lifecycle.ALREADY_PAID)
        return orders.payment_out(txn)

    apply_charge_success(session, order, charges, shop_orders, txn, now, now)
    return orders.payment_out(txn)


# --- reconciliation of NEEDS_CHECK transactions (#49; permission PAYMENT_RECONCILE, open-issues #75) ----

def _staff_payment(txn: PaymentTxn) -> schemas.StaffPaymentOut:
    return schemas.StaffPaymentOut(**orders.payment_out(txn).model_dump(), txn_type=txn.txn_type, order_id=txn.order_id,
                                   refund_id=txn.refund_id, gateway_ref=txn.gateway_ref)


def list_for_staff(session: Session, result_status: str) -> list[schemas.StaffPaymentOut]:
    return [_staff_payment(t) for t in session.scalars(
        select(PaymentTxn).where(PaymentTxn.result_status == result_status).order_by(PaymentTxn.txn_id))]


def reconcile(session: Session, staff_id: int, txn_id: int, decision: str, note: str) -> schemas.StaffPaymentOut:
    found = session.get(PaymentTxn, txn_id)
    if found is None:
        raise NotFound("PAYMENT_NOT_FOUND", "Không tìm thấy giao dịch thanh toán.")
    order = lifecycle.lock_order(session, found.order_id)                           # 1. ORDERS
    txns = lifecycle.lock_txns(session, order.order_id)                              # 2. PAYMENT_TXN
    txn = next(t for t in txns if t.txn_id == txn_id)
    if txn.result_status != ResultStatus.NEEDS_CHECK.value:
        raise Conflict("PAYMENT_NOT_RECONCILABLE", "Giao dịch này không ở trạng thái cần kiểm tra.",
                       {"result_status": txn.result_status})
    now = clock.now()
    arrived = arrival(session, txn, now)
    success = decision == "CONFIRM_SUCCESS"
    if txn.txn_type == TxnType.CHARGE.value:
        charges = [t for t in txns if t.txn_type == TxnType.CHARGE.value]
        shop_orders = lifecycle.lock_shop_orders(session, order.order_id)           # 3. SHOP_ORDER
        if success and paid_by_another(charges, txn):
            raise Conflict("DUPLICATE_PAYMENT", "Đơn đã có một khoản thanh toán thành công khác; chỉ đánh dấu thất bại "
                           "và hoàn tiền ở cổng thanh toán.")
        if success:
            apply_charge_success(session, order, charges, shop_orders, txn, arrived, now)
        else:
            txn.result_status = ResultStatus.FAILED.value
    else:
        refunds.settle_reconciled_payout(session, txn, success, order.buyer_id)
    txn.confirmed_at = arrived
    session.flush()
    record(session, Actor.staff(staff_id), "PAYMENT_TXN", txn_id, "RECONCILE", old={"result_status": ResultStatus.NEEDS_CHECK.value},
           new={"decision": decision, "result_status": txn.result_status}, reason=note)
    return _staff_payment(txn)


def demo_refund_result(session: Session, txn_id: int, result: str) -> schemas.PaymentOut:
    """DEMO: the simulated gateway answers a refund payout with a signed callback (same path as a real one)."""
    txn = session.get(PaymentTxn, txn_id)
    if txn is None or txn.txn_type != TxnType.REFUND.value:
        raise NotFound("PAYMENT_NOT_FOUND", "Không tìm thấy giao dịch thanh toán.")
    return _press(session, txn, result)


def _press(session: Session, txn: PaymentTxn, result: str) -> schemas.PaymentOut:
    """A gateway answers a request once: a second press repeats the recorded answer instead of inventing another one."""
    lifecycle.lock_order(session, txn.order_id)  # a double click arrives as two requests at the same time
    session.refresh(txn)
    if txn.gateway_ref is not None:
        return orders.payment_out(txn)
    raw, signature = payment.SimulatedGateway.callback_body(txn.request_ref, txn.amount, result)
    return handle_callback(session, parse_callback(raw, signature))


def demo_result(session: Session, buyer_id: int, txn_id: int, result: str) -> schemas.PaymentOut:
    """Plays the buyer finishing payment on the simulated gateway: the gateway signs a callback with the
    amount stored in the database, and it goes through the same checks as a real callback."""
    txn = session.get(PaymentTxn, txn_id)
    if txn is None or session.get(Order, txn.order_id).buyer_id != buyer_id:
        raise NotFound("PAYMENT_NOT_FOUND", "Không tìm thấy giao dịch thanh toán.")
    return _press(session, txn, result)
