"""UC17 · who may do what (Decisions 2026-12-15 M7: #75–#77).

Every change takes the PERMISSION_MANAGE permission row FOR UPDATE first, so two administrators cannot both pass the
"somebody else still holds PERMISSION_MANAGE" check. ROLE_PERMISSION.updated_at is the version the editor opened;
the change is refused with STALE_VERSION when it moved. Permission checks read the tables on every request, so a
change takes effect at once. The ERD is frozen: history is AUDIT_LOG (entity ROLE_PERMISSION / STAFF_ROLE)."""

from datetime import datetime

from sqlalchemy import and_, distinct, func, select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.errors import Conflict, Invalid, NotFound
from app.models import Permission, Role, RolePermission, Staff, StaffRole
from app.modules.rbac import schemas
from app.shared.audit import Actor, record
from app.shared.versions import next_version

MANAGE = "PERMISSION_MANAGE"
LIMITED = "REFUND_APPROVE"


def _grant_out(code: str, g: RolePermission) -> schemas.GrantOut:
    return schemas.GrantOut(permission_code=code, max_amount=None if g.max_amount is None else int(g.max_amount), updated_at=g.updated_at)


def _role_out(session: Session, role: Role) -> schemas.RoleOut:
    rows = session.execute(
        select(Permission.permission_code, RolePermission).join(RolePermission, RolePermission.permission_id == Permission.permission_id)
        .where(RolePermission.role_id == role.role_id).order_by(Permission.permission_code)).all()
    return schemas.RoleOut(role_id=role.role_id, role_name=role.role_name, description=role.description,
                           grants=[_grant_out(code, g) for code, g in rows])


def permissions(session: Session) -> list[schemas.PermissionOut]:
    return [schemas.PermissionOut(permission_code=p.permission_code, description=p.description)
            for p in session.scalars(select(Permission).order_by(Permission.permission_code))]


def roles(session: Session) -> list[schemas.RoleOut]:
    return [_role_out(session, r) for r in session.scalars(select(Role).order_by(Role.role_id))]


def account_out(session: Session, staff: Staff) -> schemas.AccountOut:
    names = list(session.scalars(select(Role.role_name).join(StaffRole, StaffRole.role_id == Role.role_id)
                                 .where(StaffRole.staff_id == staff.staff_id).order_by(Role.role_name)))
    return schemas.AccountOut(staff_id=staff.staff_id, full_name=staff.full_name, email=staff.email, is_active=staff.is_active, roles=names)


def accounts(session: Session) -> list[schemas.AccountOut]:
    return [account_out(session, s) for s in session.scalars(select(Staff).order_by(Staff.staff_id))]


# --- helpers -----------------------------------------------------------------------------------------------------

def _gate(session: Session) -> Permission:
    """Serialises every permission change (and so the lock-out check) on the PERMISSION_MANAGE row."""
    return session.scalars(select(Permission).where(Permission.permission_code == MANAGE).with_for_update()
                           .execution_options(populate_existing=True)).one()


def _role(session: Session, role_id: int) -> Role:
    role = session.get(Role, role_id)
    if role is None:
        raise NotFound("ROLE_NOT_FOUND", "Không tìm thấy vai trò.")
    return role


def _permission(session: Session, code: str) -> Permission:
    p = session.scalars(select(Permission).where(Permission.permission_code == code)).first()
    if p is None:
        raise NotFound("PERMISSION_NOT_FOUND", "Không tìm thấy quyền.", {"permission": code})
    return p


def _stale() -> Conflict:
    return Conflict("STALE_VERSION", "Quyền này đã được người khác thay đổi sau khi bạn mở; hãy mở lại bản hiện tại và xem lại.")


def _same_version(grant: RolePermission, expected: datetime | None) -> bool:
    return expected is not None and grant.updated_at == clock.to_db(expected)


def _managers_left(session: Session, *, without_role: int | None = None, without_pair: tuple[int, int] | None = None) -> int:
    """Active staff holding PERMISSION_MANAGE once the given grant (role) or role assignment (staff, role) is gone."""
    stmt = (select(func.count(distinct(StaffRole.staff_id))).select_from(StaffRole)
            .join(Staff, Staff.staff_id == StaffRole.staff_id)
            .join(RolePermission, RolePermission.role_id == StaffRole.role_id)
            .join(Permission, Permission.permission_id == RolePermission.permission_id)
            .where(Permission.permission_code == MANAGE, Staff.is_active.is_(True)))
    if without_role is not None:
        stmt = stmt.where(StaffRole.role_id != without_role)
    if without_pair is not None:
        stmt = stmt.where(~and_(StaffRole.staff_id == without_pair[0], StaffRole.role_id == without_pair[1]))
    return session.scalar(stmt) or 0


def _last_manager() -> Conflict:
    return Conflict("LAST_PERMISSION_MANAGER", "Không thể thực hiện: sẽ không còn nhân viên đang hoạt động nào giữ quyền phân quyền.")


# --- role permissions --------------------------------------------------------------------------------------------

def put_grant(session: Session, staff_id: int, role_id: int, code: str, data: schemas.GrantIn) -> schemas.GrantOut:
    role, perm = _role(session, role_id), _permission(session, code)
    if data.max_amount is not None and (code != LIMITED or data.max_amount <= 0):
        raise Invalid("LIMIT_NOT_APPLICABLE", "Chỉ quyền duyệt hoàn tiền (REFUND_APPROVE) có hạn mức, và hạn mức phải lớn hơn 0.",
                      {"permission": code})
    _gate(session)
    grant = session.scalars(select(RolePermission).where(RolePermission.role_id == role.role_id, RolePermission.permission_id == perm.permission_id)
                            .with_for_update().execution_options(populate_existing=True)).first()
    now = clock.now()
    entity = f"{role.role_id}/{perm.permission_id}"
    if grant is None:
        if data.expected_updated_at is not None:
            raise _stale()  # it was revoked after the editor opened it
        grant = RolePermission(role_id=role.role_id, permission_id=perm.permission_id, max_amount=data.max_amount, updated_at=now)
        session.add(grant)
        session.flush()
        record(session, Actor.staff(staff_id), "ROLE_PERMISSION", entity, "GRANT", old=None,
               new={"role": role.role_name, "permission": code, "max_amount": data.max_amount}, reason=data.reason)
    else:
        if not _same_version(grant, data.expected_updated_at):
            raise _stale()
        old = None if grant.max_amount is None else int(grant.max_amount)
        grant.max_amount, grant.updated_at = data.max_amount, next_version(grant.updated_at)
        session.flush()
        record(session, Actor.staff(staff_id), "ROLE_PERMISSION", entity, "CHANGE_LIMIT", old={"max_amount": old},
               new={"max_amount": data.max_amount}, reason=data.reason)
    return _grant_out(code, grant)


def revoke_grant(session: Session, staff_id: int, role_id: int, code: str, data: schemas.RevokeIn) -> schemas.RoleOut:
    role, perm = _role(session, role_id), _permission(session, code)
    _gate(session)
    grant = session.scalars(select(RolePermission).where(RolePermission.role_id == role.role_id, RolePermission.permission_id == perm.permission_id)
                            .with_for_update().execution_options(populate_existing=True)).first()
    if grant is None:
        raise NotFound("GRANT_NOT_FOUND", "Vai trò này chưa được cấp quyền đó.", {"permission": code})
    if not _same_version(grant, data.expected_updated_at):
        raise _stale()
    if code == MANAGE and _managers_left(session, without_role=role.role_id) == 0:
        raise _last_manager()
    old = None if grant.max_amount is None else int(grant.max_amount)
    session.delete(grant)
    session.flush()
    record(session, Actor.staff(staff_id), "ROLE_PERMISSION", f"{role.role_id}/{perm.permission_id}", "REVOKE",
           old={"role": role.role_name, "permission": code, "max_amount": old}, new=None, reason=data.reason)
    return _role_out(session, role)


# --- roles of a staff member -------------------------------------------------------------------------------------

def _staff(session: Session, target_id: int) -> Staff:
    s = session.get(Staff, target_id)
    if s is None:
        raise NotFound("STAFF_NOT_FOUND", "Không tìm thấy nhân viên.")
    return s


def assign_role(session: Session, staff_id: int, target_id: int, role_id: int, reason: str) -> schemas.AccountOut:
    target, role = _staff(session, target_id), _role(session, role_id)
    _gate(session)
    if session.get(StaffRole, (target.staff_id, role.role_id)) is not None:
        raise Conflict("ROLE_ASSIGNMENT_CONFLICT", "Nhân viên đã có vai trò này.", {"role": role.role_name})
    session.add(StaffRole(staff_id=target.staff_id, role_id=role.role_id, assigned_at=clock.now()))
    session.flush()
    record(session, Actor.staff(staff_id), "STAFF_ROLE", f"{target.staff_id}/{role.role_id}", "ASSIGN", old=None,
           new={"staff_id": target.staff_id, "role": role.role_name}, reason=reason)
    return account_out(session, target)


def remove_role(session: Session, staff_id: int, target_id: int, role_id: int, reason: str) -> schemas.AccountOut:
    target, role = _staff(session, target_id), _role(session, role_id)
    _gate(session)
    link = session.get(StaffRole, (target.staff_id, role.role_id), with_for_update=True)
    if link is None:
        raise Conflict("ROLE_ASSIGNMENT_CONFLICT", "Nhân viên không có vai trò này.", {"role": role.role_name})
    grants_manage = session.scalar(select(func.count()).select_from(RolePermission).join(
        Permission, Permission.permission_id == RolePermission.permission_id)
        .where(RolePermission.role_id == role.role_id, Permission.permission_code == MANAGE))
    if grants_manage and _managers_left(session, without_pair=(target.staff_id, role.role_id)) == 0:
        raise _last_manager()
    session.delete(link)
    session.flush()
    record(session, Actor.staff(staff_id), "STAFF_ROLE", f"{target.staff_id}/{role.role_id}", "REMOVE",
           old={"staff_id": target.staff_id, "role": role.role_name}, new=None, reason=reason)
    return account_out(session, target)
