"""UC10 for one shop · "Báo cáo tài chính" (Decisions 2026-12-24). Reads only.

A sale is a shop order that is DELIVERED or COMPLETED, on the Vietnam date it was delivered: the DELIVERED milestone, or
the moment the shop confirmed a pickup. Gross sales are the goods only, without the delivery fee. A completed refund
counts on the day the money was sent back, and only when it belongs to a sale: money returned for an order that was
cancelled before delivery was never part of the sales, so it is shown on its own. There is no cost data: no profit."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import String, and_, cast, func, or_, select
from sqlalchemy.orm import Session

from app.models import (
    AuditLog,
    Order,
    OrderLine,
    ProductVersion,
    Refund,
    Shipment,
    ShipmentEvent,
    ShopOrder,
)
from app.models.enums import (
    Milestone,
    PaymentMethod,
    RefundStatus,
    ShopOrderStatus,
)
from app.modules.finance import schemas
from app.modules.reports.service import period_bounds, was_paid

S = ShopOrderStatus
SOLD = (S.DELIVERED.value, S.COMPLETED.value)
LOST = (S.CANCELLED.value, S.REJECTED.value)
IN_PROGRESS = (S.PLACED.value, S.ACCEPTED.value, S.SHIPPING.value, S.CANCEL_PENDING.value)
TOP = 5


@dataclass(frozen=True)
class Sale:
    shop_order_id: int
    at: datetime
    lines: list[tuple[int, str, int, int]]  # product_id, product name when it was bought, quantity, value


def _delivered_at():
    """When the goods were handed over, per shop order. `status_updated_at` is only a safety net."""
    event = (select(func.max(ShipmentEvent.event_time)).join(Shipment, Shipment.shipment_id == ShipmentEvent.shipment_id)
             .where(Shipment.shop_order_id == ShopOrder.shop_order_id, ShipmentEvent.milestone == Milestone.DELIVERED.value)
             .correlate(ShopOrder).scalar_subquery())
    pickup = (select(func.max(AuditLog.logged_at))
              .where(AuditLog.entity_name == "SHOP_ORDER", AuditLog.entity_id == cast(ShopOrder.shop_order_id, String(50)),
                     AuditLog.action == "PICKUP_CONFIRM").correlate(ShopOrder).scalar_subquery())
    return func.coalesce(event, pickup, ShopOrder.status_updated_at)


def _sales(session: Session, seller_id: int, lo: datetime, hi: datetime) -> list[Sale]:
    at = _delivered_at()
    rows = session.execute(select(ShopOrder.shop_order_id, at).where(
        ShopOrder.seller_id == seller_id, ShopOrder.status.in_(SOLD), at >= lo, at < hi)).all()
    lines = defaultdict(list)
    if rows:
        for so, product_id, name, quantity, price in session.execute(
                select(OrderLine.shop_order_id, ProductVersion.product_id, ProductVersion.product_name, OrderLine.quantity, OrderLine.unit_price)
                .join(ProductVersion, ProductVersion.version_id == OrderLine.version_id)
                .where(OrderLine.shop_order_id.in_([r[0] for r in rows])).order_by(OrderLine.line_id)):
            lines[so].append((product_id, name, quantity, quantity * int(price)))
    return [Sale(so, when, lines[so]) for so, when in rows]


def _refunds(session: Session, seller_id: int, lo: datetime, hi: datetime) -> list[tuple[datetime, int, bool]]:
    """(when the money was sent back, amount, belongs to a sale) of every completed refund."""
    done = (select(func.max(AuditLog.logged_at))
            .where(AuditLog.entity_name == "REFUND", AuditLog.entity_id == cast(Refund.refund_id, String(50)), AuditLog.action == "COMPLETE")
            .correlate(Refund).scalar_subquery())
    at = func.coalesce(done, Refund.decided_at, Refund.opened_at)
    return [(when, int(amount), status in SOLD) for when, amount, status in session.execute(
        select(at, Refund.amount, ShopOrder.status).join(ShopOrder, ShopOrder.shop_order_id == Refund.shop_order_id)
        .where(ShopOrder.seller_id == seller_id, Refund.status == RefundStatus.COMPLETED.value, at >= lo, at < hi))]


def _placed(session: Session, seller_id: int, lo: datetime, hi: datetime) -> Counter:
    """Shop orders placed in the period, per status they have now."""
    return Counter(dict(session.execute(
        select(ShopOrder.status, func.count()).join(Order, Order.order_id == ShopOrder.order_id)
        .where(ShopOrder.seller_id == seller_id, Order.placed_at >= lo, Order.placed_at < hi).group_by(ShopOrder.status)).tuples().all()))


def _totals(sales: list[Sale], refunds: list[tuple[datetime, int, bool]], placed: Counter) -> schemas.FinanceTotals:
    gross = sum(line[3] for s in sales for line in s.lines)
    back = sum(amount for _, amount, sold in refunds if sold)
    lost, all_placed = sum(placed[s] for s in LOST), sum(placed.values())
    return schemas.FinanceTotals(
        gross_sales=gross, refunds=back, net_revenue=gross - back, orders_delivered=len(sales),
        items_sold=sum(line[2] for s in sales for line in s.lines),
        average_order_value=(gross + len(sales) // 2) // len(sales) if sales else None,
        orders_placed=all_placed, orders_cancelled=lost, cancellation_rate=round(lost / all_placed, 4) if all_placed else None,
        refunds_of_cancelled_orders=sum(amount for _, amount, sold in refunds if not sold))


def _daily(start: date, end: date, sales: list[Sale], refunds: list[tuple[datetime, int, bool]]) -> list[schemas.FinanceDay]:
    gross, back, orders = Counter(), Counter(), Counter()
    for s in sales:
        gross[s.at.date()] += sum(line[3] for line in s.lines)
        orders[s.at.date()] += 1
    for when, amount, sold in refunds:
        back[when.date()] += amount if sold else 0
    days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    return [schemas.FinanceDay(date=d, gross_sales=gross[d], refunds=back[d], net_revenue=gross[d] - back[d], orders_delivered=orders[d])
            for d in days]


def _products(sales: list[Sale]) -> list[schemas.FinanceProduct]:
    names, quantity, revenue = {}, Counter(), Counter()
    for s in sorted(sales, key=lambda x: (x.at, x.shop_order_id)):
        for product_id, name, n, value in s.lines:
            names[product_id] = name  # the newest name wins
            quantity[product_id] += n
            revenue[product_id] += value
    return [schemas.FinanceProduct(product_id=p, product_name=names[p], quantity=quantity[p], revenue=revenue[p]) for p in names]


def _in_progress(session: Session, seller_id: int) -> schemas.FinanceInProgress:
    where = and_(ShopOrder.seller_id == seller_id, ShopOrder.status.in_(IN_PROGRESS),
                 or_(Order.payment_method == PaymentMethod.COD.value, was_paid()))
    orders, value = session.execute(
        select(func.count(func.distinct(ShopOrder.shop_order_id)), func.coalesce(func.sum(OrderLine.quantity * OrderLine.unit_price), 0))
        .select_from(ShopOrder).join(Order, Order.order_id == ShopOrder.order_id)
        .join(OrderLine, OrderLine.shop_order_id == ShopOrder.shop_order_id).where(where)).one()
    return schemas.FinanceInProgress(orders=orders, value=int(value))


def report(session: Session, seller_id: int, start: date, end: date, simulated: bool) -> schemas.FinanceOut:
    lo, hi = period_bounds(start, end)
    before_start, before_end = start - (end - start) - timedelta(days=1), start - timedelta(days=1)
    before_lo, before_hi = period_bounds(before_start, before_end)
    sales, refunds, placed = (f(session, seller_id, lo, hi) for f in (_sales, _refunds, _placed))
    products = _products(sales)
    return schemas.FinanceOut(
        period={"from": start, "to": end}, previous_period={"from": before_start, "to": before_end},
        current=_totals(sales, refunds, placed),
        previous=_totals(*(f(session, seller_id, before_lo, before_hi) for f in (_sales, _refunds, _placed))),
        in_progress=_in_progress(session, seller_id), daily=_daily(start, end, sales, refunds),
        top_by_quantity=sorted(products, key=lambda p: (-p.quantity, -p.revenue, p.product_id))[:TOP],
        top_by_revenue=sorted(products, key=lambda p: (-p.revenue, -p.quantity, p.product_id))[:TOP],
        orders_by_status=[schemas.FinanceStatus(status=s.value, orders=placed[s.value]) for s in ShopOrderStatus if placed[s.value]],
        simulated=simulated)
