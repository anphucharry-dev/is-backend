"""Permission checks through STAFF_ROLE → ROLE_PERMISSION, and the append-only AUDIT_LOG."""

from decimal import Decimal

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.core.errors import Forbidden
from app.models import AuditLog
from app.shared.audit import Actor, record
from app.shared.permissions import permission_limit, require_permission
from tests.factories import create_staff, register_buyer, seed_roles


def test_require_permission_passes_through_any_role(session):
    seed_roles(session)
    staff_id = create_staff(session, "mod@san.vn", ["Moderator"])
    require_permission(session, staff_id, "SELLER_REVIEW")
    with pytest.raises(Forbidden) as exc:
        require_permission(session, staff_id, "PAYMENT_RECONCILE")
    assert exc.value.code == "PERMISSION_DENIED"


def test_administrator_has_no_moderation_permission_by_default(session):
    seed_roles(session)
    admin = create_staff(session, "admin@san.vn", ["Administrator"])
    with pytest.raises(Forbidden):
        require_permission(session, admin, "SELLER_REVIEW")


def test_refund_limit_is_500000_for_support_and_moderator_and_unlimited_with_admin_role(session):
    seed_roles(session)
    support = create_staff(session, "sp@san.vn", ["Support"])
    moderator = create_staff(session, "mod@san.vn", ["Moderator"])
    assert permission_limit(session, moderator, "REFUND_APPROVE") == Decimal(500000)
    both = create_staff(session, "sp2@san.vn", ["Support", "Administrator"])
    assert permission_limit(session, support, "REFUND_APPROVE") == Decimal(500000)
    assert permission_limit(session, both, "REFUND_APPROVE") is None  # NULL = no limit wins


def test_inactive_staff_holds_no_permission(session):
    seed_roles(session)
    staff_id = create_staff(session, "mod@san.vn", ["Moderator"], is_active=False)
    with pytest.raises(Forbidden):
        require_permission(session, staff_id, "SELLER_REVIEW")


def test_audit_row_uses_the_actor_foreign_key(session, client):
    buyer_id = register_buyer(client)["buyer_id"]
    record(session, Actor.buyer(buyer_id), "BUYER", buyer_id, "TEST", old={"a": 1}, new={"a": 2}, reason="kiểm thử")
    session.commit()
    row = session.scalars(select(AuditLog).where(AuditLog.action == "TEST")).one()
    assert (row.actor_type, row.buyer_id, row.seller_id, row.staff_id) == ("BUYER", buyer_id, None, None)
    assert row.old_value == '{"a": 1}' and row.reason == "kiểm thử"


def test_system_actor_has_no_foreign_key(session):
    record(session, Actor.system(), "SELLER", 1, "AUTO_SUSPEND")
    session.commit()
    row = session.scalars(select(AuditLog)).one()
    assert (row.actor_type, row.buyer_id, row.seller_id, row.staff_id) == ("SYSTEM", None, None, None)


def test_audit_log_is_append_only_in_the_database(session):
    record(session, Actor.system(), "SELLER", 1, "AUTO_SUSPEND")
    session.commit()
    with pytest.raises(DBAPIError, match="append-only"):
        session.execute(text("UPDATE audit_log SET action = 'X'"))
    session.rollback()
    with pytest.raises(DBAPIError, match="append-only"):
        session.execute(text("DELETE FROM audit_log"))
    session.rollback()


def test_audit_never_stores_password_hash(session, client):
    register_buyer(client)
    values = " ".join((r.old_value or "") + (r.new_value or "") for r in session.scalars(select(AuditLog)))
    assert "password" not in values and "$2b$" not in values
