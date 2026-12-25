"""Views for UC10 · work queues, reports and the audit log."""

import datetime
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from app.shared.types import ApiDateTime


class TodoTargetOut(BaseModel):
    kind: Literal["application", "version", "seller", "complaint", "refund", "payment", "measure"]
    id: int


class TodoItemOut(BaseModel):
    id: int
    title: str = Field(description="Tên cửa hàng, sản phẩm hoặc loại giấy tờ; không nêu tên người mua")
    detail: str | None
    since: ApiDateTime = Field(description="Chờ từ lúc nào")
    status: str | None = Field(description="Trạng thái của vụ việc, ví dụ để mở đúng tab của khoản hoàn")
    target: TodoTargetOut = Field(description="Trang mở ra để xử lý")


class QueueOut(BaseModel):
    queue: str
    permission: str
    count: int
    oldest_ids: list[int]
    todo_count: int = Field(description="Số việc người gọi làm được ngay, cùng quy tắc với số trên menu")
    items: list[TodoItemOut] = Field(description="Tối đa 10 việc trong số đó, chờ lâu nhất trước")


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


class DayOut(BaseModel):
    date: datetime.date
    placed: int
    goods_value: int
    cancelled_shop_orders: int
    pending_orders: int
    pending_value: int
    refunds: list[RefundSummary]


class DailyOut(BaseModel):
    period: dict[str, date]
    days: list[DayOut] = Field(description="Mỗi ngày một dòng, kể cả ngày không có đơn")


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


class AuditViewRow(BaseModel):
    log_id: int
    logged_at: ApiDateTime
    actor_type: str
    actor_name: str | None = Field(description="Tên nhân viên hoặc cửa hàng; người mua chỉ có số; null với hệ thống và đối tác")
    entity_name: str
    entity_id: str
    subject: str | None = Field(description="Tên của đối tượng; null khi không còn hoặc không có tên")
    action: str
    old_value: str | None
    new_value: str | None
    reason: str | None


class AuditViewPage(BaseModel):
    items: list[AuditViewRow]
    total: int
    page: int
    page_size: int


class AuditPerson(BaseModel):
    staff_id: int
    full_name: str


class AuditPage(BaseModel):
    items: list[AuditRow]
    total: int
    page: int
    page_size: int
