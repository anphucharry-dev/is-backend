"""UC10 · work queues, operational reports and the read-only audit view (Decisions 2026-12-15 M7: #80).

Period = ORDERS.placed_at as Vietnam dates, both ends inclusive, at most 366 days. An ONLINE order without a SUCCESS
charge is reported as pending payment and is not goods sold until it is paid. Nothing here writes."""

from datetime import date, datetime, time, timedelta

from sqlalchemy import and_, exists, func, join, or_, select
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
from app.modules.measures.service import waiting_complaints
from app.modules.reports import queue_items, schemas, todo
from app.modules.reports.audit_view import audit_rows, redact
from app.modules.reports.queue_items import EXPIRY_WINDOW_DAYS
from app.shared.permissions import staff_roles_and_permissions

QUEUE_LIMIT = 10
AGE = {"complaints_without_measure": Complaint.resolved_at}  # where the lowest id is not the oldest case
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
        ("complaints_without_measure", "MEASURE_PROPOSE", Complaint.complaint_id, waiting_complaints()),
        ("refunds_to_decide", "REFUND_APPROVE", Refund.refund_id,
         Refund.status.in_([RefundStatus.UNDER_REVIEW.value, RefundStatus.ESCALATED.value])),
        ("measures_to_decide", "MEASURE_DECIDE", Measure.measure_id,
         Measure.status.in_([MeasureStatus.PROPOSED.value, MeasureStatus.ESCALATED.value])),
        ("payments_needs_check", "PAYMENT_RECONCILE", PaymentTxn.txn_id, PaymentTxn.result_status == ResultStatus.NEEDS_CHECK.value),
    ]


def work_queues(session: Session, staff_id: int, today: date) -> schemas.WorkQueuesOut:
    """`count` and `oldest_ids` describe the whole queue; `todo_count` and `items` only what this person can act on now."""
    permissions = set(staff_roles_and_permissions(session, staff_id)[1])
    mine = todo.rules(session, staff_id, permissions, today)
    total = lambda col, cond: session.scalar(select(func.count()).select_from(col.class_).where(cond)) or 0  # noqa: E731
    out = []
    for code, permission, id_col, where in _queues(today):
        if permission not in permissions:
            continue
        narrow = mine.get(code, where)
        out.append(schemas.QueueOut(
            queue=code, permission=permission, count=total(id_col, where),
            oldest_ids=list(session.scalars(select(id_col).where(where).order_by(AGE.get(code, id_col), id_col).limit(QUEUE_LIMIT))),
            todo_count=total(id_col, narrow), items=queue_items.oldest(session, code, narrow, today, QUEUE_LIMIT)))
    return schemas.WorkQueuesOut(queues=out)


# --- reports -----------------------------------------------------------------------------------------------------

def period_bounds(start: date, end: date) -> tuple[datetime, datetime]:
    # The calendar of Python ends at both sides: the day after `end` and the period before `start` must exist.
    if end < start or (end - start).days > 365 or start.year < 3 or end == date.max:
        raise Invalid("INVALID_PERIOD", "Khoảng thời gian không hợp lệ: ngày kết thúc phải sau ngày bắt đầu và không quá 366 ngày.",
                      {"from": str(start), "to": str(end)})
    return datetime.combine(start, time.min), datetime.combine(end + timedelta(days=1), time.min)


def was_paid():
    return exists().where(PaymentTxn.order_id == Order.order_id, PaymentTxn.txn_type == TxnType.CHARGE.value,
                          PaymentTxn.result_status == ResultStatus.SUCCESS.value)


def _per_day(session: Session, at, value, *where, source) -> dict[date, int]:
    day = func.date(at)
    return {d: int(n) for d, n in session.execute(select(day, value).select_from(source).where(*where).group_by(day))}


def _days(session: Session, start: date, end: date) -> list[schemas.DayOut]:
    """Every figure of the overview on its own calendar day: orders on the day they were placed, refunds on the day they
    were opened."""
    lo, hi = period_bounds(start, end)
    in_period = and_(Order.placed_at >= lo, Order.placed_at < hi)
    live = ShopOrder.status.not_in(DEAD)
    cod_or_paid = or_(Order.payment_method == PaymentMethod.COD.value, was_paid())
    unpaid_online = and_(Order.payment_method == PaymentMethod.ONLINE.value, ~was_paid())
    shop_orders = join(ShopOrder, Order, Order.order_id == ShopOrder.order_id)
    lines = join(OrderLine, shop_orders, ShopOrder.shop_order_id == OrderLine.shop_order_id)
    value = func.sum(OrderLine.quantity * OrderLine.unit_price)
    placed = _per_day(session, Order.placed_at, func.count(), in_period, source=Order)
    goods = _per_day(session, Order.placed_at, value, in_period, live, cod_or_paid, source=lines)
    cancelled = _per_day(session, Order.placed_at, func.count(), in_period, ShopOrder.status.in_(DEAD), source=shop_orders)
    pending = _per_day(session, Order.placed_at, func.count(func.distinct(Order.order_id)), in_period, live, unpaid_online, source=shop_orders)
    pending_value = _per_day(session, Order.placed_at, value, in_period, live, unpaid_online, source=lines)
    opened = func.date(Refund.opened_at)
    refunds = {(d, s): (n, int(a)) for d, s, n, a in session.execute(
        select(opened, Refund.status, func.count(), func.sum(Refund.amount))
        .where(Refund.opened_at >= lo, Refund.opened_at < hi).group_by(opened, Refund.status))}
    return [schemas.DayOut(
        date=d, placed=placed.get(d, 0), goods_value=goods.get(d, 0), cancelled_shop_orders=cancelled.get(d, 0),
        pending_orders=pending.get(d, 0), pending_value=pending_value.get(d, 0),
        refunds=[_refund_row(s.value, [refunds.get((d, s.value), (0, 0))]) for s in RefundStatus])
        for d in (start + timedelta(days=i) for i in range((end - start).days + 1))]


def _refund_row(status: str, parts: list[tuple[int, int]]) -> schemas.RefundSummary:
    return schemas.RefundSummary(status=status, count=sum(n for n, _ in parts), amount=sum(a for _, a in parts))


def daily(session: Session, start: date, end: date) -> schemas.DailyOut:
    return schemas.DailyOut(period={"from": start, "to": end}, days=_days(session, start, end))


def overview(session: Session, start: date, end: date) -> schemas.OverviewOut:
    """The sum of the days, so the two reports cannot disagree. An order has one day, so distinct orders add up too."""
    days = _days(session, start, end)
    total = lambda name: sum(getattr(d, name) for d in days)  # noqa: E731
    return schemas.OverviewOut(
        period={"from": start, "to": end},
        orders=schemas.OrdersOut(placed=total("placed"), goods_value=total("goods_value"), cancelled_shop_orders=total("cancelled_shop_orders")),
        pending_payment=schemas.PendingPaymentOut(orders=total("pending_orders"), value=total("pending_value")),
        refunds=[_refund_row(s.value, [(r.count, r.amount) for d in days for r in d.refunds if r.status == s.value]) for s in RefundStatus])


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
    rows, total = audit_rows(session, ((AuditLog.entity_name, entity_name), (AuditLog.entity_id, entity_id), (AuditLog.action, action),
                                       (AuditLog.staff_id, staff_id)), start, end, page, page_size)
    return schemas.AuditPage(items=[schemas.AuditRow(
        log_id=r.log_id, logged_at=r.logged_at, actor_type=r.actor_type, staff_id=r.staff_id, seller_id=r.seller_id, buyer_id=r.buyer_id,
        entity_name=r.entity_name, entity_id=r.entity_id, action=r.action, old_value=redact(r.old_value), new_value=redact(r.new_value),
        reason=r.reason) for r in rows], total=total, page=page, page_size=page_size)


def today() -> date:
    return clock.today()
