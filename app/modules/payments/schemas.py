"""Bodies for UC06: the gateway callback and the demo result."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.modules.orders.schemas import PaymentOut

__all__ = ["CallbackIn", "DemoResultIn", "PaymentOut", "ReconcileIn", "StaffPaymentOut"]


class CallbackIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_ref: str = Field(min_length=1, max_length=64)
    gateway_ref: str = Field(min_length=1, max_length=64)
    amount: int = Field(gt=0)
    result: Literal["SUCCESS", "FAILED"]


class DemoResultIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    result: Literal["SUCCESS", "FAILED"] = Field(description="Kết quả mô phỏng; số tiền luôn lấy từ cơ sở dữ liệu")


class ReconcileIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["CONFIRM_SUCCESS", "MARK_FAILED"]
    note: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)] = Field(
        description="Lý do đối soát (ví dụ đối chiếu với sao kê cổng thanh toán); ghi vào nhật ký")


class StaffPaymentOut(PaymentOut):
    txn_type: Literal["CHARGE", "REFUND"]
    order_id: int
    refund_id: int | None
    gateway_ref: str | None
