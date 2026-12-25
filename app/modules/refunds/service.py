"""UC15 · Refunds (ERD §8; Decisions 2026-12-15 M6b: #60 cap, #61 payout, #65 lock order, #67, #71, #72).

Every write locks ORDERS → PAYMENT_TXN (all of the order's) → SHOP_ORDER → REFUND (and COMPLAINT last when a
refund is opened from one). The cap "amount ≤ collected − already refunded" is checked under those locks, at
opening and again at retry. What was collected is computed, not stored: ONLINE counts when a SUCCESS charge
covered the shop order (AUDIT_LOG.log_id ordering, lifecycle.included_in_charge), COD once it is delivered."""

import logging
import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.errors import Conflict, Forbidden, NotFound
from app.integrations import payment
from app.models import (
    Complaint,
    DeliveryQuote,
    Order,
    OrderLine,
    PaymentTxn,
    Refund,
    ShopOrder,
)
from app.models.enums import (
    ComplaintStatus,
    PaymentMethod,
    RefundStatus,
    ResultStatus,
    SendStatus,
    ShopOrderStatus,
    TxnType,
)
from app.modules.orders import lifecycle
from app.modules.orders import service as orders
from app.modules.orders.schemas import PaymentOut
from app.modules.refunds import schemas
from app.shared.audit import Actor, record
from app.shared.notify import notify
from app.shared.permissions import permission_limit

logger = logging.getLogger(__name__)
R = RefundStatus
DECIDABLE = {R.UNDER_REVIEW.value, R.ESCALATED.value}
def decidable(limit) -> set[str]:
    """The refunds a holder of REFUND_APPROVE decides: an escalated one needs a holder without a limit."""
    return DECIDABLE if limit is None else {R.UNDER_REVIEW.value}


NOT_COUNTED = {R.REJECTED.value, R.FAILED.value}
OPEN_COMPLAINT = {ComplaintStatus.OPEN.value, ComplaintStatus.ESCALATED.value, ComplaintStatus.RESOLVED.value}


def _not_found() -> NotFound:
    return NotFound("REFUND_NOT_FOUND", "Không tìm thấy yêu cầu hoàn tiền.")


def _status_conflict(status: str) -> Conflict:
    return Conflict("REFUND_STATUS_CONFLICT", "Trạng thái hiện tại của yêu cầu hoàn tiền không cho phép thao tác này.",
                    {"status": status})


def _above_authority(limit) -> Forbidden:
    return Forbidden("PERMISSION_DENIED", "Khoản hoàn này vượt thẩm quyền của bạn; chỉ quản trị viên quyết định.",
                     {"permission": "REFUND_APPROVE", "max_amount": None if limit is None else int(limit)})


# --- what was collected, what is already committed ----------------------------------------------------------

def _value(session: Session, so: ShopOrder) -> int:
    lines = session.scalar(select(func.coalesce(func.sum(OrderLine.quantity * OrderLine.unit_price), 0))
                           .where(OrderLine.shop_order_id == so.shop_order_id))
    return int(lines) + int(session.get(DeliveryQuote, so.quote_id).fee)


def collected(session: Session, so: ShopOrder) -> int:
    order = session.get(Order, so.order_id)
    if order.payment_method == PaymentMethod.ONLINE.value:
        paid = session.scalars(select(PaymentTxn).where(
            PaymentTxn.order_id == order.order_id, PaymentTxn.txn_type == TxnType.CHARGE.value,
            PaymentTxn.result_status == ResultStatus.SUCCESS.value).order_by(PaymentTxn.txn_id)).first()
        if paid is None or so not in lifecycle.included_in_charge(session, paid, [so]):
            return 0
        return _value(session, so)
    if so.status in (ShopOrderStatus.DELIVERED.value, ShopOrderStatus.COMPLETED.value):
        return _value(session, so)
    return 0


def committed(session: Session, shop_order_id: int, exclude: int | None = None) -> int:
    stmt = select(func.coalesce(func.sum(Refund.amount), 0)).where(
        Refund.shop_order_id == shop_order_id, Refund.status.not_in(NOT_COUNTED))
    if exclude is not None:
        stmt = stmt.where(Refund.refund_id != exclude)
    return int(session.scalar(stmt))


def available(session: Session, so: ShopOrder, exclude: int | None = None) -> int:
    return collected(session, so) - committed(session, so.shop_order_id, exclude)


def _check_cap(session: Session, so: ShopOrder, amount: int, exclude: int | None = None) -> None:
    room = available(session, so, exclude)
    if amount > room:
        raise Conflict("REFUND_EXCEEDS_COLLECTED",
                       "Số tiền hoàn vượt quá số tiền đã thu của đơn shop này trừ các khoản đã hoàn.",
                       {"available": max(room, 0), "requested": amount})


# --- views --------------------------------------------------------------------------------------------------

def staff_out(session: Session, r: Refund) -> schemas.StaffRefundOut:
    so = session.get(ShopOrder, r.shop_order_id)
    txns = session.scalars(select(PaymentTxn).where(PaymentTxn.refund_id == r.refund_id).order_by(PaymentTxn.txn_id))
    base = orders.refund_out(r)
    return schemas.StaffRefundOut(**base.model_dump(), order_id=so.order_id, decided_by=r.decided_by,
                                  collected=collected(session, so), committed=committed(session, so.shop_order_id),
                                  payments=[orders.payment_out(t) for t in txns])


def list_for_staff(session: Session, status: str | None) -> list[schemas.StaffRefundOut]:
    stmt = select(Refund).order_by(Refund.refund_id)
    if status:
        stmt = stmt.where(Refund.status == status)
    return [staff_out(session, r) for r in session.scalars(stmt)]


def get_for_staff(session: Session, refund_id: int) -> schemas.StaffRefundOut:
    r = session.get(Refund, refund_id)
    if r is None:
        raise _not_found()
    return staff_out(session, r)


def _buyer_refunds(buyer_id: int):
    return (select(Refund).join(ShopOrder, ShopOrder.shop_order_id == Refund.shop_order_id)
            .join(Order, Order.order_id == ShopOrder.order_id).where(Order.buyer_id == buyer_id))


def list_for_buyer(session: Session, buyer_id: int) -> list[schemas.RefundOut]:
    return [orders.refund_out(r) for r in session.scalars(_buyer_refunds(buyer_id).order_by(Refund.refund_id))]


def get_for_buyer(session: Session, buyer_id: int, refund_id: int) -> schemas.RefundOut:
    r = session.scalars(_buyer_refunds(buyer_id).where(Refund.refund_id == refund_id)).first()
    if r is None:
        raise _not_found()
    return orders.refund_out(r)


# --- locking ------------------------------------------------------------------------------------------------

def _lock_refund(session: Session, refund_id: int) -> Refund:
    return session.scalars(select(Refund).where(Refund.refund_id == refund_id).with_for_update()
                           .execution_options(populate_existing=True)).first()


def _chain(session: Session, refund_id: int) -> tuple[Order, list[PaymentTxn], ShopOrder, Refund]:
    found = session.get(Refund, refund_id)
    if found is None:
        raise _not_found()
    order_id = session.get(ShopOrder, found.shop_order_id).order_id
    order = lifecycle.lock_order(session, order_id)                                  # 1. ORDERS
    txns = lifecycle.lock_txns(session, order_id)                                    # 2. PAYMENT_TXN
    so = lifecycle.lock_shop_order(session, found.shop_order_id)                     # 3. SHOP_ORDER
    return order, txns, so, _lock_refund(session, refund_id)                         # 4. REFUND


# --- opening ------------------------------------------------------------------------------------------------

def open_from_complaint(session: Session, staff_id: int, complaint_id: int, amount: int, reason: str) -> schemas.StaffRefundOut:
    found = session.get(Complaint, complaint_id)
    if found is None:
        raise NotFound("COMPLAINT_NOT_FOUND", "Không tìm thấy khiếu nại.")
    order_id = session.get(ShopOrder, found.shop_order_id).order_id
    lifecycle.lock_order(session, order_id)                                          # 1. ORDERS
    lifecycle.lock_txns(session, order_id)                                           # 2. PAYMENT_TXN
    so = lifecycle.lock_shop_order(session, found.shop_order_id)                     # 3. SHOP_ORDER
    c = session.scalars(select(Complaint).where(Complaint.complaint_id == complaint_id).with_for_update()
                        .execution_options(populate_existing=True)).first()         # 4. COMPLAINT
    if c.assigned_to != staff_id:
        raise Conflict("NOT_ASSIGNEE", "Chỉ nhân viên đang phụ trách khiếu nại này mới thao tác được.")
    if c.status not in OPEN_COMPLAINT:
        raise Conflict("COMPLAINT_STATUS_CONFLICT", "Trạng thái hiện tại của khiếu nại không cho phép thao tác này.",
                       {"status": c.status})
    _check_cap(session, so, amount)
    now = clock.now()
    r = Refund(shop_order_id=so.shop_order_id, complaint_id=complaint_id, amount=amount, reason=reason,
               status=R.UNDER_REVIEW.value, opened_at=now)
    session.add(r)
    session.flush()
    record(session, Actor.staff(staff_id), "REFUND", r.refund_id, "OPEN", new={"amount": amount, "complaint_id": complaint_id},
           reason=reason)
    notify("BUYER", session.get(Order, so.order_id).buyer_id, "REFUND_OPENED", {"refund_id": r.refund_id, "shop_order_id": so.shop_order_id})
    return staff_out(session, r)


# --- deciding -----------------------------------------------------------------------------------------------

def _pay_out(session: Session, staff_id: int, order: Order, r: Refund, now: datetime) -> None:
    """A REFUND transaction for the approved amount; request_ref is saved before the gateway is asked (§8)."""
    txn = PaymentTxn(order_id=order.order_id, refund_id=r.refund_id, txn_type=TxnType.REFUND.value,
                     request_ref=uuid.uuid4().hex, amount=r.amount, send_status=SendStatus.NOT_SENT.value,
                     result_status=ResultStatus.PENDING.value, is_simulated=True, requested_at=now)
    session.add(txn)
    session.flush()
    try:
        payment.get_gateway().create_refund(txn.request_ref, txn.amount)
        txn.send_status = SendStatus.SENT.value
    except Exception:  # noqa: BLE001 - any gateway problem fails this payout; staff can retry the refund
        logger.exception("refund payout %s could not be sent", txn.request_ref)
        txn.send_status, txn.result_status = SendStatus.SEND_FAILED.value, ResultStatus.FAILED.value
        r.status = R.FAILED.value
    session.flush()
    record(session, Actor.staff(staff_id), "PAYMENT_TXN", txn.txn_id, "CREATE",
           new={"refund_id": r.refund_id, "amount": int(txn.amount), "send_status": txn.send_status})
    if r.status == R.FAILED.value:
        record(session, Actor.system(), "REFUND", r.refund_id, "FAIL", reason="Không gửi được yêu cầu chuyển tiền")


def approve(session: Session, staff_id: int, refund_id: int) -> schemas.StaffRefundOut:
    limit = permission_limit(session, staff_id, "REFUND_APPROVE")
    order, _, so, r = _chain(session, refund_id)
    if r.status not in DECIDABLE:
        raise _status_conflict(r.status)
    if r.status == R.ESCALATED.value and limit is not None:
        raise _above_authority(limit)
    buyer_id = order.buyer_id
    if limit is not None and r.amount > limit:  # above this staff member's authority: the administrator decides (§8)
        r.status = R.ESCALATED.value
        session.flush()
        record(session, Actor.staff(staff_id), "REFUND", refund_id, "ESCALATE", old={"status": R.UNDER_REVIEW.value},
               new={"status": r.status}, reason="Vượt hạn mức duyệt của nhân viên")
        return staff_out(session, r)
    now = clock.now()
    old = r.status
    r.status, r.decided_by, r.decided_at = R.APPROVED.value, staff_id, now
    session.flush()
    record(session, Actor.staff(staff_id), "REFUND", refund_id, "APPROVE", old={"status": old}, new={"status": r.status})
    _pay_out(session, staff_id, order, r, now)
    notify("BUYER", buyer_id, "REFUND_APPROVED", {"refund_id": refund_id})
    return staff_out(session, r)


def reject(session: Session, staff_id: int, refund_id: int, reason: str) -> schemas.StaffRefundOut:
    limit = permission_limit(session, staff_id, "REFUND_APPROVE")
    order, _, _, r = _chain(session, refund_id)
    if r.status not in DECIDABLE:
        raise _status_conflict(r.status)
    if r.status == R.ESCALATED.value and limit is not None:
        raise _above_authority(limit)
    old = r.status
    r.status, r.decided_by, r.decided_at = R.REJECTED.value, staff_id, clock.now()
    session.flush()
    record(session, Actor.staff(staff_id), "REFUND", refund_id, "REJECT", old={"status": old}, new={"status": r.status},
           reason=reason)
    notify("BUYER", order.buyer_id, "REFUND_REJECTED", {"refund_id": refund_id})
    return staff_out(session, r)


def retry(session: Session, staff_id: int, refund_id: int) -> schemas.StaffRefundOut:
    """A FAILED payout is sent again as a new REFUND transaction; the cap is checked again under the same locks (#71)."""
    limit = permission_limit(session, staff_id, "REFUND_APPROVE")
    order, _, so, r = _chain(session, refund_id)
    if r.status != R.FAILED.value:
        raise _status_conflict(r.status)
    if limit is not None and r.amount > limit:
        raise _above_authority(limit)
    _check_cap(session, so, int(r.amount), exclude=refund_id)
    now = clock.now()
    r.status, r.decided_by, r.decided_at = R.APPROVED.value, staff_id, now
    session.flush()
    record(session, Actor.staff(staff_id), "REFUND", refund_id, "RETRY", old={"status": R.FAILED.value}, new={"status": r.status})
    _pay_out(session, staff_id, order, r, now)
    return staff_out(session, r)


# --- the gateway answers a payout ---------------------------------------------------------------------------

def payout_moves(refund_status: str) -> bool:
    """Whether the result of a payout still changes the refund: only while it is waiting for the money."""
    return refund_status == R.APPROVED.value


def settle_payout(session: Session, txn: PaymentTxn, refund: Refund, success: bool, buyer_id: int) -> None:
    """SUCCESS completes the refund, FAILED fails it (§8). Used by the callback and by staff reconciliation."""
    txn.result_status = ResultStatus.SUCCESS.value if success else ResultStatus.FAILED.value
    session.flush()
    record(session, Actor.system(), "PAYMENT_TXN", txn.txn_id, "SUCCESS" if success else "FAILED")
    if payout_moves(refund.status):
        refund.status = R.COMPLETED.value if success else R.FAILED.value
        session.flush()
        record(session, Actor.system(), "REFUND", refund.refund_id, "COMPLETE" if success else "FAIL")
        notify("BUYER", buyer_id, "REFUND_COMPLETED" if success else "REFUND_FAILED", {"refund_id": refund.refund_id})


def settle_reconciled_payout(session: Session, txn: PaymentTxn, success: bool, buyer_id: int) -> None:
    """Staff settle a REFUND transaction that needed a check (the order and shop order are already locked by the caller)."""
    lifecycle.lock_shop_order(session, session.get(Refund, txn.refund_id).shop_order_id)  # 3. SHOP_ORDER
    refund = _lock_refund(session, txn.refund_id)                                          # 4. REFUND
    settle_payout(session, txn, refund, success, buyer_id)


def handle_payout_callback(session: Session, found: PaymentTxn, data) -> PaymentOut:
    order, txns, _, refund = _chain(session, found.refund_id)
    txn = next(t for t in txns if t.txn_id == found.txn_id)
    now = clock.now()
    if txn.gateway_ref is not None:
        if txn.gateway_ref != data.gateway_ref:
            lifecycle.needs_check(session, txn, lifecycle.SECOND_ANSWER)
        return orders.payment_out(txn)
    if session.scalars(select(PaymentTxn.txn_id).where(PaymentTxn.gateway_ref == data.gateway_ref)).first() is not None:
        lifecycle.needs_check(session, txn, lifecycle.REFERENCE_REUSED)
        return orders.payment_out(txn)
    txn.gateway_ref, txn.confirmed_at = data.gateway_ref, now
    if txn.result_status != ResultStatus.PENDING.value:
        lifecycle.needs_check(session, txn, lifecycle.UNEXPECTED_ANSWER)
        return orders.payment_out(txn)
    if data.amount != int(txn.amount):
        lifecycle.needs_check(session, txn, lifecycle.amount_differs(data.amount, int(txn.amount)))
        return orders.payment_out(txn)
    settle_payout(session, txn, refund, data.result == ResultStatus.SUCCESS.value, order.buyer_id)
    return orders.payment_out(txn)
