"""Bodies and views for UC18 · selling rights."""

from datetime import date

from pydantic import BaseModel, ConfigDict

from app.shared.types import ApiDateTime, text


class ReasonIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: text(500)


class DecisionOut(BaseModel):
    decision_id: int
    decision_type: str
    staff_id: int | None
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


class MissingOut(BaseModel):
    doc_type_id: int
    type_name: str


class SellerRow(BaseModel):
    seller_id: int
    shop_name: str
    business_type: str | None
    selling_status: str
    eligible_for_restore: bool


class SellerRightsOut(SellerRow):
    legal_name: str | None
    decisions: list[DecisionOut]
    documents: list[DocumentOut]
    missing_documents: list[MissingOut]
