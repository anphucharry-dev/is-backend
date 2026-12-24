"""One light request per area for the numbers on its tabs."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core import clock
from app.core.db import get_session
from app.core.errors import AUTH_SELLER, AUTH_STAFF, error_responses
from app.models import Seller, Staff
from app.modules.auth.deps import current_seller, current_staff
from app.modules.badges import service

router = APIRouter(tags=["tab badges"])
_S = Depends(get_session, scope="function")


@router.get("/sellers/me/badges", response_model=service.SellerBadgesOut, responses=error_responses(*AUTH_SELLER))
def seller_badges(seller: Seller = Depends(current_seller), session: Session = _S):
    """Số việc cần cửa hàng làm ngay, theo từng tab."""
    return service.for_seller(session, seller.seller_id, clock.today())


@router.get("/staff/badges", response_model=service.StaffBadgesOut, responses=error_responses(*AUTH_STAFF))
def staff_badges(staff: Staff = Depends(current_staff), session: Session = _S):
    """Số việc đang chờ nhân viên, theo từng mục menu; null khi không có quyền."""
    return service.for_staff(session, staff.staff_id, clock.today())
