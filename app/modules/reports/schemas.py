"""Views for UC10 · work queues, reports and the audit log."""

from datetime import date

from pydantic import BaseModel

from app.shared.types import ApiDateTime


class QueueOut(BaseModel):
    queue: str
    permission: str
    count: int
    oldest_ids: list[int]


class WorkQueuesOut(BaseModel):
    queues: list[QueueOut]


class OrdersOut(BaseModel):
    placed: int
    goods_value: int
    cancelled_shop_orders: int


class PendingPaymentOut(BaseModel):
    orders: int
    value: int


class RefundSummary(BaseModel):
    status: str
    count: int
    amount: int


class OverviewOut(BaseModel):
    period: dict[str, date]
    orders: OrdersOut
    pending_payment: PendingPaymentOut
    refunds: list[RefundSummary]


class ShopReport(BaseModel):
    seller_id: int
    shop_name: str
    shop_orders: int
    delivered_with_promise: int
    delivered_on_time: int
    on_time_rate: float | None
    seller_cancellations: int
    seller_cancellation_rate: float | None
    verified_complaints: int


class AuditRow(BaseModel):
    log_id: int
    logged_at: ApiDateTime
    actor_type: str
    staff_id: int | None
    seller_id: int | None
    buyer_id: int | None
    entity_name: str
    entity_id: str
    action: str
    old_value: str | None
    new_value: str | None
    reason: str | None


class AuditPage(BaseModel):
    items: list[AuditRow]
    total: int
    page: int
    page_size: int
