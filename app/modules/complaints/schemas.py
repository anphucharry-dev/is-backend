"""Request and response bodies for UC09 (complaints)."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.shared.types import ApiDateTime

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
IssueTypeName = Literal["WRONG_DESCRIPTION", "INGREDIENT", "DAMAGED", "NOT_RECEIVED", "OTHER"]
StatusName = Literal["OPEN", "NEED_EVIDENCE", "AWAITING_SELLER", "ESCALATED", "RESOLVED", "CLOSED"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ComplaintIn(_Strict):
    """The text fields of the multipart form that submits a complaint."""
    shop_order_id: int
    line_id: int | None = None
    issue_type: IssueTypeName
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class ExplanationIn(_Strict):
    explanation: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class NoteIn(_Strict):
    note: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)] = Field(
        description="Nội dung gửi kèm (yêu cầu bằng chứng, câu hỏi cho shop, lý do chuyển cấp…); ghi vào nhật ký và thông báo")


class ResolveIn(_Strict):
    verification: Literal["CONFIRMED", "NOT_CONFIRMED"]
    resolution: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class CloseIn(_Strict):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class EvidenceOut(BaseModel):
    evidence_id: int = Field(description="Tải tệp bằng GET /complaint-evidence/{evidence_id}/file")
    submitted_by: Literal["BUYER", "SELLER", "STAFF"]
    uploaded_at: ApiDateTime


class StaffNoteOut(BaseModel):
    note: str
    action: str = Field(description="REQUEST_EVIDENCE (cho người mua), ASK_SELLER (cho shop); nhân viên còn thấy ESCALATE và RESUME")
    logged_at: ApiDateTime


class BuyerComplaintOut(BaseModel):
    complaint_id: int
    tracking_code: str
    shop_order_id: int
    line_id: int | None
    issue_type: str
    description: str
    status: str
    verification: str
    resolution: str | None
    submitted_at: ApiDateTime
    resolved_at: ApiDateTime | None
    evidence: list[EvidenceOut]
    staff_notes: list[StaffNoteOut] = Field(
        description="Ghi chú của nhân viên gửi riêng cho bên này, mới nhất trước (đọc từ nhật ký; không có cột riêng)")


class SellerComplaintOut(BuyerComplaintOut):
    """What the shop sees: no buyer name, phone or address."""
    seller_explanation: str | None


class StaffComplaintOut(SellerComplaintOut):
    buyer_id: int
    seller_id: int
    assigned_to: int | None
    shop_order_status: str
    product_id: int | None


class StaffQueueItem(BaseModel):
    complaint_id: int
    tracking_code: str
    shop_order_id: int
    seller_id: int
    issue_type: str
    status: str
    verification: str
    assigned_to: int | None
    submitted_at: ApiDateTime
