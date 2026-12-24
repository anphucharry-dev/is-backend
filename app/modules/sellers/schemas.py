from datetime import date
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    BeforeValidator,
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


class CategoryStanding(BaseModel):
    """Where one category the shop ever asked for stands now."""
    category_id: int
    category_name: str
    state: Literal["GRANTED", "PENDING", "REFUSED", "NEED_MORE", "REJECTED", "NOT_HELD"] = Field(
        description="GRANTED đang được bán, PENDING đang xét, REFUSED chưa cấp, NEED_MORE hồ sơ cần bổ sung, REJECTED hồ sơ bị từ chối, "
                    "NOT_HELD từng được cấp, không còn trong phạm vi hiện tại")
    reason: str | None
    can_ask_again: bool


class SuspensionOut(BaseModel):
    decision_type: Literal["SUSPEND", "AUTO_SUSPEND"]
    reason: str
    decided_at: ApiDateTime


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
    category_standing: list[CategoryStanding]
    # Mandatory types for the business_type of the latest round with no VALID or UNCHECKED,
    # unexpired document: same rule as SubmissionOut (rules.missing_at_submission).
    missing_document_types: list[DocTypeRef]
    suspension: SuspensionOut | None = Field(description="Vì sao cửa hàng đang bị tạm dừng hoặc đình chỉ; null khi không bị")


class ScopeOut(BaseModel):
    category_id: int
    category_name: str
    scope_status: str
    reason: str | None = Field(None, description="Lý do kiểm duyệt viên ghi cho danh mục này (đọc từ nhật ký)")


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

def _blank_is_none(value):
    return None if isinstance(value, str) and not value.strip() else value


OptionalNote = Annotated[limited(limits.STAFF_REASON) | None, BeforeValidator(_blank_is_none)]


class ScopeDecisionIn(BaseModel):
    category_id: int
    status: Literal["GRANTED", "REFUSED"]
    reason: OptionalNote = Field(None, description="Bắt buộc khi REFUSED; người bán đọc được")


class DecisionIn(BaseModel):
    decision: Literal["APPROVE", "REQUEST_MORE", "REJECT"]
    reason: OptionalNote = Field(None, description="Ghi chú chung. Để trống được khi duyệt, hoặc khi có lý do ở ít nhất một danh mục; "
                                                   "máy chủ khi đó ghi câu tóm tắt quyết định")
    scopes: list[ScopeDecisionIn] | None = Field(None, description="Khi duyệt: mọi danh mục đang xin (danh mục đã cấp từ trước thì không cần). "
                                                                   "Khi yêu cầu bổ sung hoặc từ chối: chỉ các danh mục REFUSED có lý do")

    @field_validator("scopes")
    @classmethod
    def _once(cls, v):
        if v and len({s.category_id for s in v}) != len(v):
            raise ValueError("each category may appear only once")
        return v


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
