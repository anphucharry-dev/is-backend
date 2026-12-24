"""The shop's own financial report."""

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_session
from app.core.errors import AUTH_SELLER, VALIDATION, error_responses
from app.models import Seller
from app.modules.auth.deps import current_seller
from app.modules.finance import schemas, service

router = APIRouter(prefix="/sellers/me", tags=["finance report (UC10) seller"])
_S = Depends(get_session, scope="function")


@router.get("/finance", response_model=schemas.FinanceOut, responses=error_responses(*AUTH_SELLER, "INVALID_PERIOD", VALIDATION))
def finance(start: date = Query(alias="from", description="Ngày đầu (giờ Việt Nam), tính cả ngày này"),
            end: date = Query(alias="to", description="Ngày cuối, tính cả ngày này; tối đa 366 ngày"),
            seller: Seller = Depends(current_seller), session: Session = _S):
    """Doanh thu của cửa hàng trong kỳ, so với kỳ liền trước cùng độ dài. Chưa trừ giá vốn và chi phí."""
    return service.report(session, seller.seller_id, start, end, get_settings().demo_mode)
