"""Bodies for the refund page. Apart from schemas.py: they use the viewer of a complaint, whose schemas use refunds."""

from typing import Literal

from pydantic import BaseModel

from app.modules.complaints.schemas import CaseViewer
from app.modules.orders.schemas import PaymentOut, RefundOut


class RefundBoardItem(RefundOut):
    order_id: int
    shop_name: str
    source: Literal["COMPLAINT", "BUYER_CANCELLED", "SHOP_REFUSED", "DELIVERY_FAILED", "PICKUP_MISSED", "LATE_PAYMENT", "OTHER"]
    decided_by_name: str | None
    tracking_code: str | None
    product_names: list[str]
    payments: list[PaymentOut]


class RefundCounts(BaseModel):
    todo: int
    moving: int
    done: int
    failed: int


class RefundBoard(BaseModel):
    items: list[RefundBoardItem]
    total: int
    page: int
    page_size: int
    counts: RefundCounts
    viewer: CaseViewer
