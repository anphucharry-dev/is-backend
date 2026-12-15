"""Bodies for UC16 (problem products)."""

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


class AffectedOrderOut(BaseModel):
    shop_order_id: int
    order_id: int
    seller_id: int
    buyer_id: int
    status: str
    quantity: int = Field(description="Số lượng của sản phẩm (hoặc đang giữ từ lô) trong đơn shop này")
