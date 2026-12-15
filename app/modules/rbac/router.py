"""UC17 endpoints: permissions per role and roles per staff member (permission PERMISSION_MANAGE)."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.core.errors import AUTH_STAFF, VALIDATION, error_responses
from app.models import Staff
from app.modules.auth.deps import current_staff
from app.modules.rbac import schemas, service
from app.shared.permissions import require_permission

router = APIRouter(prefix="/staff", tags=["permissions (UC17)"])
_S = Depends(get_session, scope="function")
_BASE = (*AUTH_STAFF, "PERMISSION_DENIED")
_NOT_FOUND = ("ROLE_NOT_FOUND", "PERMISSION_NOT_FOUND")


def manager(staff: Staff = Depends(current_staff), session: Session = _S) -> Staff:
    require_permission(session, staff.staff_id, service.MANAGE)
    return staff


@router.get("/permissions", response_model=list[schemas.PermissionOut], responses=error_responses(*_BASE))
def permissions(staff: Staff = Depends(manager), session: Session = _S):
    return service.permissions(session)


@router.get("/roles", response_model=list[schemas.RoleOut], responses=error_responses(*_BASE))
def roles(staff: Staff = Depends(manager), session: Session = _S):
    """Mỗi quyền đã cấp kèm hạn mức và updated_at — gửi lại updated_at đó khi sửa hoặc thu hồi."""
    return service.roles(session)


@router.put("/roles/{role_id}/permissions/{permission_code}", response_model=schemas.GrantOut,
            responses=error_responses(*_BASE, *_NOT_FOUND, "STALE_VERSION", "LIMIT_NOT_APPLICABLE", VALIDATION))
def put_grant(role_id: int, permission_code: str, body: schemas.GrantIn, staff: Staff = Depends(manager), session: Session = _S):
    """Cấp quyền (expected_updated_at = null) hoặc đổi hạn mức (gửi updated_at đã mở)."""
    return service.put_grant(session, staff.staff_id, role_id, permission_code, body)


@router.post("/roles/{role_id}/permissions/{permission_code}/revoke", response_model=schemas.RoleOut,
             responses=error_responses(*_BASE, *_NOT_FOUND, "GRANT_NOT_FOUND", "STALE_VERSION", "LAST_PERMISSION_MANAGER", VALIDATION))
def revoke_grant(role_id: int, permission_code: str, body: schemas.RevokeIn, staff: Staff = Depends(manager), session: Session = _S):
    return service.revoke_grant(session, staff.staff_id, role_id, permission_code, body)


@router.get("/accounts", response_model=list[schemas.AccountOut], responses=error_responses(*_BASE))
def accounts(staff: Staff = Depends(manager), session: Session = _S):
    return service.accounts(session)


@router.post("/accounts/{target_id}/roles/{role_id}", response_model=schemas.AccountOut,
             responses=error_responses(*_BASE, "STAFF_NOT_FOUND", "ROLE_NOT_FOUND", "ROLE_ASSIGNMENT_CONFLICT", VALIDATION))
def assign(target_id: int, role_id: int, body: schemas.ReasonIn, staff: Staff = Depends(manager), session: Session = _S):
    return service.assign_role(session, staff.staff_id, target_id, role_id, body.reason)


@router.post("/accounts/{target_id}/roles/{role_id}/remove", response_model=schemas.AccountOut,
             responses=error_responses(*_BASE, "STAFF_NOT_FOUND", "ROLE_NOT_FOUND", "ROLE_ASSIGNMENT_CONFLICT",
                                       "LAST_PERMISSION_MANAGER", VALIDATION))
def remove(target_id: int, role_id: int, body: schemas.ReasonIn, staff: Staff = Depends(manager), session: Session = _S):
    return service.remove_role(session, staff.staff_id, target_id, role_id, body.reason)
