"""Bodies for UC15 (refunds)."""

from pydantic import BaseModel, ConfigDict, Field

from app.modules.orders.schemas import PaymentOut, RefundOut
from app.shared import limits
from app.shared.limits import limited

__all__ = ["OpenRefundIn", "RejectIn", "StaffRefundOut", "RefundOut"]

Reason = limited(limits.REFUND_REASON)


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
