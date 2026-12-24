"""UC15 endpoints: refunds opened from a complaint, the approval queue and the buyer's own refunds."""

from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.core.errors import AUTH_BUYER, AUTH_STAFF, VALIDATION, error_responses
from app.models import Buyer, Staff
from app.modules.auth.deps import current_buyer, current_staff
from app.modules.refunds import board_schemas, desk, schemas, service
from app.shared.permissions import require_permission

buyer_router = APIRouter(prefix="/buyers/me", tags=["refunds (UC15) buyer"])
staff_router = APIRouter(prefix="/staff", tags=["refunds (UC15) support"])
_S = Depends(get_session, scope="function")
_STATUS = Query(None, pattern="^(UNDER_REVIEW|ESCALATED|APPROVED|REJECTED|COMPLETED|FAILED)$")


def refund_staff(staff: Staff = Depends(current_staff), session: Session = _S) -> Staff:
    require_permission(session, staff.staff_id, "REFUND_APPROVE")
    return staff


def complaint_handler(staff: Staff = Depends(current_staff), session: Session = _S) -> Staff:
    require_permission(session, staff.staff_id, "COMPLAINT_HANDLE")
    return staff


@buyer_router.get("/refunds", response_model=list[schemas.RefundOut], responses=error_responses(*AUTH_BUYER))
def my_refunds(buyer: Buyer = Depends(current_buyer), session: Session = _S):
    return service.list_for_buyer(session, buyer.buyer_id)


@buyer_router.get("/refunds/{refund_id}", response_model=schemas.RefundOut,
                  responses=error_responses(*AUTH_BUYER, "REFUND_NOT_FOUND", VALIDATION))
def my_refund(refund_id: int, buyer: Buyer = Depends(current_buyer), session: Session = _S):
    return service.get_for_buyer(session, buyer.buyer_id, refund_id)


@staff_router.post("/complaints/{complaint_id}/refunds", status_code=201, response_model=schemas.StaffRefundOut,
                   responses=error_responses(*AUTH_STAFF, "PERMISSION_DENIED", "COMPLAINT_NOT_FOUND", "NOT_ASSIGNEE",
                                             "COMPLAINT_STATUS_CONFLICT", "REFUND_EXCEEDS_COLLECTED", VALIDATION))
def open_refund(complaint_id: int, body: schemas.OpenRefundIn, staff: Staff = Depends(complaint_handler), session: Session = _S):
    """Nhân viên đang phụ trách khiếu nại (OPEN, ESCALATED hoặc RESOLVED) mở một khoản hoàn cho đơn shop của khiếu nại.
    Được hoàn nhiều lần miễn tổng không vượt số đã thu."""
    return service.open_from_complaint(session, staff.staff_id, complaint_id, body.amount, body.reason)


@staff_router.get("/refunds", response_model=list[schemas.StaffRefundOut],
                  responses=error_responses(*AUTH_STAFF, "PERMISSION_DENIED", VALIDATION))
def queue(status: str | None = _STATUS, staff: Staff = Depends(refund_staff), session: Session = _S):
    return service.list_for_staff(session, status)


@staff_router.get("/refunds/board", response_model=board_schemas.RefundBoard,
                  responses=error_responses(*AUTH_STAFF, "PERMISSION_DENIED", VALIDATION))
def board(tab: Literal["todo", "moving", "done", "failed"], page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=50),
          staff: Staff = Depends(refund_staff), session: Session = _S):
    """Các khoản hoàn theo bước: cần quyết định, đang chuyển, xong, lỗi; kèm điều người đang xem được làm."""
    return desk.board(session, staff.staff_id, tab, page, page_size)


@staff_router.get("/refunds/{refund_id}", response_model=schemas.StaffRefundOut,
                  responses=error_responses(*AUTH_STAFF, "PERMISSION_DENIED", "REFUND_NOT_FOUND", VALIDATION))
def detail(refund_id: int, staff: Staff = Depends(refund_staff), session: Session = _S):
    return service.get_for_staff(session, refund_id)


@staff_router.post("/refunds/{refund_id}/approve", response_model=schemas.StaffRefundOut,
                   responses=error_responses(*AUTH_STAFF, "PERMISSION_DENIED", "REFUND_NOT_FOUND", "REFUND_STATUS_CONFLICT", VALIDATION))
def approve(refund_id: int, staff: Staff = Depends(current_staff), session: Session = _S):
    """Duyệt và chuyển tiền. Vượt hạn mức của nhân viên thì khoản hoàn chuyển ESCALATED (trả 200) để quản trị viên quyết định."""
    return service.approve(session, staff.staff_id, refund_id)


@staff_router.post("/refunds/{refund_id}/reject", response_model=schemas.StaffRefundOut,
                   responses=error_responses(*AUTH_STAFF, "PERMISSION_DENIED", "REFUND_NOT_FOUND", "REFUND_STATUS_CONFLICT", VALIDATION))
def reject(refund_id: int, body: schemas.RejectIn, staff: Staff = Depends(current_staff), session: Session = _S):
    return service.reject(session, staff.staff_id, refund_id, body.reason)


@staff_router.post("/refunds/{refund_id}/retry", response_model=schemas.StaffRefundOut,
                   responses=error_responses(*AUTH_STAFF, "PERMISSION_DENIED", "REFUND_NOT_FOUND", "REFUND_STATUS_CONFLICT",
                                             "REFUND_EXCEEDS_COLLECTED", VALIDATION))
def retry(refund_id: int, staff: Staff = Depends(current_staff), session: Session = _S):
    """Chuyển tiền lại cho khoản hoàn FAILED bằng một giao dịch REFUND mới; kiểm tra lại hạn mức số tiền."""
    return service.retry(session, staff.staff_id, refund_id)
