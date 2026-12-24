"""UC17 · permissions and roles (Decisions 2026-12-15 M7: #75–#77). Every change needs PERMISSION_MANAGE, a reason and
the version (updated_at) the administrator opened; each is written to AUDIT_LOG; the last holder of PERMISSION_MANAGE
cannot be removed. Also: the two M6b shortcuts are real permissions now (PAYMENT_RECONCILE, MEASURE_ESCALATED)."""

import time
from pathlib import Path

from sqlalchemy import func, select

from app.core import clock
from app.core.errors import AppError
from app.models import AuditLog, Role, Staff, StaffRole
from app.modules.rbac import service as rbac
from tests.factories import create_staff
from tests.integration.test_concurrency import _run_together
from tests.order_factories import market
from tests.product_factories import product_reference, staff_headers

ADMIN, MOD, SUP = "admin@san.vn", "mod@san.vn", "sp@san.vn"


def setup(client, session):
    product_reference(session)
    return {k: staff_headers(client, e) for k, e in (("ad", ADMIN), ("mo", MOD), ("sp", SUP))}


def role_id(session, name: str) -> int:
    return session.scalar(select(Role.role_id).where(Role.role_name == name))


def staff_id(session, email: str) -> int:
    return session.scalar(select(Staff.staff_id).where(Staff.email == email))


def roles(client, h) -> dict[str, dict]:
    r = client.get("/staff/roles", headers=h)
    assert r.status_code == 200, r.text
    return {x["role_name"]: x for x in r.json()}


def grant_of(client, h, role: str, code: str) -> dict | None:
    return next((g for g in roles(client, h)[role]["grants"] if g["permission_code"] == code), None)


def put(client, h, rid: int, code: str, reason: str = "Cần cho công việc", **body):
    return client.put(f"/staff/roles/{rid}/permissions/{code}", headers=h, json={"reason": reason, **body})


def revoke(client, h, rid: int, code: str, reason: str = "Thu hồi", **body):
    return client.post(f"/staff/roles/{rid}/permissions/{code}/revoke", headers=h, json={"reason": reason, **body})


def audits(session, entity: str, action: str) -> list[AuditLog]:
    session.expire_all()
    return list(session.scalars(select(AuditLog).where(AuditLog.entity_name == entity, AuditLog.action == action)
                                .order_by(AuditLog.log_id)))


def me_permissions(client, h) -> list[str]:
    return client.get("/staff/me", headers=h).json()["permissions"]


# --- reading ---------------------------------------------------------------------------------------------

def test_catalogue_roles_and_accounts_are_listed_for_permission_manage(client, session):
    h = setup(client, session)
    perms = client.get("/staff/permissions", headers=h["ad"]).json()
    assert {"PERMISSION_MANAGE", "PAYMENT_RECONCILE", "MEASURE_ESCALATED"} <= {p["permission_code"] for p in perms}
    admin_role = roles(client, h["ad"])["Administrator"]
    assert all(g["updated_at"].endswith("+07:00") for g in admin_role["grants"]) and len(roles(client, h["ad"])) == 3
    accounts = client.get("/staff/accounts", headers=h["ad"]).json()
    assert {a["email"]: a["roles"] for a in accounts}[MOD] == ["Moderator"]


def test_nobody_without_permission_manage_can_read_or_change_anything(client, session):
    h = setup(client, session)
    rid, sid = role_id(session, "Moderator"), staff_id(session, MOD)
    for who in ("mo", "sp"):
        calls = [client.get("/staff/permissions", headers=h[who]), client.get("/staff/roles", headers=h[who]),
                 client.get("/staff/accounts", headers=h[who]), put(client, h[who], rid, "REPORT_VIEW"),
                 revoke(client, h[who], rid, "SELLER_REVIEW", expected_updated_at="2026-12-15T10:00:00+07:00"),
                 client.post(f"/staff/accounts/{sid}/roles/{rid}", headers=h[who], json={"reason": "x"}),
                 client.post(f"/staff/accounts/{sid}/roles/{rid}/remove", headers=h[who], json={"reason": "x"})]
        assert [(c.status_code, c.json()["error"]["code"]) for c in calls] == [(403, "PERMISSION_DENIED")] * 7


# --- granting, changing a limit, revoking --------------------------------------------------------------------

def test_a_granted_permission_works_at_once_and_is_audited_with_the_reason(client, session):
    h = setup(client, session)
    assert "REPORT_VIEW" not in me_permissions(client, h["mo"])
    r = put(client, h["ad"], role_id(session, "Moderator"), "REPORT_VIEW", reason="Moderator cần xem báo cáo")
    assert r.status_code == 200 and r.json()["max_amount"] is None and r.json()["updated_at"].endswith("+07:00")
    assert "REPORT_VIEW" in me_permissions(client, h["mo"])  # no new login needed
    [row] = audits(session, "ROLE_PERMISSION", "GRANT")
    assert row.reason == "Moderator cần xem báo cáo" and row.staff_id == staff_id(session, ADMIN)


def test_every_change_needs_a_reason_and_a_known_role_and_permission(client, session):
    h = setup(client, session)
    rid = role_id(session, "Moderator")
    assert put(client, h["ad"], rid, "REPORT_VIEW", reason="  ").status_code == 422
    assert client.put(f"/staff/roles/{rid}/permissions/REPORT_VIEW", headers=h["ad"], json={}).status_code == 422
    assert not audits(session, "ROLE_PERMISSION", "GRANT")
    for r, code in ((put(client, h["ad"], 999, "REPORT_VIEW"), "ROLE_NOT_FOUND"),
                    (put(client, h["ad"], rid, "NO_SUCH_CODE"), "PERMISSION_NOT_FOUND")):
        assert (r.status_code, r.json()["error"]["code"]) == (404, code)


def test_changing_a_limit_needs_the_version_the_administrator_opened(client, session, fixed_clock):
    h = setup(client, session)
    rid = role_id(session, "Support")
    opened = grant_of(client, h["ad"], "Support", "REFUND_APPROVE")
    assert opened["max_amount"] == 500000
    fixed_clock.advance(seconds=30)
    r = put(client, h["ad"], rid, "REFUND_APPROVE", max_amount=300000, expected_updated_at=opened["updated_at"])
    assert r.status_code == 200 and r.json()["max_amount"] == 300000 and r.json()["updated_at"] != opened["updated_at"]
    [row] = audits(session, "ROLE_PERMISSION", "CHANGE_LIMIT")
    assert "500000" in row.old_value and "300000" in row.new_value
    fixed_clock.advance(seconds=30)
    for body in ({"expected_updated_at": opened["updated_at"]}, {}):  # someone else changed it / no version at all
        stale = put(client, h["ad"], rid, "REFUND_APPROVE", max_amount=100000, **body)
        assert (stale.status_code, stale.json()["error"]["code"]) == (409, "STALE_VERSION")
    assert grant_of(client, h["ad"], "Support", "REFUND_APPROVE")["max_amount"] == 300000


def test_a_version_for_a_grant_that_no_longer_exists_is_stale(client, session):
    h = setup(client, session)
    r = put(client, h["ad"], role_id(session, "Moderator"), "REPORT_VIEW", expected_updated_at="2026-12-15T10:00:00+07:00")
    assert (r.status_code, r.json()["error"]["code"]) == (409, "STALE_VERSION")


def test_a_limit_is_only_for_refund_approve(client, session):
    h = setup(client, session)
    rid = role_id(session, "Moderator")
    cur = grant_of(client, h["ad"], "Moderator", "SELLER_REVIEW")
    for body in ({"max_amount": 1000}, {"max_amount": 1000, "expected_updated_at": cur["updated_at"]}):
        r = put(client, h["ad"], rid, "SELLER_REVIEW" if "expected_updated_at" in body else "REPORT_VIEW", **body)
        assert (r.status_code, r.json()["error"]["code"]) == (422, "LIMIT_NOT_APPLICABLE")
    assert put(client, h["ad"], role_id(session, "Support"), "REFUND_APPROVE", max_amount=0,
               expected_updated_at=grant_of(client, h["ad"], "Support", "REFUND_APPROVE")["updated_at"]).status_code == 422


def test_revoking_takes_effect_at_once_with_the_version_and_is_audited(client, session):
    h = setup(client, session)
    rid = role_id(session, "Support")
    g = grant_of(client, h["ad"], "Support", "MEASURE_PROPOSE")
    stale = revoke(client, h["ad"], rid, "MEASURE_PROPOSE", expected_updated_at="2020-01-01T00:00:00+07:00")
    assert (stale.status_code, stale.json()["error"]["code"]) == (409, "STALE_VERSION")
    r = revoke(client, h["ad"], rid, "MEASURE_PROPOSE", reason="Tạm dừng đề xuất", expected_updated_at=g["updated_at"])
    assert r.status_code == 200 and "MEASURE_PROPOSE" not in {x["permission_code"] for x in r.json()["grants"]}
    assert "MEASURE_PROPOSE" not in me_permissions(client, h["sp"])
    again = revoke(client, h["ad"], rid, "MEASURE_PROPOSE", expected_updated_at=g["updated_at"])
    assert (again.status_code, again.json()["error"]["code"]) == (404, "GRANT_NOT_FOUND")
    [row] = audits(session, "ROLE_PERMISSION", "REVOKE")
    assert row.reason == "Tạm dừng đề xuất"


# --- roles of a staff member -----------------------------------------------------------------------------

def test_assigning_and_removing_a_role_changes_the_staff_permissions_and_is_audited(client, session):
    h = setup(client, session)
    sid, support = staff_id(session, MOD), role_id(session, "Support")
    r = client.post(f"/staff/accounts/{sid}/roles/{support}", headers=h["ad"], json={"reason": "Trực thêm hỗ trợ"})
    assert r.status_code == 200 and r.json()["roles"] == ["Moderator", "Support"]
    assert "MEASURE_PROPOSE" in me_permissions(client, h["mo"])
    dup = client.post(f"/staff/accounts/{sid}/roles/{support}", headers=h["ad"], json={"reason": "Lại"})
    assert (dup.status_code, dup.json()["error"]["code"]) == (409, "ROLE_ASSIGNMENT_CONFLICT")
    r = client.post(f"/staff/accounts/{sid}/roles/{support}/remove", headers=h["ad"], json={"reason": "Hết ca"})
    assert r.status_code == 200 and r.json()["roles"] == ["Moderator"]
    assert "MEASURE_PROPOSE" not in me_permissions(client, h["mo"])
    assert "COMPLAINT_HANDLE" in me_permissions(client, h["mo"])  # the Moderator's own (2026-12-24)
    again = client.post(f"/staff/accounts/{sid}/roles/{support}/remove", headers=h["ad"], json={"reason": "Lại"})
    assert (again.status_code, again.json()["error"]["code"]) == (409, "ROLE_ASSIGNMENT_CONFLICT")
    assert [a.reason for a in audits(session, "STAFF_ROLE", "ASSIGN")] == ["Trực thêm hỗ trợ"]
    assert [a.reason for a in audits(session, "STAFF_ROLE", "REMOVE")] == ["Hết ca"]


def test_unknown_staff_or_role_is_404(client, session):
    h = setup(client, session)
    for path, code in ((f"/staff/accounts/999/roles/{role_id(session, 'Support')}", "STAFF_NOT_FOUND"),
                       (f"/staff/accounts/{staff_id(session, MOD)}/roles/999", "ROLE_NOT_FOUND")):
        r = client.post(path, headers=h["ad"], json={"reason": "x"})
        assert (r.status_code, r.json()["error"]["code"]) == (404, code)


# --- lock-out guard (#77) --------------------------------------------------------------------------------------

def test_the_last_holder_of_permission_manage_cannot_be_removed_by_revoking_or_by_removing_the_role(client, session):
    h = setup(client, session)
    admin_role, me = role_id(session, "Administrator"), staff_id(session, ADMIN)
    g = grant_of(client, h["ad"], "Administrator", "PERMISSION_MANAGE")
    r = revoke(client, h["ad"], admin_role, "PERMISSION_MANAGE", expected_updated_at=g["updated_at"])
    assert (r.status_code, r.json()["error"]["code"]) == (409, "LAST_PERMISSION_MANAGER")
    r = client.post(f"/staff/accounts/{me}/roles/{admin_role}/remove", headers=h["ad"], json={"reason": "Tự bỏ"})
    assert (r.status_code, r.json()["error"]["code"]) == (409, "LAST_PERMISSION_MANAGER")
    assert grant_of(client, h["ad"], "Administrator", "PERMISSION_MANAGE") and not audits(session, "ROLE_PERMISSION", "REVOKE")


def test_another_active_holder_lets_the_change_through_but_an_inactive_one_does_not_count(client, session):
    h = setup(client, session)
    admin_role, me = role_id(session, "Administrator"), staff_id(session, ADMIN)
    create_staff(session, "ad2@san.vn", ["Administrator"], is_active=False)
    r = client.post(f"/staff/accounts/{me}/roles/{admin_role}/remove", headers=h["ad"], json={"reason": "Tự bỏ"})
    assert (r.status_code, r.json()["error"]["code"]) == (409, "LAST_PERMISSION_MANAGER")  # the other admin is inactive
    create_staff(session, "ad3@san.vn", ["Administrator"])
    r = client.post(f"/staff/accounts/{me}/roles/{admin_role}/remove", headers=h["ad"], json={"reason": "Bàn giao"})
    assert r.status_code == 200 and r.json()["roles"] == []
    assert client.get("/staff/roles", headers=h["ad"]).status_code == 403  # and indeed lost the permission


def test_two_administrators_removing_themselves_at_once_leave_one(client, session, monkeypatch):
    setup(client, session)
    admin_role = role_id(session, "Administrator")
    a1, a2 = staff_id(session, ADMIN), create_staff(session, "ad2@san.vn", ["Administrator"])
    real_now = clock.now

    def slow_now():
        time.sleep(0.3)  # widens the window between the "someone else remains?" check and the commit
        return real_now()

    monkeypatch.setattr(clock, "now", slow_now)
    out = _run_together(2, lambda s, i: rbac.remove_role(s, (a1, a2)[i], (a1, a2)[i], admin_role, "Tự bỏ"))
    errors = [o for o in out if isinstance(o, AppError)]
    assert len(errors) == 1 and errors[0].code == "LAST_PERMISSION_MANAGER"
    session.expire_all()
    assert session.scalar(select(func.count()).select_from(StaffRole).where(StaffRole.role_id == admin_role)) == 1


# --- the M6b shortcuts are real permissions now (#75) ----------------------------------------------------------

def test_reconciliation_follows_payment_reconcile_not_refund_approve(client, session):
    h = setup(client, session)
    assert client.get("/staff/payments", headers=h["sp"]).status_code == 200
    assert client.get("/staff/payments", headers=h["ad"]).status_code == 200
    mod = client.get("/staff/payments", headers=h["mo"])
    assert (mod.status_code, mod.json()["error"]["details"]["permission"]) == (403, "PAYMENT_RECONCILE")
    g = grant_of(client, h["ad"], "Support", "PAYMENT_RECONCILE")
    assert revoke(client, h["ad"], role_id(session, "Support"), "PAYMENT_RECONCILE", expected_updated_at=g["updated_at"]).status_code == 200
    assert client.get("/staff/payments", headers=h["sp"]).status_code == 403  # still holds REFUND_APPROVE
    assert client.get("/staff/payments", headers=h["ad"]).status_code == 200


def test_deciding_an_escalated_measure_follows_measure_escalated_not_the_role_name(client, session, fake_ocr):
    m = market(client, session, fake_ocr)
    h = {k: staff_headers(client, e) for k, e in (("ad", ADMIN), ("sp", SUP))}
    mid = client.post("/staff/measures", headers=h["sp"], json={"action": "HIDE_PRODUCT", "product_id": m["p1"],
                                                                "reason": "Nghi ngờ nhãn sai"}).json()["measure_id"]
    assert client.post(f"/staff/measures/{mid}/apply", headers=h["sp"]).json()["status"] == "ESCALATED"
    g = grant_of(client, h["ad"], "Administrator", "MEASURE_ESCALATED")
    assert revoke(client, h["ad"], role_id(session, "Administrator"), "MEASURE_ESCALATED",
                  expected_updated_at=g["updated_at"]).status_code == 200
    r = client.post(f"/staff/measures/{mid}/apply", headers=h["ad"])  # still the Administrator role, no longer the permission
    assert (r.status_code, r.json()["error"]["details"]["permission"]) == (403, "MEASURE_ESCALATED")
    # a Support staff member who is given the permission can decide it
    put(client, h["ad"], role_id(session, "Support"), "MEASURE_ESCALATED")
    assert client.post(f"/staff/measures/{mid}/apply", headers=h["sp"]).json()["status"] == "APPLIED"


def test_no_role_name_is_checked_in_the_code():
    root = Path(__file__).resolve().parents[2] / "app"
    offenders = [str(p.relative_to(root)) for p in root.rglob("*.py")
                 if "has_role" in p.read_text(encoding="utf-8") or '== "Administrator"' in p.read_text(encoding="utf-8")]
    assert offenders == []
