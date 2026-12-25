"""UC18 endpoints: suspend and restore selling rights (permissions SELLER_SUSPEND / SELLER_RESTORE)."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core import clock
from app.core.db import get_session
from app.core.errors import AUTH_STAFF, VALIDATION, Forbidden, error_responses
from app.models import Staff
from app.modules.auth.deps import current_staff
from app.modules.selling import schemas, service
from app.shared.types import text

router = APIRouter(prefix="/staff/sellers", tags=["selling rights (UC18)"])
_S = Depends(get_session, scope="function")
_BASE = (*AUTH_STAFF, "PERMISSION_DENIED")
_STATUS = Query(None, pattern="^(PENDING|ACTIVE|TEMP_SUSPENDED|SUSPENDED|REJECTED)$")


def reader(staff: Staff = Depends(current_staff), session: Session = _S) -> Staff:
    if not service.may_read(session, staff.staff_id):
        raise Forbidden("PERMISSION_DENIED", "Bạn không có quyền thực hiện thao tác này.", {"permission": service.RESTORE_PERMISSION})
    return staff


@router.get("", response_model=list[schemas.SellerRow], responses=error_responses(*_BASE, VALIDATION))
def sellers(status: str | None = _STATUS, staff: Staff = Depends(reader), session: Session = _S):
    return service.list_sellers(session, clock.today(), status)


@router.get("/search", response_model=schemas.SellerPage, responses=error_responses(*_BASE, VALIDATION))
def search(q: text(100) | None = Query(None, description="Tên cửa hàng hoặc email"), status: str | None = _STATUS,
           page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=50),
           staff: Staff = Depends(reader), session: Session = _S):
    """Tìm cửa hàng để xem, đình chỉ hoặc khôi phục, từng trang."""
    return service.search(session, q, status, page, page_size)


@router.get("/{seller_id}", response_model=schemas.SellerRightsOut, responses=error_responses(*_BASE, "SELLER_NOT_FOUND", VALIDATION))
def seller(seller_id: int, staff: Staff = Depends(reader), session: Session = _S):
    """Hồ sơ, lịch sử quyết định, giấy tờ và danh sách giấy còn thiếu để khôi phục (UC18 bước 1)."""
    return service.detail(session, clock.today(), staff.staff_id, seller_id)


@router.post("/{seller_id}/suspend", response_model=schemas.SellerRightsOut,
             responses=error_responses(*_BASE, "SELLER_NOT_FOUND", "SELLER_STATUS_CONFLICT", VALIDATION))
def suspend(seller_id: int, body: schemas.ReasonIn, staff: Staff = Depends(current_staff), session: Session = _S):
    """Đình chỉ vĩnh viễn (SUSPENDED) từ ACTIVE hoặc TEMP_SUSPENDED. Cần SELLER_SUSPEND."""
    return service.suspend(session, staff.staff_id, seller_id, body.reason)


@router.post("/{seller_id}/restore", response_model=schemas.SellerRightsOut,
             responses=error_responses(*_BASE, "SELLER_NOT_FOUND", "SELLER_STATUS_CONFLICT", "RESTORE_NOT_ELIGIBLE", VALIDATION))
def restore(seller_id: int, body: schemas.ReasonIn, staff: Staff = Depends(current_staff), session: Session = _S):
    """TEMP_SUSPENDED → ACTIVE cần SELLER_RESTORE (kiểm duyệt viên); SUSPENDED → ACTIVE cần SELLER_SUSPEND (quản trị viên).
    Cả hai cần đủ giấy tờ bắt buộc VALID và còn hạn."""
    return service.restore(session, staff.staff_id, seller_id, body.reason)
