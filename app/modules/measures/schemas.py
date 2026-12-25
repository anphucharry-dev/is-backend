"""Bodies for UC16 (problem products)."""

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.shared.types import ApiDateTime

Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
StatusName = Literal["PROPOSED", "ESCALATED", "APPLIED", "REJECTED", "LIFTED"]


class ProposeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["HIDE_PRODUCT", "LOCK_BATCH"]
    product_id: int | None = Field(None, description="Bắt buộc cho HIDE_PRODUCT, không dùng cho LOCK_BATCH")
    batch_id: int | None = Field(None, description="Bắt buộc cho LOCK_BATCH, không dùng cho HIDE_PRODUCT")
    complaint_id: int | None = Field(None, description="Khiếu nại làm căn cứ; để trống nếu là biện pháp chủ động")
    reason: Reason

    @model_validator(mode="after")
    def _one_target(self):
        wants_product = self.action == "HIDE_PRODUCT"
        if wants_product != (self.product_id is not None) or wants_product == (self.batch_id is not None):
            raise ValueError("HIDE_PRODUCT cần product_id và không có batch_id; LOCK_BATCH cần batch_id và không có product_id")
        return self


class ReasonIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: Reason


class MeasureOut(BaseModel):
    measure_id: int
    complaint_id: int | None
    action: Literal["HIDE_PRODUCT", "LOCK_BATCH"]
    product_id: int | None
    batch_id: int | None
    proposed_by: int
    decided_by: int | None
    status: StatusName
    reason: str
    proposed_at: ApiDateTime
    decided_at: ApiDateTime | None
    lifted_at: ApiDateTime | None


class TargetBatchOut(BaseModel):
    batch_id: int
    batch_code: str
    expiry_date: date
    quantity_on_hand: int
    is_locked: bool
    live_measure_id: int | None
    open_orders: int = Field(description="Đơn đang mở đã giữ hàng từ lô này")
    lock_now: bool = Field(description="Người đang xem khóa được ngay, không phải chuyển lên")
    in_case: bool = Field(description="Lô mà người mua trong khiếu nại đã nhận")


class TargetOut(BaseModel):
    product_id: int
    product_name: str
    barcode: str | None
    seller_id: int
    shop_name: str
    image_id: int | None
    staff_hidden: bool
    live_measure_id: int | None
    open_orders: int = Field(description="Đơn đang mở có sản phẩm này")
    hide_now: bool = Field(description="Người đang xem ẩn được ngay, không phải chuyển lên")
    in_case: bool
    batches: list[TargetBatchOut]


class TargetPage(BaseModel):
    items: list[TargetOut]
    total: int
    page: int
    page_size: int


class BoardItemOut(BaseModel):
    measure_id: int
    action: Literal["HIDE_PRODUCT", "LOCK_BATCH"]
    status: StatusName
    product_id: int = Field(description="Cả khi biện pháp là khóa lô: sản phẩm của lô đó")
    product_name: str
    seller_id: int
    shop_name: str
    batch_id: int | None
    batch_code: str | None
    image_id: int | None
    complaint_id: int | None
    tracking_code: str | None
    reason: str
    proposed_by_name: str
    proposed_at: ApiDateTime
    decided_by_name: str | None
    decided_at: ApiDateTime | None
    lifted_at: ApiDateTime | None


class BoardCounts(BaseModel):
    pending: int
    active: int
    ended: int


class BoardPage(BaseModel):
    items: list[BoardItemOut]
    total: int
    page: int
    page_size: int
    counts: BoardCounts


class WaitingComplaintOut(BaseModel):
    complaint_id: int
    tracking_code: str
    issue_type: str
    product_names: list[str] = Field(description="Sản phẩm bị khiếu nại; mọi sản phẩm của đơn khi khiếu nại cả đơn")
    shop_name: str
    resolution: str | None
    resolved_at: ApiDateTime


class WaitingComplaintPage(BaseModel):
    items: list[WaitingComplaintOut]
    total: int
    page: int
    page_size: int


class MeasureEvidenceOut(BaseModel):
    evidence_id: int
    submitted_by: str
    uploaded_at: ApiDateTime


class MeasureCaseOut(BaseModel):
    complaint_id: int
    tracking_code: str
    issue_type: str
    status: str
    verification: str | None
    description: str
    resolution: str | None
    seller_explanation: str | None
    seller_agrees: bool | None
    evidence: list[MeasureEvidenceOut]
    can_open: bool = Field(description="Người đang xem mở được trang khiếu nại")


class MeasureOrderOut(BaseModel):
    shop_order_id: int
    status: str
    quantity: int
    placed_at: ApiDateTime
    open: bool


class MeasureActionsOut(BaseModel):
    apply: bool
    reject: bool
    lift: bool


class MeasureDetailOut(BoardItemOut):
    decision_reason: str | None = Field(description="Lý do từ chối đề xuất")
    lift_reason: str | None
    lifted_by_name: str | None
    case: MeasureCaseOut | None
    orders: list[MeasureOrderOut] = Field(description="Tối đa 200 đơn, đơn đang mở trước")
    open_orders: int
    delivered_orders: int
    actions: MeasureActionsOut


class AffectedOrderOut(BaseModel):
    shop_order_id: int
    order_id: int
    seller_id: int
    buyer_id: int
    status: str
    quantity: int = Field(description="Số lượng của sản phẩm (hoặc đang giữ từ lô) trong đơn shop này")
