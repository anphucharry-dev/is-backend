"""Bodies for UC06: the gateway callback and the demo result."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.modules.orders.schemas import PaymentOut
from app.shared.types import ApiDateTime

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


class IfConfirmedOut(BaseModel):
    outcome: Literal["ORDER_PAID", "LATE", "ALREADY_CLOSED", "MIXED", "BLOCKED_ALREADY_PAID", "REFUND_COMPLETED", "REFUND_UNCHANGED"]
    orders_kept: int = 0
    orders_cancelled: int = 0
    refunds_opened: int = 0


class IfFailedOut(BaseModel):
    outcome: Literal["CAN_PAY_AGAIN", "UNPAID_WILL_CANCEL", "NOTHING_LEFT", "OTHER_CHARGE_OPEN", "STAYS_PAID", "BECOMES_UNPAID", "REFUND_FAILED", "REFUND_UNCHANGED"]


class PaymentBoardItem(BaseModel):
    txn_id: int
    txn_type: Literal["CHARGE", "REFUND"]
    order_id: int
    refund_id: int | None
    refund_status: str | None
    shop_names: list[str] = Field(description="Các cửa hàng mà giao dịch này trả tiền hoặc hoàn tiền")
    amount: int
    reported_amount: int | None = Field(description="Số tiền cổng trả lời, khi khác số tiền của giao dịch")
    request_ref: str = Field(description="Mã yêu cầu của sàn gửi cho cổng thanh toán")
    gateway_ref: str | None = Field(description="Mã của cổng thanh toán, khi cổng đã trả lời")
    causes: list[Literal["AMOUNT_DIFFERS", "SECOND_ANSWER", "REFERENCE_REUSED", "ALREADY_PAID", "UNEXPECTED_ANSWER", "OTHER"]] = Field(
        description="Mọi lý do phải đối soát kể từ lần chốt gần nhất")
    requested_at: ApiDateTime
    confirmed_at: ApiDateTime | None
    is_simulated: bool
    if_confirmed: IfConfirmedOut
    if_failed: IfFailedOut
    other_payouts: int = Field(description="Số lần chuyển tiền khác của cùng khoản hoàn; 0 với giao dịch thanh toán")


class PaymentBoard(BaseModel):
    items: list[PaymentBoardItem]
    total: int
    page: int
    page_size: int
