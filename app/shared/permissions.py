"""Staff permissions: STAFF → STAFF_ROLE → ROLE_PERMISSION → PERMISSION (ERD §8, Part D).
Checked inside the request's transaction, so the decision and the check see the same data."""

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import Forbidden
from app.models import Permission, Role, RolePermission, Staff, StaffRole

_UNSET = object()


def _grants(session: Session, staff_id: int, code: str) -> list[Decimal | None]:
    stmt = (
        select(RolePermission.max_amount)
        .join(StaffRole, StaffRole.role_id == RolePermission.role_id)
        .join(Permission, Permission.permission_id == RolePermission.permission_id)
        .join(Staff, Staff.staff_id == StaffRole.staff_id)
        .where(StaffRole.staff_id == staff_id, Permission.permission_code == code, Staff.is_active.is_(True))
    )
    return list(session.scalars(stmt))


def require_permission(session: Session, staff_id: int, code: str) -> None:
    if not _grants(session, staff_id, code):
        raise Forbidden("PERMISSION_DENIED", "Bạn không có quyền thực hiện thao tác này.", {"permission": code})


def has_permission(session: Session, staff_id: int, code: str) -> bool:
    return bool(_grants(session, staff_id, code))


def has_role(session: Session, staff_id: int, role_name: str) -> bool:
    return bool(session.scalar(
        select(Role.role_id).join(StaffRole, StaffRole.role_id == Role.role_id)
        .join(Staff, Staff.staff_id == StaffRole.staff_id)
        .where(StaffRole.staff_id == staff_id, Role.role_name == role_name, Staff.is_active.is_(True))))


def permission_limit(session: Session, staff_id: int, code: str) -> Decimal | None:
    """Authority limit across all the staff member's roles; NULL (no limit) wins over any amount."""
    grants = _grants(session, staff_id, code)
    if not grants:
        raise Forbidden("PERMISSION_DENIED", "Bạn không có quyền thực hiện thao tác này.", {"permission": code})
    if any(g is None for g in grants):
        return None
    return max(grants)  # type: ignore[type-var]


def staff_roles_and_permissions(session: Session, staff_id: int) -> tuple[list[str], list[str]]:
    roles = list(session.scalars(
        select(Role.role_name).join(StaffRole, StaffRole.role_id == Role.role_id).where(StaffRole.staff_id == staff_id).order_by(Role.role_name)
    ))
    perms = list(session.scalars(
        select(Permission.permission_code).distinct()
        .join(RolePermission, RolePermission.permission_id == Permission.permission_id)
        .join(StaffRole, StaffRole.role_id == RolePermission.role_id)
        .where(StaffRole.staff_id == staff_id).order_by(Permission.permission_code)
    ))
    return roles, perms
