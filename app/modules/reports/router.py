"""UC10 endpoints: work queues (WORKQUEUE_VIEW), reports (REPORT_VIEW) and the audit view (AUDIT_VIEW). Read-only."""

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core import clock
from app.core.db import get_session
from app.core.errors import AUTH_STAFF, VALIDATION, error_responses
from app.models import Staff
from app.models.enums import ActorType
from app.modules.auth.deps import current_staff
from app.modules.reports import audit_view, schemas, service
from app.shared.permissions import require_permission

router = APIRouter(prefix="/staff", tags=["work queues and reports (UC10)"])
_S = Depends(get_session, scope="function")
_BASE = (*AUTH_STAFF, "PERMISSION_DENIED")


def _needs(code: str):
    def dependency(staff: Staff = Depends(current_staff), session: Session = _S) -> Staff:
        require_permission(session, staff.staff_id, code)
        return staff
    return dependency


@router.get("/work-queues", response_model=schemas.WorkQueuesOut, responses=error_responses(*_BASE))
def work_queues(staff: Staff = Depends(_needs("WORKQUEUE_VIEW")), session: Session = _S):
    """Chỉ trả hàng đợi mà người gọi có quyền xử lý: số lượng, tối đa 10 mã cũ nhất, và những việc họ làm được ngay."""
    return service.work_queues(session, staff.staff_id, clock.today())


@router.get("/reports/overview", response_model=schemas.OverviewOut, responses=error_responses(*_BASE, "INVALID_PERIOD", VALIDATION))
def overview(date_from: date = Query(alias="from"), date_to: date = Query(alias="to"),
             staff: Staff = Depends(_needs("REPORT_VIEW")), session: Session = _S):
    """Số đơn, giá trị hàng bán, đơn bị hủy, hoàn tiền theo trạng thái; đơn ONLINE chưa thanh toán tách riêng (pending_payment)."""
    return service.overview(session, date_from, date_to)


@router.get("/reports/daily", response_model=schemas.DailyOut, responses=error_responses(*_BASE, "INVALID_PERIOD", VALIDATION))
def daily(date_from: date = Query(alias="from"), date_to: date = Query(alias="to"),
          staff: Staff = Depends(_needs("REPORT_VIEW")), session: Session = _S):
    """Các số của /reports/overview theo từng ngày (giờ Việt Nam); cộng lại đúng bằng tổng."""
    return service.daily(session, date_from, date_to)


@router.get("/reports/sellers", response_model=list[schemas.ShopReport], responses=error_responses(*_BASE, "INVALID_PERIOD", VALIDATION))
def sellers(date_from: date = Query(alias="from"), date_to: date = Query(alias="to"),
            staff: Staff = Depends(_needs("REPORT_VIEW")), session: Session = _S):
    """Mỗi shop: đúng hạn / có hẹn (kèm mẫu số), hủy do shop, khiếu nại đã xác minh. Thiếu dữ liệu → null."""
    return service.sellers(session, date_from, date_to)


@router.get("/audit-log", response_model=schemas.AuditPage, responses=error_responses(*_BASE, VALIDATION))
def audit_log(entity_name: str | None = None, entity_id: str | None = None, action: str | None = None, staff_id: int | None = None,
              date_from: date | None = Query(None, alias="from"), date_to: date | None = Query(None, alias="to"),
              page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
              staff: Staff = Depends(_needs("AUDIT_VIEW")), session: Session = _S):
    """Nhật ký nghiệp vụ, mới nhất trước. Chỉ đọc. Giá trị riêng tư trong old_value / new_value là "(đã ẩn)"."""
    return service.audit(session, entity_name=entity_name, entity_id=entity_id, action=action, staff_id=staff_id,
                         start=date_from, end=date_to, page=page, page_size=page_size)


@router.get("/audit-log/view", response_model=schemas.AuditViewPage, responses=error_responses(*_BASE, VALIDATION))
def audit_log_view(staff_id: int | None = None, actor_type: ActorType | None = None, kind: str | None = Query(None, max_length=50),
                   date_from: date | None = Query(None, alias="from"), date_to: date | None = Query(None, alias="to"),
                   page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=50),
                   staff: Staff = Depends(_needs("AUDIT_VIEW")), session: Session = _S):
    """Nhật ký kèm tên người làm và tên đối tượng. `kind` là entity_name. Người mua chỉ hiện dưới dạng số."""
    return audit_view.view(session, staff_id=staff_id, actor_type=actor_type, kind=kind, start=date_from, end=date_to, page=page, page_size=page_size)


@router.get("/audit-log/people", response_model=list[schemas.AuditPerson], responses=error_responses(*_BASE))
def audit_log_people(staff: Staff = Depends(_needs("AUDIT_VIEW")), session: Session = _S):
    """Để lọc nhật ký theo nhân viên, kể cả người đã nghỉ."""
    return audit_view.people(session)
