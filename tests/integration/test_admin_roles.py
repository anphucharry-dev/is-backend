"""Package 5 of the staff area (docs/qa/ADMIN_PLAN.md): Phân quyền. Only what goes beyond test_rbac.py: the whole matrix
after a change, a change that reaches people who are signed in, and two administrators on the same permission."""

import pytest
from sqlalchemy import select

from app.models import RolePermission
from app.modules.rbac import schemas
from app.modules.rbac import service as rbac
from tests.factories import create_staff, seed_roles
from tests.integration.test_rbac import audits, grant_of, me_permissions, put, revoke, role_id, roles, staff_id
from tests.race import in_order, refusal
from tests.refund_factories import admin, case, decide, moderator, open_refund

WHY = "Điều chỉnh theo phân công mới"


def err(r) -> tuple[int, str]:
    return r.status_code, r.json()["error"]["code"]


def matrix(client, h) -> dict[tuple[str, str], int | None]:
    """{(role, permission): limit} as the page draws it."""
    return {(name, g["permission_code"]): g["max_amount"] for name, r in roles(client, h).items() for g in r["grants"]}


def test_each_change_moves_exactly_one_cell_of_the_matrix(client, session):
    seed_roles(session)
    ad = admin(client, session)
    support, mod = role_id(session, "Support"), role_id(session, "Moderator")
    before = matrix(client, ad)
    assert ("Moderator", "AUDIT_VIEW") not in before and before[("Support", "REFUND_APPROVE")] == 500000

    assert put(client, ad, mod, "AUDIT_VIEW", reason=WHY).status_code == 200
    granted = matrix(client, ad)
    assert granted == {**before, ("Moderator", "AUDIT_VIEW"): None}

    version = grant_of(client, ad, "Support", "REFUND_APPROVE")["updated_at"]
    assert put(client, ad, support, "REFUND_APPROVE", max_amount=200000, expected_updated_at=version).status_code == 200
    lowered = matrix(client, ad)
    assert lowered == {**granted, ("Support", "REFUND_APPROVE"): 200000}

    version = grant_of(client, ad, "Support", "REFUND_APPROVE")["updated_at"]
    assert put(client, ad, support, "REFUND_APPROVE", max_amount=None, expected_updated_at=version).status_code == 200
    assert matrix(client, ad) == {**granted, ("Support", "REFUND_APPROVE"): None}  # "Không giới hạn"

    version = grant_of(client, ad, "Moderator", "AUDIT_VIEW")["updated_at"]
    assert revoke(client, ad, mod, "AUDIT_VIEW", expected_updated_at=version).status_code == 200
    assert matrix(client, ad) == {**before, ("Support", "REFUND_APPROVE"): None}
    # The history can tell each step: who, why, from what to what.
    changes = audits(session, "ROLE_PERMISSION", "CHANGE_LIMIT")
    assert [("500000" in a.old_value, "200000" in a.new_value) for a in changes] == [(True, True), (False, False)]
    assert {a.staff_id for a in changes} == {staff_id(session, "ad@san.vn")}


def test_a_new_limit_reaches_a_moderator_who_is_signed_in(demo_client, session, fake_ocr):
    c = demo_client
    k = case(c, session, fake_ocr)
    ad, mo = admin(c, session), moderator(c, session)  # both sign in once, before anything changes
    small, big, later = (open_refund(c, k["sp"], k["cid"], n).json()["refund_id"] for n in (20000, 20000, 20000))
    limit = lambda: c.get("/staff/me", headers=mo).json()["refund_limit"]  # noqa: E731
    version = lambda: grant_of(c, ad, "Moderator", "REFUND_APPROVE")["updated_at"]  # noqa: E731
    mod = role_id(session, "Moderator")
    assert put(c, ad, mod, "REFUND_APPROVE", max_amount=20000, expected_updated_at=version()).status_code == 200
    assert limit() == 20000 and decide(c, mo, small, "approve").json()["status"] == "APPROVED"  # exactly the limit is still theirs
    assert put(c, ad, mod, "REFUND_APPROVE", max_amount=19999, expected_updated_at=version()).status_code == 200
    assert limit() == 19999 and decide(c, mo, big, "approve").json()["status"] == "ESCALATED"
    assert err(decide(c, mo, big, "approve")) == (403, "PERMISSION_DENIED")
    assert revoke(c, ad, mod, "REFUND_APPROVE", expected_updated_at=version()).status_code == 200
    assert "REFUND_APPROVE" not in me_permissions(c, mo) and err(decide(c, mo, later, "approve")) == (403, "PERMISSION_DENIED")
    assert put(c, ad, mod, "REFUND_APPROVE").status_code == 200  # granted again without a limit
    assert limit() is None and decide(c, mo, later, "approve").json()["status"] == "APPROVED"


@pytest.fixture
def two(client, session):
    seed_roles(session)
    admin(client, session)
    ids = staff_id(session, "ad@san.vn"), create_staff(session, "ad2@san.vn", ["Administrator"])
    grant = lambda: session.scalars(select(RolePermission).where(  # noqa: E731
        RolePermission.role_id == support, RolePermission.max_amount.is_not(None))).one_or_none()
    support = role_id(session, "Support")
    opened = grant_of(client, admin(client, session), "Support", "REFUND_APPROVE")["updated_at"]
    session.commit()

    def change(who: int, amount: int):
        return lambda s: rbac.put_grant(s, ids[who], support, "REFUND_APPROVE", schemas.GrantIn(max_amount=amount, reason=WHY, expected_updated_at=opened))

    def take(who: int):
        return lambda s: rbac.revoke_grant(s, ids[who], support, "REFUND_APPROVE", schemas.RevokeIn(reason=WHY, expected_updated_at=opened))

    return {"ids": ids, "support": support, "grant": grant, "change": change, "take": take}


def test_two_administrators_change_the_same_limit_the_second_is_told(session, two):
    """Both opened the same version; within the same second as well, because the version always moves."""
    r = in_order(two["change"](0, 300000), two["change"](1, 100000))
    assert r.waited and refusal(r.second) == "STALE_VERSION"
    session.expire_all()
    assert int(two["grant"]().max_amount) == 300000
    assert [a.staff_id for a in audits(session, "ROLE_PERMISSION", "CHANGE_LIMIT")] == [two["ids"][0]]


@pytest.mark.parametrize("first, code", [("take", "STALE_VERSION"), ("change", "STALE_VERSION")])
def test_one_takes_a_permission_away_while_the_other_changes_it(session, two, first, code):
    change, take = two["change"](1, 100000), two["take"](0)
    r = in_order(take, change) if first == "take" else in_order(change, take)
    assert r.waited and refusal(r.second) == code
    session.expire_all()
    assert (two["grant"]() is None) == (first == "take")


def test_two_administrators_grant_the_same_new_permission(client, session, two):
    mod = role_id(session, "Moderator")
    session.commit()
    grant = lambda who: lambda s: rbac.put_grant(s, two["ids"][who], mod, "AUDIT_VIEW", schemas.GrantIn(reason=WHY))  # noqa: E731
    r = in_order(grant(0), grant(1))
    assert r.waited and refusal(r.second) == "STALE_VERSION"  # never a second row, never a 500
    assert len(audits(session, "ROLE_PERMISSION", "GRANT")) == 1


def test_two_administrators_give_the_same_person_the_same_role(client, session, two):
    who = create_staff(session, "moi@san.vn", ["Moderator"])
    session.commit()
    assign = lambda i: lambda s: rbac.assign_role(s, two["ids"][i], who, two["support"], WHY)  # noqa: E731
    r = in_order(assign(0), assign(1))
    assert r.waited and refusal(r.second) == "ROLE_ASSIGNMENT_CONFLICT"
    assert len(audits(session, "STAFF_ROLE", "ASSIGN")) == 1
