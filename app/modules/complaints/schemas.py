"""Request and response bodies for UC09 (complaints)."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.orders.schemas import RefundOut
from app.modules.refunds.schemas import StaffRefundOut
from app.shared import limits
from app.shared.limits import limited
from app.shared.types import ApiDateTime

IssueTypeName = Literal["WRONG_DESCRIPTION", "INGREDIENT", "DAMAGED", "NOT_RECEIVED", "OTHER"]
StatusName = Literal["OPEN", "NEED_EVIDENCE", "AWAITING_SELLER", "ESCALATED", "RESOLVED", "CLOSED"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ComplaintIn(_Strict):
    """The text fields of the multipart form that submits a complaint."""
    shop_order_id: int
    line_id: int | None = None
    issue_type: IssueTypeName
    description: limited(limits.COMPLAINT)


class ExplanationIn(_Strict):
    explanation: limited(limits.EXPLANATION)
    agrees: bool = Field(description="true: đồng ý với khiếu nại; false: không đồng ý. Đồng ý không tự hoàn tiền")


class NoteIn(_Strict):
    note: limited(limits.STAFF_REASON) = Field(
        description="Nội dung gửi kèm (yêu cầu bằng chứng, câu hỏi cho shop, lý do chuyển cấp…); ghi vào nhật ký và thông báo")


class ResolveIn(_Strict):
    verification: Literal["CONFIRMED", "NOT_CONFIRMED"]
    resolution: limited(limits.RESOLUTION)


class CloseIn(_Strict):
    reason: limited(limits.STAFF_REASON)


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
    refunds: list[RefundOut] = Field(description="Các khoản hoàn mở từ khiếu nại này")


class SellerComplaintOut(BuyerComplaintOut):
    """What the shop sees: no buyer name, phone or address."""
    seller_explanation: str | None
    seller_agrees: bool | None = Field(description="Lựa chọn của cửa hàng khi trả lời; null khi chưa trả lời hoặc trả lời trước 2026-12-24")
    can_answer: bool = Field(description="Cửa hàng còn trả lời được: khiếu nại OPEN hoặc AWAITING_SELLER và chưa trả lời")


class CaseBatch(BaseModel):
    batch_id: int
    batch_code: str
    expiry_date: date
    quantity: int
    is_locked: bool


class CaseLine(BaseModel):
    line_id: int
    product_id: int
    product_name: str
    quantity: int
    unit_price: int
    batches: list[CaseBatch] = Field(description="Lô đã xuất cho dòng hàng này")


class CaseOrder(BaseModel):
    order_id: int
    placed_at: ApiDateTime
    payment_method: str
    fulfillment_type: str
    goods_total: int
    delivery_fee: int
    lines: list[CaseLine]


class CaseEvent(BaseModel):
    at: ApiDateTime
    actor: Literal["BUYER", "SELLER", "STAFF", "SYSTEM", "PARTNER"]
    actor_name: str | None = Field(description="Tên nhân viên hoặc cửa hàng; người mua không nêu tên")
    subject: Literal["COMPLAINT", "REFUND"]
    action: str
    status: str | None = Field(description="Trạng thái sau thao tác, nếu có đổi")
    note: str | None
    amount: int | None


class CaseViewer(BaseModel):
    """What the staff member reading the case may do; the page shows only these actions."""
    staff_id: int
    can_handle: bool = Field(description="COMPLAINT_HANDLE")
    can_decide_refund: bool = Field(description="REFUND_APPROVE")
    refund_limit: int | None = Field(description="Hạn mức duyệt hoàn tiền; null = không giới hạn (chỉ có nghĩa khi can_decide_refund)")
    can_settle_payout: bool = Field(description="Máy chủ demo và có PAYMENT_RECONCILE: giả lập kết quả chuyển tiền")


class CaseMeasure(BaseModel):
    """A measure that is waiting or in force on the product complained about (or on one of its batches)."""
    measure_id: int
    action: Literal["HIDE_PRODUCT", "LOCK_BATCH"]
    status: str
    product_name: str
    batch_code: str | None


class StaffComplaintOut(SellerComplaintOut):
    buyer_id: int
    seller_id: int
    assigned_to: int | None
    shop_order_status: str
    product_id: int | None
    shop_name: str
    assigned_name: str | None
    assigned_active: bool | None = Field(description="false: tài khoản người phụ trách đã ngừng, người khác nhận thay được; null: chưa ai nhận")
    order: CaseOrder
    history: list[CaseEvent] = Field(description="Diễn biến của khiếu nại và các khoản hoàn, cũ nhất trước")
    refunds: list[StaffRefundOut]
    collected: int = Field(description="Số tiền đã thu của đơn shop này")
    refund_available: int = Field(description="Còn hoàn được: đã thu trừ các khoản hoàn còn hiệu lực")
    live_measures: list[CaseMeasure] = Field(description="Đề xuất hoặc biện pháp chưa kết thúc với sản phẩm bị khiếu nại; khiếu nại cả đơn: với mọi sản phẩm trong đơn")
    viewer: CaseViewer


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
    shop_name: str
    assigned_name: str | None
    assigned_active: bool | None
    seller_answered: bool
    refund_status: str | None = Field(description="Trạng thái của khoản hoàn mới nhất từ khiếu nại này")
    product_names: list[str] = Field(description="Sản phẩm bị khiếu nại; khiếu nại cả đơn thì gồm mọi sản phẩm trong đơn")
