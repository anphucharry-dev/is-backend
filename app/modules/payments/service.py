"""UC06 · Pay online (ERD §8; Decisions 2026-12-15 M5a).

Locks always in the order ORDERS → PAYMENT_TXN → SHOP_ORDER. The callback checks the 30-minute deadline
itself: a SUCCESS at or after placed_at + 30 min is a late payment (shop orders cancelled by SYSTEM if
still open, one REFUND per shop order in UNDER_REVIEW), whether or not the cancel job has run."""

import json
import logging
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.errors import Conflict, Invalid, NotFound, Unauthorized
from app.integrations import payment
from app.models import Order, PaymentTxn, Refund, ShopOrder
from app.models.enums import (
    CancelledBy,
    PaymentMethod,
    RefundStatus,
    ResultStatus,
    SendStatus,
    ShopOrderStatus,
    TxnType,
)
from app.modules.orders import lifecycle
from app.modules.orders import service as orders
from app.modules.payments import schemas
from app.shared.audit import Actor, record
from app.shared.notify import notify

logger = logging.getLogger(__name__)
PAYMENT_WINDOW = orders.PAYMENT_WINDOW
LIVE = {ResultStatus.PENDING.value, ResultStatus.SUCCESS.value, ResultStatus.NEEDS_CHECK.value}
UNPAID_REASON = "Không thanh toán thành công trong 30 phút sau khi đặt"
LATE_REFUND_REASON = "Thanh toán đến sau khi đơn đã hủy"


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
    if now >= order.placed_at + PAYMENT_WINDOW or any(s.status != ShopOrderStatus.PLACED.value for s in shop_orders):
        raise Conflict("PAYMENT_WINDOW_CLOSED", "Đã quá 30 phút kể từ lúc đặt hoặc đơn đã hủy, không thanh toán được nữa.")
    amount = orders.order_out(session, order).grand_total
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


def _needs_check(session: Session, txn: PaymentTxn, why: str) -> None:
    txn.result_status = ResultStatus.NEEDS_CHECK.value
    session.flush()
    logger.warning("payment %s NEEDS_CHECK: %s", txn.request_ref, why)
    record(session, Actor.system(), "PAYMENT_TXN", txn.txn_id, "NEEDS_CHECK", reason=why)


def handle_callback(session: Session, data: schemas.CallbackIn) -> schemas.PaymentOut:
    found = session.scalars(select(PaymentTxn).where(PaymentTxn.request_ref == data.request_ref)).first()
    if found is None:
        raise NotFound("PAYMENT_NOT_FOUND", "Không tìm thấy giao dịch thanh toán.")
    order = lifecycle.lock_order(session, found.order_id)                          # 1. ORDERS
    charges = lifecycle.lock_charges(session, order.order_id)                       # 2. PAYMENT_TXN
    shop_orders = lifecycle.lock_shop_orders(session, order.order_id)               # 3. SHOP_ORDER
    txn = next(t for t in charges if t.txn_id == found.txn_id)
    now = clock.now()

    if txn.gateway_ref is not None:
        if txn.gateway_ref != data.gateway_ref:
            _needs_check(session, txn, "a second, different answer for the same request")
        return orders.payment_out(txn)  # the same answer again is recorded once
    if session.scalars(select(PaymentTxn.txn_id).where(PaymentTxn.gateway_ref == data.gateway_ref)).first() is not None:
        _needs_check(session, txn, "gateway_ref already used by another transaction")
        return orders.payment_out(txn)
    txn.gateway_ref, txn.confirmed_at = data.gateway_ref, now
    if data.amount != int(txn.amount):
        _needs_check(session, txn, f"amount {data.amount} differs from {int(txn.amount)}")
        return orders.payment_out(txn)
    if data.result == ResultStatus.FAILED.value:
        txn.result_status = ResultStatus.FAILED.value
        session.flush()
        record(session, Actor.system(), "PAYMENT_TXN", txn.txn_id, "FAILED")
        return orders.payment_out(txn)
    if any(t.result_status == ResultStatus.SUCCESS.value for t in charges if t.txn_id != txn.txn_id):
        _needs_check(session, txn, "the order is already paid")
        return orders.payment_out(txn)

    txn.result_status = ResultStatus.SUCCESS.value
    session.flush()
    record(session, Actor.system(), "PAYMENT_TXN", txn.txn_id, "SUCCESS", new={"gateway_ref": data.gateway_ref})
    late = now >= order.placed_at + PAYMENT_WINDOW or all(s.status == ShopOrderStatus.CANCELLED.value for s in shop_orders)
    if not late:
        for so in shop_orders:
            notify("SELLER", so.seller_id, "SHOP_ORDER_PAID", {"shop_order_id": so.shop_order_id})
        return orders.payment_out(txn)
    for so in shop_orders:
        lifecycle.cancel_shop_order(session, so, CancelledBy.SYSTEM.value, UNPAID_REASON, Actor.system(), now, order.buyer_id)
    for so in shop_orders:
        _open_late_refund(session, order, so, now)
    return orders.payment_out(txn)


def _open_late_refund(session: Session, order: Order, so: ShopOrder, now) -> None:
    """#47: lines + quote fee of this shop order, UNDER_REVIEW (decided in M6)."""
    fields = orders._shop_order_fields(session, so)
    refund = Refund(shop_order_id=so.shop_order_id, amount=fields["goods_total"] + fields["delivery_fee"],
                    reason=LATE_REFUND_REASON, status=RefundStatus.UNDER_REVIEW.value, opened_at=now)
    session.add(refund)
    session.flush()
    record(session, Actor.system(), "REFUND", refund.refund_id, "OPEN", new={"amount": int(refund.amount)},
           reason=LATE_REFUND_REASON)
    notify("BUYER", order.buyer_id, "REFUND_OPENED", {"refund_id": refund.refund_id, "shop_order_id": so.shop_order_id})


def demo_result(session: Session, buyer_id: int, txn_id: int, result: str) -> schemas.PaymentOut:
    """Plays the buyer finishing payment on the simulated gateway: the gateway signs a callback with the
    amount stored in the database, and it goes through the same checks as a real callback."""
    txn = session.get(PaymentTxn, txn_id)
    if txn is None or session.get(Order, txn.order_id).buyer_id != buyer_id:
        raise NotFound("PAYMENT_NOT_FOUND", "Không tìm thấy giao dịch thanh toán.")
    raw, signature = payment.SimulatedGateway.callback_body(txn.request_ref, txn.amount, result)
    return handle_callback(session, parse_callback(raw, signature))
