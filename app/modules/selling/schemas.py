"""Bodies and views for UC18 · selling rights."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.shared.types import ApiDateTime, text


class ReasonIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: text(500)


class DecisionOut(BaseModel):
    decision_id: int
    decision_type: str
    staff_id: int | None
    staff_name: str | None
    trigger_document_id: int | None
    reason: str
    valid_until: date | None
    decided_at: ApiDateTime


class DocumentOut(BaseModel):
    document_id: int
    doc_type_id: int
    type_name: str
    check_status: str
    expiry_date: date | None
    is_mandatory: bool
    applies_to: Literal["SELLER", "PRODUCT"] = Field(description="Giấy của cửa hàng hay của một sản phẩm")


class MissingOut(BaseModel):
    doc_type_id: int
    type_name: str
    state: Literal["NOT_SUBMITTED", "UNCHECKED", "INVALID", "EXPIRED"]


class SellerRow(BaseModel):
    seller_id: int
    shop_name: str
    business_type: str | None
    selling_status: str
    eligible_for_restore: bool


class SellerFoundOut(BaseModel):
    seller_id: int
    shop_name: str
    email: str
    business_type: str | None
    selling_status: str
    application_status: str | None = Field(description="Trạng thái của hồ sơ mới nhất; null: chưa nộp hồ sơ")


class SellerPage(BaseModel):
    items: list[SellerFoundOut]
    total: int
    page: int
    page_size: int


class SellerActionsOut(BaseModel):
    """What the status and this person's permission allow; missing papers are listed apart."""
    suspend: bool
    restore: bool


class SellerRightsOut(SellerRow):
    application_id: int | None = Field(description="Hồ sơ mới nhất")
    application_status: str | None
    legal_name: str | None
    email: str
    registered_at: ApiDateTime
    categories: list[str]
    products_on_sale: int
    open_orders: int
    actions: SellerActionsOut
    decisions: list[DecisionOut]
    documents: list[DocumentOut]
    missing_documents: list[MissingOut]
