"""Bodies for UC06: the gateway callback and the demo result."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.orders.schemas import PaymentOut

__all__ = ["CallbackIn", "DemoResultIn", "PaymentOut"]


class CallbackIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_ref: str = Field(min_length=1, max_length=64)
    gateway_ref: str = Field(min_length=1, max_length=64)
    amount: int = Field(gt=0)
    result: Literal["SUCCESS", "FAILED"]


class DemoResultIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    result: Literal["SUCCESS", "FAILED"] = Field(description="Kết quả mô phỏng; số tiền luôn lấy từ cơ sở dữ liệu")
