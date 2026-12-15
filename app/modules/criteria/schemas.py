"""Bodies and views for UC17 · review criteria."""

from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from app.shared.types import ApiDateTime, text

Reason = text(500)
Requirement = Literal["NONE", "ALL", "HOUSEHOLD", "ENTERPRISE"]


class DocumentTypeOut(BaseModel):
    doc_type_id: int
    type_name: str
    applies_to: str
    seller_requirement: str
    has_expiry: bool
    updated_at: ApiDateTime


class DocumentTypeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type_name: text(100)
    applies_to: Literal["SELLER", "PRODUCT"]
    seller_requirement: Requirement
    has_expiry: bool
    reason: Reason


class DocumentTypeEdit(BaseModel):
    """applies_to cannot change once a type exists: documents of that type are already filed under it."""
    model_config = ConfigDict(extra="forbid")
    type_name: text(100)
    seller_requirement: Requirement
    has_expiry: bool
    reason: Reason
    expected_updated_at: AwareDatetime


class RequiredDocumentOut(BaseModel):
    category_id: int
    doc_type_id: int
    type_name: str
    is_mandatory: bool
    updated_at: ApiDateTime


class RequiredDocumentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_mandatory: bool
    reason: Reason
    expected_updated_at: AwareDatetime | None = Field(None, description="null khi đặt mới; updated_at đã mở khi sửa")


class RequiredDocumentRemove(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: Reason
    expected_updated_at: AwareDatetime


class AvoidItemAdminOut(BaseModel):
    avoid_item_id: int
    item_name: str
    is_animal_product: bool
    is_mandatory: bool
    is_active: bool


class AvoidItemCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    item_name: text(50)
    is_animal_product: bool
    is_mandatory: bool
    reason: Reason
    confirm_impact: bool = Field(False, description="true để áp dụng khi lần gọi trước trả IMPACT_CONFIRM_REQUIRED")


class AvoidItemEdit(BaseModel):
    """Only the fields sent change. There is no delete: is_active = false retires an item (no updated_at, ERD frozen)."""
    model_config = ConfigDict(extra="forbid")
    item_name: text(50) | None = None
    is_animal_product: bool | None = None
    is_mandatory: bool | None = None
    is_active: bool | None = None
    reason: Reason
    confirm_impact: bool = False

    @model_validator(mode="after")
    def _something_changes(self):
        if all(v is None for v in (self.item_name, self.is_animal_product, self.is_mandatory, self.is_active)):
            raise ValueError("Cần ít nhất một trường để sửa")
        return self
