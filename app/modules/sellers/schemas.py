from datetime import date
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.models.enums import BusinessType
from app.shared import limits
from app.shared.limits import limited
from app.shared.types import ApiDateTime, Email, Password, Phone, text

TaxCode = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\d{10}(-\d{3})?$")]
IdNumber = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\d{9}(\d{3})?$")]


class SellerAccountIn(BaseModel):
    shop_name: text(100)
    email: Email
    password: Password
    phone: Phone
    pickup_address: text(255)


class ApplicationIn(BaseModel):
    legal_name: text(150)
    tax_code: TaxCode
    business_type: BusinessType
    business_address: text(255)
    representative_name: text(100)
    representative_id_no: IdNumber
    attp_exempt_basis: text(255) | None = None
    category_ids: list[int] = Field(min_length=1)

    @field_validator("category_ids")
    @classmethod
    def _unique(cls, v: list[int]) -> list[int]:
        return list(dict.fromkeys(v))


class DocumentIn(BaseModel):
    doc_type_id: int
    document_no: text(50) | None = None
    issuer: text(150)
    issue_date: date
    expiry_date: date | None = None
    review_due_date: date | None = None
    file_index: int = Field(ge=0)


class SellerRegisterIn(BaseModel):
    account: SellerAccountIn
    application: ApplicationIn
    documents: list[DocumentIn] = []


class RoundSubmitIn(BaseModel):
    application: ApplicationIn
    documents: list[DocumentIn] = []


class DocTypeRef(BaseModel):
    doc_type_id: int
    type_name: str


class DocumentNeed(BaseModel):
    """A mandatory paper that still blocks approval, and why."""
    doc_type_id: int
    type_name: str
    state: Literal["NOT_SUBMITTED", "UNCHECKED", "INVALID", "EXPIRED"] = Field(
        description="NOT_SUBMITTED chưa nộp, UNCHECKED chưa kiểm tra, INVALID không hợp lệ, EXPIRED hết hạn")


class SubmissionOut(BaseModel):
    seller_id: int
    application_id: int
    round_no: int
    selling_status: str
    missing_document_types: list[DocTypeRef]


class CategoryRef(BaseModel):
    category_id: int
    category_name: str


class SellerMeOut(BaseModel):
    seller_id: int
    shop_name: str
    email: str
    phone: str
    pickup_address: str
    legal_name: str | None
    tax_code: str | None
    business_type: str | None
    representative_name: str | None
    selling_status: str
    registered_at: ApiDateTime
    granted_categories: list[CategoryRef]
    # Mandatory types for the business_type of the latest round with no VALID or UNCHECKED,
    # unexpired document: same rule as SubmissionOut (rules.missing_at_submission).
    missing_document_types: list[DocTypeRef]


class ScopeOut(BaseModel):
    category_id: int
    category_name: str
    scope_status: str


class DecisionOut(BaseModel):
    decision_type: str
    reason: str
    decided_at: ApiDateTime
    valid_until: date | None = None


class ApplicationOut(BaseModel):
    application_id: int
    round_no: int
    status: str
    submitted_at: ApiDateTime
    legal_name: str
    tax_code: str
    business_type: str
    business_address: str
    representative_name: str
    attp_exempt_basis: str | None
    scopes: list[ScopeOut]
    decisions: list[DecisionOut]


class DocumentOut(BaseModel):
    document_id: int
    doc_type_id: int
    type_name: str
    application_id: int | None
    document_no: str | None
    issuer: str
    issue_date: date
    expiry_date: date | None
    review_due_date: date | None
    file_url: str
    check_status: str
    checked_at: ApiDateTime | None
    verify_source: str | None
    check_reason: str | None = Field(None, description="Lý do khi INVALID")


# --- moderator side ---------------------------------------------------------------

class ScopeDecisionIn(BaseModel):
    category_id: int
    status: Literal["GRANTED", "REFUSED"]


class DecisionIn(BaseModel):
    decision: Literal["APPROVE", "REQUEST_MORE", "REJECT"]
    reason: limited(limits.STAFF_REASON)
    scopes: list[ScopeDecisionIn] | None = None


class DocumentCheckIn(BaseModel):
    result: Literal["VALID", "INVALID"]
    verify_source: text(255) | None = None
    reason: limited(limits.STAFF_REASON) | None = Field(None, description="Bắt buộc khi INVALID; ghi vào nhật ký, người bán cũng thấy")

    @model_validator(mode="after")
    def _source_for_valid(self):
        if self.result == "VALID" and not self.verify_source:
            raise ValueError("verify_source is required when result is VALID (public register looked up)")
        if self.result == "INVALID" and not self.reason:
            raise ValueError("reason is required when result is INVALID")
        return self
