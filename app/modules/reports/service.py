"""UC10 · work queues, operational reports and the read-only audit view (Decisions 2026-12-15 M7: #80).

Period = ORDERS.placed_at as Vietnam dates, both ends inclusive, at most 366 days. An ONLINE order without a SUCCESS
charge is reported as pending payment and is not goods sold until it is paid. Nothing here writes."""

from datetime import date, datetime, time, timedelta

from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.errors import Invalid
from app.models import (
    AuditLog,
    Complaint,
    Document,
    Measure,
    Order,
    OrderLine,
    PaymentTxn,
    ProductVersion,
    Refund,
    Seller,
    SellerApplication,
    Shipment,
    ShipmentEvent,
    ShopOrder,
)
from app.models.enums import (
    ApplicationStatus,
    CheckStatus,
    ComplaintStatus,
    MeasureStatus,
    Milestone,
    PaymentMethod,
    RefundStatus,
    ResultStatus,
    ReviewStatus,
    SellingStatus,
    ShopOrderStatus,
    TxnType,
    Verification,
)
from app.modules.reports import schemas
from app.shared.permissions import has_permission

QUEUE_LIMIT = 10
EXPIRY_WINDOW_DAYS = 30
DEAD = (ShopOrderStatus.CANCELLED.value, ShopOrderStatus.REJECTED.value)


# --- work queues -------------------------------------------------------------------------------------------------

def _queues(today: date):
    soon = today + timedelta(days=EXPIRY_WINDOW_DAYS)
    return [
        ("applications_pending", "SELLER_REVIEW", SellerApplication.application_id,
         SellerApplication.status == ApplicationStatus.PENDING.value),
        ("documents_unchecked", "DOCUMENT_CHECK", Document.document_id, Document.check_status == CheckStatus.UNCHECKED.value),
        ("documents_expiring", "DOCUMENT_CHECK", Document.document_id,
         and_(Document.check_status == CheckStatus.VALID.value,
              or_(Document.expiry_date.between(today, soon), Document.review_due_date.between(today, soon)))),
        ("product_versions_pending", "PRODUCT_REVIEW", ProductVersion.version_id, ProductVersion.review_status == ReviewStatus.PENDING.value),
        ("sellers_temp_suspended", "SELLER_RESTORE", Seller.seller_id, Seller.selling_status == SellingStatus.TEMP_SUSPENDED.value),
        ("complaints_open", "COMPLAINT_HANDLE", Complaint.complaint_id,
         Complaint.status.in_([ComplaintStatus.OPEN.value, ComplaintStatus.NEED_EVIDENCE.value, ComplaintStatus.AWAITING_SELLER.value,
                               ComplaintStatus.ESCALATED.value])),
        ("refunds_to_decide", "REFUND_APPROVE", Refund.refund_id,
         Refund.status.in_([RefundStatus.UNDER_REVIEW.value, RefundStatus.ESCALATED.value])),
        ("measures_to_decide", "MEASURE_DECIDE", Measure.measure_id,
         Measure.status.in_([MeasureStatus.PROPOSED.value, MeasureStatus.ESCALATED.value])),
        ("payments_needs_check", "PAYMENT_RECONCILE", PaymentTxn.txn_id, PaymentTxn.result_status == ResultStatus.NEEDS_CHECK.value),
    ]


def work_queues(session: Session, staff_id: int, today: date) -> schemas.WorkQueuesOut:
    out = []
    for code, permission, id_col, where in _queues(today):
        if not has_permission(session, staff_id, permission):
            continue
        count = session.scalar(select(func.count()).select_from(id_col.class_).where(where)) or 0
        ids = list(session.scalars(select(id_col).where(where).order_by(id_col).limit(QUEUE_LIMIT)))
        out.append(schemas.QueueOut(queue=code, permission=permission, count=count, oldest_ids=ids))
    return schemas.WorkQueuesOut(queues=out)


# --- reports -----------------------------------------------------------------------------------------------------

def period_bounds(start: date, end: date) -> tuple[datetime, datetime]:
    if end < start or (end - start).days > 365:
        raise Invalid("INVALID_PERIOD", "Khoảng thời gian không hợp lệ: ngày kết thúc phải sau ngày bắt đầu và không quá 366 ngày.",
                      {"from": str(start), "to": str(end)})
    return datetime.combine(start, time.min), datetime.combine(end + timedelta(days=1), time.min)


def was_paid():
    return exists().where(PaymentTxn.order_id == Order.order_id, PaymentTxn.txn_type == TxnType.CHARGE.value,
                          PaymentTxn.result_status == ResultStatus.SUCCESS.value)


def _line_value(session: Session, where) -> int:
    return int(session.scalar(
        select(func.coalesce(func.sum(OrderLine.quantity * OrderLine.unit_price), 0))
        .select_from(OrderLine).join(ShopOrder, ShopOrder.shop_order_id == OrderLine.shop_order_id)
        .join(Order, Order.order_id == ShopOrder.order_id).where(where)) or 0)


def overview(session: Session, start: date, end: date) -> schemas.OverviewOut:
    lo, hi = period_bounds(start, end)
    in_period = and_(Order.placed_at >= lo, Order.placed_at < hi)
    live = ShopOrder.status.not_in(DEAD)
    cod_or_paid = or_(Order.payment_method == PaymentMethod.COD.value, was_paid())
    unpaid_online = and_(Order.payment_method == PaymentMethod.ONLINE.value, ~was_paid())
    placed = session.scalar(select(func.count()).select_from(Order).where(in_period)) or 0
    cancelled = session.scalar(select(func.count()).select_from(ShopOrder).join(Order, Order.order_id == ShopOrder.order_id)
                               .where(in_period, ShopOrder.status.in_(DEAD))) or 0
    pending_orders = session.scalar(
        select(func.count(func.distinct(Order.order_id))).select_from(ShopOrder).join(Order, Order.order_id == ShopOrder.order_id)
        .where(in_period, live, unpaid_online)) or 0
    refunds = {s: (0, 0) for s in (r.value for r in RefundStatus)}
    for status, n, amount in session.execute(select(Refund.status, func.count(), func.coalesce(func.sum(Refund.amount), 0))
                                             .where(Refund.opened_at >= lo, Refund.opened_at < hi).group_by(Refund.status)):
        refunds[status] = (n, int(amount))
    return schemas.OverviewOut(
        period={"from": start, "to": end},
        orders=schemas.OrdersOut(placed=placed, goods_value=_line_value(session, and_(in_period, live, cod_or_paid)), cancelled_shop_orders=cancelled),
        pending_payment=schemas.PendingPaymentOut(orders=pending_orders, value=_line_value(session, and_(in_period, live, unpaid_online))),
        refunds=[schemas.RefundSummary(status=s, count=n, amount=a) for s, (n, a) in refunds.items()])


def _pairs(rows) -> dict:
    return {a: b for a, b in rows}


def _rate(part: int, whole: int) -> float | None:
    return round(part / whole, 4) if whole else None


def sellers(session: Session, start: date, end: date) -> list[schemas.ShopReport]:
    lo, hi = period_bounds(start, end)
    in_period = and_(Order.placed_at >= lo, Order.placed_at < hi)
    base = select(ShopOrder.seller_id).join(Order, Order.order_id == ShopOrder.order_id).where(in_period)
    shop_orders = _pairs(session.execute(select(ShopOrder.seller_id, func.count()).join(Order, Order.order_id == ShopOrder.order_id)
                                       .where(in_period).group_by(ShopOrder.seller_id)).all())
    cancels = _pairs(session.execute(base.with_only_columns(ShopOrder.seller_id, func.count()).where(
        or_(ShopOrder.cancelled_by == "SELLER", ShopOrder.status == ShopOrderStatus.REJECTED.value)).group_by(ShopOrder.seller_id)).all())
    verified = _pairs(session.execute(
        select(ShopOrder.seller_id, func.count()).select_from(Complaint).join(ShopOrder, ShopOrder.shop_order_id == Complaint.shop_order_id)
        .join(Order, Order.order_id == ShopOrder.order_id).where(in_period, Complaint.verification == Verification.CONFIRMED.value)
        .group_by(ShopOrder.seller_id)).all())
    promised: dict[int, list[int]] = {}
    for seller_id, promised_at, delivered_at in session.execute(
            select(ShopOrder.seller_id, Shipment.promised_at, ShipmentEvent.event_time).select_from(Shipment)
            .join(ShopOrder, ShopOrder.shop_order_id == Shipment.shop_order_id).join(Order, Order.order_id == ShopOrder.order_id)
            .join(ShipmentEvent, and_(ShipmentEvent.shipment_id == Shipment.shipment_id, ShipmentEvent.milestone == Milestone.DELIVERED.value))
            .where(in_period, Shipment.promised_at.is_not(None))):
        both = promised.setdefault(seller_id, [0, 0])
        both[0] += 1
        both[1] += delivered_at <= promised_at
    rows = []
    for s in session.scalars(select(Seller).order_by(Seller.seller_id)):
        total, (with_promise, on_time) = shop_orders.get(s.seller_id, 0), promised.get(s.seller_id, [0, 0])
        cancelled = cancels.get(s.seller_id, 0)
        rows.append(schemas.ShopReport(
            seller_id=s.seller_id, shop_name=s.shop_name, shop_orders=total, delivered_with_promise=with_promise, delivered_on_time=on_time,
            on_time_rate=_rate(on_time, with_promise), seller_cancellations=cancelled, seller_cancellation_rate=_rate(cancelled, total),
            verified_complaints=verified.get(s.seller_id, 0)))
    return rows


# --- audit log -----------------------------------------------------------------------------------------------------

def audit(session: Session, *, entity_name: str | None, entity_id: str | None, action: str | None, staff_id: int | None,
          start: date | None, end: date | None, page: int, page_size: int) -> schemas.AuditPage:
    where = []
    for column, value in ((AuditLog.entity_name, entity_name), (AuditLog.entity_id, entity_id), (AuditLog.action, action),
                          (AuditLog.staff_id, staff_id)):
        if value is not None:
            where.append(column == value)
    if start is not None:
        where.append(AuditLog.logged_at >= datetime.combine(start, time.min))
    if end is not None:
        where.append(AuditLog.logged_at < datetime.combine(end + timedelta(days=1), time.min))
    total = session.scalar(select(func.count()).select_from(AuditLog).where(*where)) or 0
    rows = session.scalars(select(AuditLog).where(*where).order_by(AuditLog.log_id.desc()).offset((page - 1) * page_size).limit(page_size))
    return schemas.AuditPage(items=[schemas.AuditRow(
        log_id=r.log_id, logged_at=r.logged_at, actor_type=r.actor_type, staff_id=r.staff_id, seller_id=r.seller_id, buyer_id=r.buyer_id,
        entity_name=r.entity_name, entity_id=r.entity_id, action=r.action, old_value=r.old_value, new_value=r.new_value, reason=r.reason)
        for r in rows], total=total, page=page, page_size=page_size)


def today() -> date:
    return clock.today()
