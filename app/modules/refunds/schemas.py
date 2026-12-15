"""Bodies for UC15 (refunds)."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.modules.orders.schemas import PaymentOut, RefundOut

__all__ = ["OpenRefundIn", "RejectIn", "StaffRefundOut", "RefundOut"]

Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class OpenRefundIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount: int = Field(gt=0, description="VND; không vượt số đã thu của đơn shop trừ các khoản đã hoàn")
    reason: Reason


class RejectIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: Reason


class StaffRefundOut(RefundOut):
    order_id: int
    decided_by: int | None
    collected: int = Field(description="Số tiền đã thu của đơn shop này (ERD §8)")
    committed: int = Field(description="Tổng các khoản hoàn chưa bị từ chối hoặc thất bại, kể cả khoản này nếu còn hiệu lực")
    payments: list[PaymentOut] = Field(description="Các giao dịch REFUND (chuyển tiền) của khoản hoàn này")
