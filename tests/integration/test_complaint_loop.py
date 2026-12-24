"""The complete complaint loop (owner's decision 2026-12-24): buyer -> shop -> moderator -> refund -> everybody sees
the result; who may do and read what; the Administrator's part; the permission command for an existing database."""

from decimal import Decimal

import pytest
from sqlalchemy import select, text

from app.core.db import new_session
from app.models import AuditLog, Permission, Role, RolePermission
from tests.product_factories import staff_headers
from tests.refund_factories import (
    admin,
    collected,
    decide,
    moderator,
    nobody,
    open_refund,
    refund_result,
    reject,
)
from tests.support_factories import act, claim, complain, delivered, support

HTML = '<img src=x onerror=alert(1)><b>đậm</b> & "nháy"'


def answer(client, h, cid: int, agrees: bool = True, explanation: str = "Cửa hàng xác nhận hộp bị móp"):
    return client.post(f"/sellers/me/complaints/{cid}/explanation", headers=h, data={"explanation": explanation, "agrees": str(agrees).lower()})


def staff_case(client, h, cid: int) -> dict:
    r = client.get(f"/staff/complaints/{cid}", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def filed(client, session, ocr, **kw) -> dict:
    p = delivered(client, session, ocr)
    return {**p, "cid": complain(client, p["hb"], p["so1"], line_id=p["line1"], **kw).json()["complaint_id"], "mod": staff_headers(client)}


def test_the_whole_loop_from_the_complaint_to_the_money(demo_client, session, fake_ocr):
    c = filed(demo_client, session, fake_ocr)
    cid, mod = c["cid"], c["mod"]
    shop = answer(demo_client, c["h1"], cid).json()
    assert (shop["status"], shop["seller_agrees"], shop["can_answer"], shop["refunds"]) == ("OPEN", True, False, [])  # agreeing refunds nothing
    assert claim(demo_client, mod, cid).status_code == 200
    assert act(demo_client, mod, cid, "resolve", verification="CONFIRMED", resolution="Hộp móp, hoàn một phần").status_code == 200
    refund = open_refund(demo_client, mod, cid, 20000).json()
    approved = decide(demo_client, mod, refund["refund_id"], "approve").json()
    assert approved["status"] == "APPROVED"
    case = staff_case(demo_client, mod, cid)
    assert case["refund_available"] == case["collected"] - 20000
    # the payout result comes from the gateway; in demo mode a holder of PAYMENT_RECONCILE plays it, the Moderator does not
    assert case["viewer"]["can_settle_payout"] is False
    assert refund_result(demo_client, mod, approved["payments"][0]["txn_id"]).status_code == 403
    assert refund_result(demo_client, admin(demo_client, session), approved["payments"][0]["txn_id"]).status_code == 200
    buyer = demo_client.get(f"/buyers/me/complaints/{cid}", headers=c["hb"]).json()
    seller = demo_client.get(f"/sellers/me/complaints/{cid}", headers=c["h1"]).json()
    for view in (buyer, seller, staff_case(demo_client, mod, cid)):
        assert (view["status"], view["verification"], view["resolution"]) == ("RESOLVED", "CONFIRMED", "Hộp móp, hoàn một phần")
        assert [(r["amount"], r["status"]) for r in view["refunds"]] == [(20000, "COMPLETED")]
    assert not {"seller_explanation", "seller_agrees", "can_answer"} & set(buyer)  # open-issues #95


def test_the_staff_view_has_the_order_the_batches_and_the_history(demo_client, session, fake_ocr):
    c = filed(demo_client, session, fake_ocr)
    answer(demo_client, c["h1"], c["cid"], agrees=False)
    claim(demo_client, c["mod"], c["cid"])
    open_refund(demo_client, c["mod"], c["cid"], 5000)
    case = staff_case(demo_client, c["mod"], c["cid"])
    [line] = case["order"]["lines"]
    assert line["product_id"] == c["p1"] and sum(b["quantity"] for b in line["batches"]) == line["quantity"] and line["batches"][0]["batch_code"]
    assert case["order"]["goods_total"] == line["quantity"] * line["unit_price"]
    assert [(e["actor"], e["subject"], e["action"]) for e in case["history"]] == [
        ("BUYER", "COMPLAINT", "SUBMIT"), ("SELLER", "COMPLAINT", "EXPLAIN"), ("STAFF", "COMPLAINT", "CLAIM"), ("STAFF", "REFUND", "OPEN")]
    assert case["history"][1]["actor_name"] == case["shop_name"] and case["history"][0]["actor_name"] is None
    assert case["history"][3]["amount"] == 5000 and case["seller_agrees"] is False
    assert case["viewer"]["can_handle"] and case["viewer"]["refund_limit"] == 500000


def test_an_answer_is_refused_once_the_case_waits_for_the_buyer_or_is_finished(demo_client, session, fake_ocr):
    c = filed(demo_client, session, fake_ocr)
    claim(demo_client, c["mod"], c["cid"])
    act(demo_client, c["mod"], c["cid"], "request-evidence")
    shop = lambda: demo_client.get(f"/sellers/me/complaints/{c['cid']}", headers=c["h1"]).json()  # noqa: E731
    assert shop()["can_answer"] is False
    r = answer(demo_client, c["h1"], c["cid"])
    assert (r.status_code, r.json()["error"]["code"]) == (409, "COMPLAINT_STATUS_CONFLICT")
    act(demo_client, c["mod"], c["cid"], "resume")
    assert shop()["can_answer"] is True
    act(demo_client, c["mod"], c["cid"], "resolve")
    assert answer(demo_client, c["h1"], c["cid"]).status_code == 409 and shop()["seller_agrees"] is None


def test_above_the_limit_the_administrator_decides_from_the_same_case(demo_client, session, fake_ocr):
    c = filed(demo_client, session, fake_ocr)
    cid, mod, ad = c["cid"], c["mod"], admin(demo_client, session)
    session.query(RolePermission).filter(
        RolePermission.role_id == session.scalar(select(Role.role_id).where(Role.role_name == "Moderator")),
        RolePermission.permission_id == session.scalar(select(Permission.permission_id).where(Permission.permission_code == "REFUND_APPROVE")),
    ).update({"max_amount": 10000})
    session.commit()
    r = demo_client.get(f"/staff/complaints/{cid}", headers=ad)  # no refund yet: not the Administrator's business
    assert (r.status_code, r.json()["error"]["code"]) == (403, "PERMISSION_DENIED")
    evidence = demo_client.get(f"/buyers/me/complaints/{cid}", headers=c["hb"]).json()["evidence"][0]["evidence_id"]
    assert demo_client.get(f"/complaint-evidence/{evidence}/file", headers=ad).status_code == 403
    assert demo_client.get("/staff/complaints", headers=ad).json() == []

    claim(demo_client, mod, cid)
    rid = open_refund(demo_client, mod, cid, 20000).json()["refund_id"]
    assert decide(demo_client, mod, rid, "approve").json()["status"] == "ESCALATED"
    assert decide(demo_client, mod, rid, "approve").status_code == 403 and reject(demo_client, mod, rid).status_code == 403
    [row] = demo_client.get("/staff/complaints", headers=ad, params={"todo": True}).json()
    assert (row["complaint_id"], row["refund_status"], row["seller_answered"]) == (cid, "ESCALATED", False)
    case = staff_case(demo_client, ad, cid)
    assert case["viewer"] == {"staff_id": case["viewer"]["staff_id"], "can_handle": False, "can_decide_refund": True, "refund_limit": None,
                              "can_settle_payout": True}
    assert demo_client.get(f"/complaint-evidence/{evidence}/file", headers=ad).status_code == 200
    for step in ("claim", "request-evidence", "ask-seller", "escalate", "resume", "resolve", "close"):  # deciding the case stays with COMPLAINT_HANDLE
        r = claim(demo_client, ad, cid) if step == "claim" else act(demo_client, ad, cid, step)
        assert r.status_code == 403, step
    assert open_refund(demo_client, ad, cid, 1000).status_code == 403
    assert decide(demo_client, ad, rid, "approve").json()["status"] == "APPROVED"


def test_a_proposal_stays_within_what_is_left(demo_client, session, fake_ocr):
    c = filed(demo_client, session, fake_ocr)
    claim(demo_client, c["mod"], c["cid"])
    total = collected(demo_client, c)
    assert open_refund(demo_client, c["mod"], c["cid"], total - 1000).status_code == 201
    assert staff_case(demo_client, c["mod"], c["cid"])["refund_available"] == 1000
    r = open_refund(demo_client, c["mod"], c["cid"], 1001)
    assert (r.status_code, r.json()["error"]["details"]["available"]) == (409, 1000)


def test_two_staff_on_one_case_and_support_keeps_its_rights(demo_client, session, fake_ocr):
    c = filed(demo_client, session, fake_ocr)
    sp, other = support(demo_client, session), moderator(demo_client, session)
    assert claim(demo_client, sp, c["cid"]).status_code == 200
    r = claim(demo_client, other, c["cid"])
    assert (r.status_code, r.json()["error"]["code"]) == (409, "COMPLAINT_ASSIGNED")
    for step in ("request-evidence", "ask-seller", "escalate", "resolve", "close"):
        assert act(demo_client, other, c["cid"], step).json()["error"]["code"] == "NOT_ASSIGNEE"
    assert open_refund(demo_client, other, c["cid"], 1000).json()["error"]["code"] == "NOT_ASSIGNEE"
    assert staff_case(demo_client, other, c["cid"])["assigned_name"] == "sp"
    assert act(demo_client, sp, c["cid"], "resolve").status_code == 200


def test_who_may_not_enter(demo_client, session, fake_ocr):
    c = filed(demo_client, session, fake_ocr)
    assert answer(demo_client, c["h2"], c["cid"]).status_code == 404
    assert demo_client.get(f"/sellers/me/complaints/{c['cid']}", headers=c["h2"]).status_code == 404
    for h in (c["hb"], c["mod"]):
        assert answer(demo_client, h, c["cid"]).status_code == 403
    none = nobody(demo_client, session)
    for h, code in ((none, 403), (c["h1"], 403), (c["hb"], 403)):
        assert demo_client.get(f"/staff/complaints/{c['cid']}", headers=h).status_code == code
        assert demo_client.get("/staff/complaints", headers=h).status_code == code


def test_html_comes_back_as_the_same_text_everywhere(demo_client, session, fake_ocr):
    c = filed(demo_client, session, fake_ocr, description=HTML)
    cid, mod = c["cid"], c["mod"]
    answer(demo_client, c["h1"], cid, explanation=HTML)
    claim(demo_client, mod, cid)
    act(demo_client, mod, cid, "escalate", note=HTML)
    act(demo_client, mod, cid, "resolve", verification="CONFIRMED", resolution=HTML)
    rid = open_refund(demo_client, mod, cid, 1000, reason=HTML).json()["refund_id"]
    reject(demo_client, mod, rid, reason=HTML)
    case = staff_case(demo_client, mod, cid)
    assert {case["description"], case["seller_explanation"], case["resolution"], case["refunds"][0]["reason"]} == {HTML}
    assert [e["note"] for e in case["history"] if e["note"]] == [HTML] * 4


# --- the command for a database that already exists ---------------------------------------------------------

@pytest.fixture
def old_grants(session):
    """The Moderator as it was before 2026-12-24."""
    from tests.factories import seed_roles
    role = seed_roles(session)["Moderator"]
    codes = session.scalars(select(Permission.permission_id).where(Permission.permission_code.in_(["COMPLAINT_HANDLE", "REFUND_APPROVE"])))
    session.query(RolePermission).filter(RolePermission.role_id == role, RolePermission.permission_id.in_(list(codes))).delete()
    session.commit()
    return role


def _grants(role: int) -> dict:
    with new_session() as s:
        return dict(s.execute(select(Permission.permission_code, RolePermission.max_amount).join(
            RolePermission, RolePermission.permission_id == Permission.permission_id).where(
            RolePermission.role_id == role, Permission.permission_code.in_(["COMPLAINT_HANDLE", "REFUND_APPROVE"]))).tuples().all())


def test_the_grant_command_asks_adds_once_and_keeps_a_changed_limit(session, old_grants, capsys):
    from app.cli import grant_moderator_complaints
    name = session.scalar(text("SELECT DATABASE()"))
    assert grant_moderator_complaints(ask=lambda _: "sai") == 1 and _grants(old_grants) == {}
    assert grant_moderator_complaints(ask=lambda _: name) == 0
    assert _grants(old_grants) == {"COMPLAINT_HANDLE": None, "REFUND_APPROVE": Decimal(500000)}
    session.execute(text("UPDATE role_permission SET max_amount = 200000 WHERE max_amount = 500000 AND role_id = :r"), {"r": old_grants})
    session.commit()
    assert grant_moderator_complaints(ask=lambda _: name) == 0
    assert _grants(old_grants)["REFUND_APPROVE"] == Decimal(200000) and "Không có gì mới" in capsys.readouterr().out
    assert len(list(session.scalars(select(AuditLog).where(AuditLog.entity_name == "ROLE_PERMISSION")))) == 2


# --- 2026-12-24, open-issues #99 -------------------------------------------------------------------------------

def test_files_of_the_shops_answer_are_hidden_from_the_buyer(demo_client, session, fake_ocr):
    c = filed(demo_client, session, fake_ocr)
    shop = demo_client.post(f"/sellers/me/complaints/{c['cid']}/explanation", headers=c["h1"], files=[("files", ("b.png", b"\x89PNG-shop", "image/png"))],
                            data={"explanation": "Hàng nguyên vẹn khi giao đi", "agrees": "false"}).json()
    mine = next(e["evidence_id"] for e in shop["evidence"] if e["submitted_by"] == "SELLER")
    get = lambda h: demo_client.get(f"/complaint-evidence/{mine}/file", headers=h)  # noqa: E731
    hidden = get(c["hb"])
    assert (hidden.status_code, hidden.json()["error"]["code"]) == (404, "EVIDENCE_NOT_FOUND")
    assert get(c["h1"]).status_code == get(c["mod"]).status_code == 200
    for view in (demo_client.get(f"/buyers/me/complaints/{c['cid']}", headers=c["hb"]).json(),
                 demo_client.get("/buyers/me/complaints", headers=c["hb"]).json()[0]):
        assert [e["submitted_by"] for e in view["evidence"]] == ["BUYER"]
    assert {e["submitted_by"] for e in staff_case(demo_client, c["mod"], c["cid"])["evidence"]} == {"BUYER", "SELLER"}


def test_a_case_left_by_an_inactive_colleague_can_be_taken_over(demo_client, session, fake_ocr):
    from app.models import Staff
    c = filed(demo_client, session, fake_ocr)
    sp, cid = support(demo_client, session), c["cid"]
    assert claim(demo_client, sp, cid).status_code == 200
    assert claim(demo_client, c["mod"], cid).json()["error"]["code"] == "COMPLAINT_ASSIGNED"  # still active: no
    act(demo_client, sp, cid, "request-evidence")  # also while the case waits for somebody
    todo = lambda: [x["complaint_id"] for x in demo_client.get("/staff/complaints?todo=true", headers=c["mod"]).json()]  # noqa: E731
    assert todo() == [] and staff_case(demo_client, c["mod"], cid)["assigned_active"] is True
    left = session.scalars(select(Staff).where(Staff.email == "sp@san.vn")).one()
    left.is_active, left_id = False, left.staff_id
    session.commit()
    assert todo() == [cid] and staff_case(demo_client, c["mod"], cid)["assigned_active"] is False
    assert claim(demo_client, nobody(demo_client, session), cid).status_code == 403
    r = claim(demo_client, c["mod"], cid)
    assert r.status_code == 200 and r.json()["assigned_to"] == r.json()["viewer"]["staff_id"] and r.json()["assigned_active"] is True
    assert r.json()["history"][-1]["action"] == "TAKE_OVER"
    row = session.scalars(select(AuditLog).where(AuditLog.action == "TAKE_OVER")).one()
    assert str(left_id) in row.old_value and row.staff_id == r.json()["assigned_to"]
    assert act(demo_client, c["mod"], cid, "resume").status_code == 200
