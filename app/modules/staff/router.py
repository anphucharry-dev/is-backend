from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_session
from app.core.errors import AUTH_STAFF, VALIDATION, error_responses
from app.models import Staff
from app.modules.auth.deps import current_staff
from app.modules.sellers import schemas
from app.modules.staff import service
from app.shared.audit import Actor
from app.shared.permissions import permission_limit, staff_roles_and_permissions

router = APIRouter(prefix="/staff", tags=["staff (UC01 moderator)"])


class StaffMeOut(BaseModel):
    staff_id: int
    full_name: str
    email: str
    roles: list[str]
    permissions: list[str]
    refund_limit: int | None = Field(description="Hạn mức duyệt hoàn tiền; null = không giới hạn, hoặc không có REFUND_APPROVE (xem permissions)")
    demo_mode: bool = Field(description="Máy chủ chạy chế độ trình diễn: có nút mô phỏng kết quả của đối tác")


@router.get("/me", response_model=StaffMeOut, responses=error_responses(*AUTH_STAFF))
def me(staff: Staff = Depends(current_staff), session: Session = Depends(get_session, scope="function")):
    roles, perms = staff_roles_and_permissions(session, staff.staff_id)
    limit = permission_limit(session, staff.staff_id, "REFUND_APPROVE") if "REFUND_APPROVE" in perms else None
    return StaffMeOut(staff_id=staff.staff_id, full_name=staff.full_name, email=staff.email, roles=roles, permissions=perms,
                      refund_limit=None if limit is None else int(limit), demo_mode=get_settings().demo_mode)


@router.get("/seller-applications", response_model=list[service.QueueItem],
            responses=error_responses(*AUTH_STAFF, "PERMISSION_DENIED", VALIDATION))
def queue(status: str = "PENDING", staff: Staff = Depends(current_staff), session: Session = Depends(get_session, scope="function")):
    return service.queue(session, Actor.staff(staff.staff_id), status)


@router.get("/seller-applications/{application_id}", response_model=service.ApplicationDetail,
            responses=error_responses(*AUTH_STAFF, "PERMISSION_DENIED", "APPLICATION_NOT_FOUND", VALIDATION))
def detail(application_id: int, staff: Staff = Depends(current_staff), session: Session = Depends(get_session, scope="function")):
    return service.detail(session, Actor.staff(staff.staff_id), application_id)


@router.post("/seller-applications/{application_id}/decision", response_model=schemas.ApplicationOut,
             responses=error_responses(*AUTH_STAFF, "PERMISSION_DENIED", "APPLICATION_NOT_FOUND", "APPLICATION_NOT_PENDING",
                                       "MISSING_MANDATORY_DOCUMENTS", "TAX_CODE_TAKEN", "SCOPE_DECISION_REQUIRED",
                                       "NO_CATEGORY_GRANTED", "SCOPES_ONLY_ON_APPROVE", "SCOPE_REASON_REQUIRED",
                                       "DECISION_REASON_REQUIRED", "CATEGORY_ALREADY_GRANTED", VALIDATION))
def decide(application_id: int, body: schemas.DecisionIn, staff: Staff = Depends(current_staff),
           session: Session = Depends(get_session, scope="function")):
    return service.decide_application(session, Actor.staff(staff.staff_id), application_id, body)


@router.post("/documents/{document_id}/check", response_model=schemas.DocumentOut,
             responses=error_responses(*AUTH_STAFF, "PERMISSION_DENIED", "DOCUMENT_NOT_FOUND", "DOCUMENT_ALREADY_CHECKED",
                                       "DOCUMENT_EXPIRED", VALIDATION))
def check_document(document_id: int, body: schemas.DocumentCheckIn, staff: Staff = Depends(current_staff),
                   session: Session = Depends(get_session, scope="function")):
    return service.check_document(session, Actor.staff(staff.staff_id), document_id, body)
