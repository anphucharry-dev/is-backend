"""UC16 endpoints: propose, decide and lift measures (staff) and the shop's read-only view."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.core.errors import AUTH_SELLER, AUTH_STAFF, VALIDATION, Forbidden, error_responses
from app.models import Seller, Staff
from app.modules.auth.deps import current_seller, current_staff
from app.modules.measures import schemas, service
from app.shared.permissions import has_permission, require_permission

staff_router = APIRouter(prefix="/staff", tags=["problem products (UC16) support"])
seller_router = APIRouter(prefix="/sellers/me", tags=["problem products (UC16) seller"])
_S = Depends(get_session, scope="function")
_STATUS = Query(None, pattern="^(PROPOSED|ESCALATED|APPLIED|REJECTED|LIFTED)$")
_DECIDE = ("PERMISSION_DENIED", "MEASURE_NOT_FOUND", "MEASURE_STATUS_CONFLICT")


def proposer(staff: Staff = Depends(current_staff), session: Session = _S) -> Staff:
    require_permission(session, staff.staff_id, "MEASURE_PROPOSE")
    return staff


def decider(staff: Staff = Depends(current_staff), session: Session = _S) -> Staff:
    require_permission(session, staff.staff_id, "MEASURE_DECIDE")
    return staff


def reader(staff: Staff = Depends(current_staff), session: Session = _S) -> Staff:
    if not (has_permission(session, staff.staff_id, "MEASURE_PROPOSE") or has_permission(session, staff.staff_id, "MEASURE_DECIDE")):
        raise Forbidden("PERMISSION_DENIED", "Bạn không có quyền thực hiện thao tác này.", {"permission": "MEASURE_PROPOSE"})
    return staff


@staff_router.post("/measures", status_code=201, response_model=schemas.MeasureOut,
                   responses=error_responses(*AUTH_STAFF, "PERMISSION_DENIED", "PRODUCT_NOT_FOUND", "BATCH_NOT_FOUND",
                                             "COMPLAINT_NOT_FOUND", "MEASURE_EXISTS", VALIDATION))
def propose(body: schemas.ProposeIn, staff: Staff = Depends(proposer), session: Session = _S):
    """Đề xuất ẩn sản phẩm (HIDE_PRODUCT) hoặc khóa lô (LOCK_BATCH), kèm khiếu nại làm căn cứ nếu có."""
    return service.propose(session, staff.staff_id, body)


@staff_router.get("/measures", response_model=list[schemas.MeasureOut],
                  responses=error_responses(*AUTH_STAFF, "PERMISSION_DENIED", VALIDATION))
def queue(status: str | None = _STATUS, staff: Staff = Depends(reader), session: Session = _S):
    return service.list_all(session, status)


@staff_router.get("/measures/{measure_id}", response_model=schemas.MeasureOut,
                  responses=error_responses(*AUTH_STAFF, "PERMISSION_DENIED", "MEASURE_NOT_FOUND", VALIDATION))
def detail(measure_id: int, staff: Staff = Depends(reader), session: Session = _S):
    return service.get(session, measure_id)


@staff_router.get("/measures/{measure_id}/affected-orders", response_model=list[schemas.AffectedOrderOut],
                  responses=error_responses(*AUTH_STAFF, "PERMISSION_DENIED", "MEASURE_NOT_FOUND", VALIDATION))
def affected(measure_id: int, staff: Staff = Depends(reader), session: Session = _S):
    """Đơn shop đang xử lý bị ảnh hưởng. Biện pháp không tự hủy đơn hay chặn đơn đã giữ hàng (open-issues #73)."""
    return service.affected_orders(session, measure_id)


@staff_router.post("/measures/{measure_id}/apply", response_model=schemas.MeasureOut,
                   responses=error_responses(*AUTH_STAFF, *_DECIDE, VALIDATION))
def apply(measure_id: int, staff: Staff = Depends(decider), session: Session = _S):
    """Áp dụng. LOCK_BATCH có khiếu nại CONFIRMED về đúng sản phẩm thì nhân viên hỗ trợ áp dụng được; mọi trường hợp khác
    (kể cả HIDE_PRODUCT) chuyển ESCALATED (trả 200) cho quản trị viên."""
    return service.apply(session, staff.staff_id, measure_id)


@staff_router.post("/measures/{measure_id}/reject", response_model=schemas.MeasureOut,
                   responses=error_responses(*AUTH_STAFF, *_DECIDE, VALIDATION))
def reject(measure_id: int, body: schemas.ReasonIn, staff: Staff = Depends(decider), session: Session = _S):
    return service.reject(session, staff.staff_id, measure_id, body.reason)


@staff_router.post("/measures/{measure_id}/lift", response_model=schemas.MeasureOut,
                   responses=error_responses(*AUTH_STAFF, *_DECIDE, VALIDATION))
def lift(measure_id: int, body: schemas.ReasonIn, staff: Staff = Depends(decider), session: Session = _S):
    """Gỡ biện pháp đã áp dụng. Chỉ quản trị viên gỡ được HIDE_PRODUCT."""
    return service.lift(session, staff.staff_id, measure_id, body.reason)


@seller_router.get("/measures", response_model=list[schemas.MeasureOut], responses=error_responses(*AUTH_SELLER))
def my_measures(seller: Seller = Depends(current_seller), session: Session = _S):
    """Các biện pháp trên sản phẩm và lô của shop (chỉ xem)."""
    return service.for_seller(session, seller.seller_id)
