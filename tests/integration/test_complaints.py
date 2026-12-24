"""UC09 · Resolve a complaint (Decisions 2026-12-15 M6a #58, #59, assignment and evidence rules)."""

import pytest
from sqlalchemy import select, update

from app.models import AuditLog, Complaint, ComplaintEvidence
from tests.order_factories import buyer
from tests.refund_factories import nobody
from tests.support_factories import (
    act,
    claim,
    complain,
    completed,
    delivered,
    line_ids,
    promise_passed,
    shipping,
    support,
)


def _make(client, session, ocr, **kw):
    """A DELIVERED order with one complaint (1 file => OPEN); returns (p, complaint dict)."""
    p = delivered(client, session, ocr)
    r = complain(client, p["hb"], p["so1"], **kw)
    assert r.status_code == 201, r.text
    return p, r.json()


def _status(session, complaint_id):
    session.expire_all()
    return session.get(Complaint, complaint_id).status


# --- submitting: eligibility, first status, files ------------------------------------------------------

def test_submit_returns_a_tracking_code_and_starts_open_with_evidence(demo_client, session, fake_ocr):
    p, c = _make(demo_client, session, fake_ocr)
    assert c["status"] == "OPEN" and c["verification"] == "UNVERIFIED" and c["shop_order_id"] == p["so1"]
    assert c["tracking_code"].startswith("KN") and len(c["tracking_code"]) <= 20
    assert len(c["evidence"]) == 1 and c["evidence"][0]["submitted_by"] == "BUYER" and "file_url" not in c["evidence"][0]
    assert c["submitted_at"].endswith("+07:00") and c["resolved_at"] is None
    assert session.scalar(select(AuditLog.action).where(AuditLog.entity_name == "COMPLAINT", AuditLog.action == "SUBMIT"))


def test_submit_without_files_waits_for_evidence(demo_client, session, fake_ocr):
    p = delivered(demo_client, session, fake_ocr)
    r = complain(demo_client, p["hb"], p["so1"], n_files=0)
    assert r.status_code == 201 and r.json()["status"] == "NEED_EVIDENCE" and r.json()["evidence"] == []


def test_not_received_starts_open_without_files(demo_client, session, fake_ocr):
    p = delivered(demo_client, session, fake_ocr)
    r = complain(demo_client, p["hb"], p["so1"], issue_type="NOT_RECEIVED", n_files=0)
    assert r.status_code == 201 and r.json()["status"] == "OPEN"


def test_complaint_is_allowed_on_completed_orders_too(demo_client, session, fake_ocr):
    p = completed(demo_client, session, fake_ocr)
    assert complain(demo_client, p["hb"], p["so1"]).status_code == 201


def test_no_complaint_before_delivery(demo_client, session, fake_ocr):
    from tests.fulfilment_factories import placed
    p = placed(demo_client, session, fake_ocr)  # PLACED
    r = complain(demo_client, p["hb"], p["so1"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "COMPLAINT_NOT_ALLOWED"


def test_no_complaint_while_shipping_except_a_late_parcel(demo_client, session, fake_ocr):
    p = shipping(demo_client, session, fake_ocr)  # SHIPPING: only NOT_RECEIVED after promised_at
    r = complain(demo_client, p["hb"], p["so1"], issue_type="DAMAGED")
    assert r.status_code == 409 and r.json()["error"]["code"] == "COMPLAINT_NOT_ALLOWED"


def test_not_received_while_shipping_only_after_promised_at(demo_client, session, fake_ocr):
    p = shipping(demo_client, session, fake_ocr)
    r = complain(demo_client, p["hb"], p["so1"], issue_type="NOT_RECEIVED", n_files=0)
    assert r.status_code == 409 and r.json()["error"]["code"] == "COMPLAINT_NOT_ALLOWED"  # promise not yet passed
    promise_passed(session, p["shipment_id"])
    r = complain(demo_client, p["hb"], p["so1"], issue_type="NOT_RECEIVED", n_files=0)
    assert r.status_code == 201 and r.json()["status"] == "OPEN"


def test_submit_checks_ownership_and_line(demo_client, session, fake_ocr):
    p = delivered(demo_client, session, fake_ocr, q2=1)
    other, _ = buyer(demo_client, email="binh@example.com")
    r = complain(demo_client, other, p["so1"])
    assert r.status_code == 404 and r.json()["error"]["code"] == "SHOP_ORDER_NOT_FOUND"
    r = complain(demo_client, p["hb"], p["so1"], line_id=line_ids(session, p["so2"])[0])  # a line of the other shop
    assert r.status_code == 404 and r.json()["error"]["code"] == "ORDER_LINE_NOT_FOUND"
    assert complain(demo_client, p["hb"], p["so1"], line_id=p["line1"]).status_code == 201


def test_one_unfinished_complaint_per_shop_order_and_line(demo_client, session, fake_ocr):
    p, c = _make(demo_client, session, fake_ocr)
    r = complain(demo_client, p["hb"], p["so1"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "COMPLAINT_EXISTS"
    assert complain(demo_client, p["hb"], p["so1"], line_id=p["line1"]).status_code == 201  # another line key
    assert demo_client.post(f"/buyers/me/complaints/{c['complaint_id']}/withdraw", headers=p["hb"]).status_code == 200
    assert complain(demo_client, p["hb"], p["so1"]).status_code == 201  # the first one is finished


def test_file_rules_follow_documents(demo_client, session, fake_ocr):
    p = delivered(demo_client, session, fake_ocr)
    url, h = "/buyers/me/complaints", p["hb"]
    data = {"shop_order_id": str(p["so1"]), "issue_type": "DAMAGED", "description": "Hộp bị móp, rỉ nước"}
    txt = [("files", ("a.txt", b"hello", "text/plain"))]
    r = demo_client.post(url, headers=h, data=data, files=txt)
    assert r.status_code == 422 and r.json()["error"]["code"] == "BAD_FILE_TYPE"
    empty = [("files", ("a.pdf", b"", "application/pdf"))]
    r = demo_client.post(url, headers=h, data=data, files=empty)
    assert r.status_code == 422 and r.json()["error"]["code"] == "BAD_FILE_SIZE"
    six = [("files", (f"{i}.png", b"\x89PNG" + bytes([i]), "image/png")) for i in range(6)]
    r = demo_client.post(url, headers=h, data=data, files=six)
    assert r.status_code == 422 and r.json()["error"]["code"] == "TOO_MANY_FILES"
    assert demo_client.post(url, headers=h, data={**data, "issue_type": "BROKEN"}).status_code == 422
    assert demo_client.post(url, headers=h, data={**data, "description": "  "}).status_code == 422
    assert session.scalar(select(Complaint.complaint_id)) is None  # nothing was saved by the failures


# --- buyer: evidence, withdraw, own data -------------------------------------------------------------------

def test_buyer_evidence_reopens_a_need_evidence_case(demo_client, session, fake_ocr):
    p = delivered(demo_client, session, fake_ocr)
    c = complain(demo_client, p["hb"], p["so1"], n_files=0).json()
    url = f"/buyers/me/complaints/{c['complaint_id']}/evidence"
    r = demo_client.post(url, headers=p["hb"], files=[("files", ("a.png", b"\x89PNG1", "image/png"))])
    assert r.status_code == 200 and r.json()["status"] == "OPEN" and len(r.json()["evidence"]) == 1
    r = demo_client.post(url, headers=p["hb"], files=[("files", ("b.png", b"\x89PNG2", "image/png"))])
    assert r.status_code == 200 and r.json()["status"] == "OPEN" and len(r.json()["evidence"]) == 2
    assert demo_client.post(url, headers=p["hb"]).status_code == 422  # at least one file
    other, _ = buyer(demo_client, email="binh@example.com")
    r = demo_client.post(url, headers=other, files=[("files", ("c.png", b"\x89PNG3", "image/png"))])
    assert r.status_code == 404 and r.json()["error"]["code"] == "COMPLAINT_NOT_FOUND"


def test_buyer_withdraws_and_cannot_add_evidence_after(demo_client, session, fake_ocr):
    p, c = _make(demo_client, session, fake_ocr)
    base = f"/buyers/me/complaints/{c['complaint_id']}"
    r = demo_client.post(f"{base}/withdraw", headers=p["hb"])
    assert r.status_code == 200 and r.json()["status"] == "CLOSED" and r.json()["resolved_at"].endswith("+07:00")
    r = demo_client.post(f"{base}/withdraw", headers=p["hb"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "COMPLAINT_STATUS_CONFLICT"
    r = demo_client.post(f"{base}/evidence", headers=p["hb"], files=[("files", ("a.png", b"\x89PNG1", "image/png"))])
    assert r.status_code == 409 and r.json()["error"]["code"] == "COMPLAINT_STATUS_CONFLICT"


def test_buyer_sees_only_own_complaints_without_the_sellers_explanation(demo_client, session, fake_ocr):
    p, c = _make(demo_client, session, fake_ocr)
    other, _ = buyer(demo_client, email="binh@example.com")
    assert demo_client.get("/buyers/me/complaints", headers=other).json() == []
    r = demo_client.get(f"/buyers/me/complaints/{c['complaint_id']}", headers=other)
    assert r.status_code == 404 and r.json()["error"]["code"] == "COMPLAINT_NOT_FOUND"
    [mine] = demo_client.get("/buyers/me/complaints", headers=p["hb"]).json()
    assert mine["complaint_id"] == c["complaint_id"] and "seller_explanation" not in mine
    assert demo_client.get("/buyers/me/complaints", headers=p["h1"]).status_code == 403  # a seller token


# --- seller ------------------------------------------------------------------------------------------------

def test_seller_sees_only_own_shops_complaints_without_buyer_details(demo_client, session, fake_ocr):
    p, c = _make(demo_client, session, fake_ocr)
    [row] = demo_client.get("/sellers/me/complaints", headers=p["h1"]).json()
    assert row["complaint_id"] == c["complaint_id"] and row["tracking_code"] == c["tracking_code"]
    assert not {"buyer_id", "buyer_name", "phone", "ship_name", "ship_phone", "ship_address", "email"} & set(row)
    assert demo_client.get("/sellers/me/complaints", headers=p["h2"]).json() == []
    r = demo_client.get(f"/sellers/me/complaints/{c['complaint_id']}", headers=p["h2"])
    assert r.status_code == 404 and r.json()["error"]["code"] == "COMPLAINT_NOT_FOUND"
    assert demo_client.get("/sellers/me/complaints", headers=p["h1"], params={"status": "CLOSED"}).json() == []


def test_seller_answers_once_with_a_choice_asked_or_not(demo_client, session, fake_ocr):
    p, c = _make(demo_client, session, fake_ocr)
    sp = support(demo_client, session)
    cid = c["complaint_id"]
    url = f"/sellers/me/complaints/{cid}/explanation"
    assert demo_client.post(url, headers=p["h1"], data={"explanation": "Đã đóng gói kỹ"}).status_code == 422  # no choice
    assert _status(session, cid) == "OPEN"
    assert claim(demo_client, sp, cid).status_code == 200
    assert act(demo_client, sp, cid, "ask-seller").status_code == 200
    assert _status(session, cid) == "AWAITING_SELLER"
    r = demo_client.post(url, headers=p["h2"], data={"explanation": "Không phải đơn của tôi", "agrees": "false"})
    assert r.status_code == 404  # another shop
    r = demo_client.post(url, headers=p["h1"], data={"explanation": "Đã đóng gói kỹ", "agrees": "false"},
                         files=[("files", ("lo.png", b"\x89PNG9", "image/png"))])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "OPEN" and body["seller_explanation"] == "Đã đóng gói kỹ"
    assert body["seller_agrees"] is False and body["can_answer"] is False
    assert [e["submitted_by"] for e in body["evidence"]] == ["BUYER", "SELLER"]
    assert demo_client.post(url, headers=p["h1"], data={"explanation": "  ", "agrees": "true"}).status_code == 422
    r = demo_client.post(url, headers=p["h1"], data={"explanation": "Xin đổi câu trả lời", "agrees": "true"})
    assert (r.status_code, r.json()["error"]["code"]) == (409, "COMPLAINT_ALREADY_ANSWERED")
    r = act(demo_client, sp, cid, "ask-seller")  # it could not answer again
    assert (r.status_code, r.json()["error"]["code"]) == (409, "COMPLAINT_ALREADY_ANSWERED") and _status(session, cid) == "OPEN"


# --- staff: permission, queue, claim, assignee rule -------------------------------------------------------

def test_staff_endpoints_need_complaint_handle(demo_client, session, fake_ocr):
    p, c = _make(demo_client, session, fake_ocr)
    none = nobody(demo_client, session)
    for call in (lambda: demo_client.get("/staff/complaints", headers=none),
                 lambda: demo_client.get(f"/staff/complaints/{c['complaint_id']}", headers=none),
                 lambda: claim(demo_client, none, c["complaint_id"]),
                 lambda: act(demo_client, none, c["complaint_id"], "resolve")):
        r = call()
        assert r.status_code == 403 and r.json()["error"]["code"] == "PERMISSION_DENIED"
    assert demo_client.get("/staff/complaints", headers=p["hb"]).status_code == 403  # a buyer token
    assert demo_client.get("/staff/complaints").status_code == 401


def test_queue_filters_and_detail(demo_client, session, fake_ocr):
    p = delivered(demo_client, session, fake_ocr)
    c = complain(demo_client, p["hb"], p["so1"], line_id=p["line1"]).json()  # about one line, so it has a product
    sp = support(demo_client, session)
    cid = c["complaint_id"]
    [row] = demo_client.get("/staff/complaints", headers=sp).json()
    assert row["complaint_id"] == cid and row["assigned_to"] is None and row["seller_id"] == p["s1"]
    get = lambda **q: demo_client.get("/staff/complaints", headers=sp, params=q).json()  # noqa: E731
    assert [r["complaint_id"] for r in get(status="OPEN")] == [cid] and get(status="RESOLVED") == []
    assert [r["complaint_id"] for r in get(seller_id=p["s1"])] == [cid] and get(seller_id=p["s2"]) == []
    assert [r["complaint_id"] for r in get(product_id=p["p1"])] == [cid] and get(product_id=p["p2"]) == []
    assert get(assigned="NONE") != [] and get(assigned="ME") == []
    claim(demo_client, sp, cid)
    assert get(assigned="NONE") == [] and [r["complaint_id"] for r in get(assigned="ME")] == [cid]
    detail = demo_client.get(f"/staff/complaints/{cid}", headers=sp).json()
    assert detail["buyer_id"] and detail["shop_order_status"] == "DELIVERED" and detail["evidence"][0]["evidence_id"]
    assert demo_client.get("/staff/complaints/999999", headers=sp).status_code == 404


def test_claim_rules(demo_client, session, fake_ocr):
    p, c = _make(demo_client, session, fake_ocr)
    cid = c["complaint_id"]
    sp1 = support(demo_client, session)
    sp2 = support(demo_client, session, "sp2@san.vn")
    r = claim(demo_client, sp1, cid)
    assert r.status_code == 200 and r.json()["assigned_to"] is not None
    assert claim(demo_client, sp1, cid).status_code == 200  # again: nothing changes
    r = claim(demo_client, sp2, cid)
    assert r.status_code == 409 and r.json()["error"]["code"] == "COMPLAINT_ASSIGNED"
    assert session.scalar(select(AuditLog.log_id).where(AuditLog.action == "CLAIM")) is not None
    assert demo_client.post(f"/buyers/me/complaints/{cid}/withdraw", headers=p["hb"]).status_code == 200
    r = claim(demo_client, sp2, cid)  # finished case
    assert r.status_code == 409 and r.json()["error"]["code"] == "COMPLAINT_STATUS_CONFLICT"


@pytest.mark.parametrize("action", ["request-evidence", "ask-seller", "escalate", "resume", "resolve", "close"])
def test_every_action_except_claim_needs_the_assignee(demo_client, session, fake_ocr, action):
    p, c = _make(demo_client, session, fake_ocr)
    cid = c["complaint_id"]
    sp1 = support(demo_client, session)
    sp2 = support(demo_client, session, "sp2@san.vn")
    r = act(demo_client, sp1, cid, action)  # nobody is assigned yet
    assert r.status_code == 409 and r.json()["error"]["code"] == "NOT_ASSIGNEE"
    claim(demo_client, sp1, cid)
    r = act(demo_client, sp2, cid, action)  # assigned to someone else
    assert r.status_code == 409 and r.json()["error"]["code"] == "NOT_ASSIGNEE"
    assert _status(session, cid) == "OPEN"


# --- staff: the transitions -------------------------------------------------------------------------------

def test_request_evidence_ask_seller_and_resume_back_to_open(demo_client, session, fake_ocr):
    p, c = _make(demo_client, session, fake_ocr)
    cid = c["complaint_id"]
    sp = support(demo_client, session)
    claim(demo_client, sp, cid)
    assert act(demo_client, sp, cid, "resume").status_code == 409  # OPEN: nothing to resume
    assert act(demo_client, sp, cid, "request-evidence").json()["status"] == "NEED_EVIDENCE"
    assert act(demo_client, sp, cid, "ask-seller").status_code == 409  # only from OPEN
    r = act(demo_client, sp, cid, "resume")  # the buyer never answered
    assert r.status_code == 200 and r.json()["status"] == "OPEN"
    assert act(demo_client, sp, cid, "ask-seller").json()["status"] == "AWAITING_SELLER"
    assert act(demo_client, sp, cid, "request-evidence").status_code == 409
    assert act(demo_client, sp, cid, "escalate").status_code == 409  # not from AWAITING_SELLER
    r = act(demo_client, sp, cid, "resume")  # the seller never answered
    assert r.status_code == 200 and r.json()["status"] == "OPEN"
    actions = list(session.scalars(select(AuditLog.action).where(AuditLog.entity_name == "COMPLAINT", AuditLog.entity_id == str(cid))
                                   .order_by(AuditLog.log_id)))
    assert actions == ["SUBMIT", "CLAIM", "REQUEST_EVIDENCE", "RESUME", "ASK_SELLER", "RESUME"]


def test_a_note_is_required_for_the_actions_that_ask_something(demo_client, session, fake_ocr):
    p, c = _make(demo_client, session, fake_ocr)
    sp = support(demo_client, session)
    claim(demo_client, sp, c["complaint_id"])
    for action in ("request-evidence", "ask-seller", "escalate", "resume"):
        r = demo_client.post(f"/staff/complaints/{c['complaint_id']}/{action}", headers=sp, json={"note": "  "})
        assert r.status_code == 422, action
    assert demo_client.post(f"/staff/complaints/{c['complaint_id']}/close", headers=sp, json={"reason": ""}).status_code == 422


def test_escalate_then_resolve(demo_client, session, fake_ocr):
    p, c = _make(demo_client, session, fake_ocr)
    cid = c["complaint_id"]
    sp = support(demo_client, session)
    claim(demo_client, sp, cid)
    assert act(demo_client, sp, cid, "escalate").json()["status"] == "ESCALATED"
    assert act(demo_client, sp, cid, "escalate").status_code == 409
    r = act(demo_client, sp, cid, "resolve", verification="NOT_CONFIRMED", resolution="Không đủ căn cứ")
    assert r.status_code == 200 and r.json()["status"] == "RESOLVED" and r.json()["verification"] == "NOT_CONFIRMED"
    assert r.json()["resolved_at"].endswith("+07:00")


def test_resolve_needs_a_verification_result_and_a_resolution(demo_client, session, fake_ocr):
    p, c = _make(demo_client, session, fake_ocr)
    cid = c["complaint_id"]
    sp = support(demo_client, session)
    claim(demo_client, sp, cid)
    for body in ({"verification": "UNVERIFIED", "resolution": "x"}, {"verification": "CONFIRMED", "resolution": " "},
                 {"resolution": "x"}):
        assert demo_client.post(f"/staff/complaints/{cid}/resolve", headers=sp, json=body).status_code == 422
    act(demo_client, sp, cid, "request-evidence")
    assert act(demo_client, sp, cid, "resolve").status_code == 409  # NEED_EVIDENCE: not resolvable
    assert _status(session, cid) == "NEED_EVIDENCE"


def test_resolved_and_closed_cases_are_final(demo_client, session, fake_ocr):
    p, c = _make(demo_client, session, fake_ocr)
    cid = c["complaint_id"]
    sp = support(demo_client, session)
    claim(demo_client, sp, cid)
    assert act(demo_client, sp, cid, "resolve").status_code == 200
    for action in ("request-evidence", "ask-seller", "escalate", "resume", "resolve", "close"):
        r = act(demo_client, sp, cid, action)
        assert r.status_code == 409 and r.json()["error"]["code"] == "COMPLAINT_STATUS_CONFLICT", action
    assert demo_client.post(f"/buyers/me/complaints/{cid}/withdraw", headers=p["hb"]).status_code == 409
    mine = demo_client.get(f"/buyers/me/complaints/{cid}", headers=p["hb"]).json()  # the buyer sees the result
    assert mine["verification"] == "CONFIRMED" and mine["resolution"] == "Đã xác minh, hoàn tiền một phần"


def test_assignee_closes_with_a_reason(demo_client, session, fake_ocr):
    p, c = _make(demo_client, session, fake_ocr)
    cid = c["complaint_id"]
    sp = support(demo_client, session)
    claim(demo_client, sp, cid)
    r = act(demo_client, sp, cid, "close", reason="Trùng khiếu nại số 1")
    assert r.status_code == 200 and r.json()["status"] == "CLOSED"
    row = session.scalar(select(AuditLog).where(AuditLog.entity_name == "COMPLAINT", AuditLog.action == "CLOSE"))
    assert row.reason == "Trùng khiếu nại số 1" and row.staff_id is not None


# --- evidence files ----------------------------------------------------------------------------------------

def _evidence_id(session, complaint_id):
    session.expire_all()
    return session.scalar(select(ComplaintEvidence.evidence_id).where(ComplaintEvidence.complaint_id == complaint_id))


def test_evidence_is_readable_only_by_buyer_shop_and_complaint_staff(demo_client, session, fake_ocr):
    p, c = _make(demo_client, session, fake_ocr)
    ev = _evidence_id(session, c["complaint_id"])
    url = f"/complaint-evidence/{ev}/file"
    for who in (p["hb"], p["h1"]):
        r = demo_client.get(url, headers=who)
        assert r.status_code == 200 and r.content == b"%PDF-1.4 test \x00"
        assert r.headers["content-type"] == "application/pdf" and "no-store" in r.headers["cache-control"]
    sp = support(demo_client, session)
    assert demo_client.get(url, headers=sp).status_code == 200
    assert session.scalar(select(AuditLog.action).where(AuditLog.entity_name == "COMPLAINT_EVIDENCE",
                                                         AuditLog.action == "DOWNLOAD_FILE")) == "DOWNLOAD_FILE"
    other, _ = buyer(demo_client, email="binh@example.com")
    for who in (other, p["h2"]):  # another buyer, another shop: the file does not exist for them
        r = demo_client.get(url, headers=who)
        assert r.status_code == 404 and r.json()["error"]["code"] == "EVIDENCE_NOT_FOUND"
    r = demo_client.get(url, headers=nobody(demo_client, session))
    assert r.status_code == 403 and r.json()["error"]["code"] == "PERMISSION_DENIED"
    assert demo_client.get(url).status_code == 401
    assert demo_client.get("/complaint-evidence/999999/file", headers=p["hb"]).status_code == 404


def test_evidence_path_cannot_leave_the_upload_folder(demo_client, session, fake_ocr):
    p, c = _make(demo_client, session, fake_ocr)
    ev = _evidence_id(session, c["complaint_id"])
    for bad in ("/files/../../.env", "/files/..\\x.pdf", "C:/Windows/win.ini", "/etc/passwd"):
        session.execute(update(ComplaintEvidence).where(ComplaintEvidence.evidence_id == ev).values(file_url=bad))
        session.commit()
        r = demo_client.get(f"/complaint-evidence/{ev}/file", headers=p["hb"])
        assert r.status_code == 404 and r.json()["error"]["code"] == "FILE_NOT_FOUND", bad


# --- staff notes addressed to a party (read from AUDIT_LOG; the ERD has no column) -----------------------

def _notes_case(demo_client, session, fake_ocr):
    p, c = _make(demo_client, session, fake_ocr)
    cid = c["complaint_id"]
    sp = support(demo_client, session)
    claim(demo_client, sp, cid)
    act(demo_client, sp, cid, "request-evidence", note="Chụp rõ tem nhãn")
    act(demo_client, sp, cid, "resume", note="NỘI BỘ: người mua chưa trả lời")
    act(demo_client, sp, cid, "ask-seller", note="Giải trình lô L1")
    act(demo_client, sp, cid, "resume", note="NỘI BỘ: shop chưa trả lời")
    act(demo_client, sp, cid, "request-evidence", note="Chụp thêm mặt sau")
    act(demo_client, sp, cid, "resume", note="NỘI BỘ: vẫn chưa có")
    act(demo_client, sp, cid, "escalate", note="NỘI BỘ: chuyển quản trị")
    return p, cid, sp


def test_buyer_sees_only_the_request_evidence_notes_newest_first(demo_client, session, fake_ocr):
    p, cid, _ = _notes_case(demo_client, session, fake_ocr)
    body = demo_client.get(f"/buyers/me/complaints/{cid}", headers=p["hb"]).json()
    assert [n["note"] for n in body["staff_notes"]] == ["Chụp thêm mặt sau", "Chụp rõ tem nhãn"]
    assert all(n["logged_at"].endswith("+07:00") for n in body["staff_notes"])
    assert "NỘI BỘ" not in str(body) and "Giải trình lô" not in str(body)
    assert [n["note"] for n in demo_client.get("/buyers/me/complaints", headers=p["hb"]).json()[0]["staff_notes"]] == \
        ["Chụp thêm mặt sau", "Chụp rõ tem nhãn"]


def test_seller_sees_only_the_ask_seller_notes_and_staff_see_all(demo_client, session, fake_ocr):
    p, cid, sp = _notes_case(demo_client, session, fake_ocr)
    body = demo_client.get(f"/sellers/me/complaints/{cid}", headers=p["h1"]).json()
    assert [n["note"] for n in body["staff_notes"]] == ["Giải trình lô L1"]
    assert body["staff_notes"][0]["logged_at"].endswith("+07:00")
    assert "NỘI BỘ" not in str(body) and "Chụp" not in str(body)
    staff_body = demo_client.get(f"/staff/complaints/{cid}", headers=sp).json()
    assert [n["action"] for n in staff_body["staff_notes"]] == [
        "ESCALATE", "RESUME", "REQUEST_EVIDENCE", "RESUME", "ASK_SELLER", "RESUME", "REQUEST_EVIDENCE"]
