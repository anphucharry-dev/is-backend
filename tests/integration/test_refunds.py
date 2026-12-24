"""UC15 · Refunds: opening from a complaint, the cap, approval and escalation, payout through a REFUND
PAYMENT_TXN, gateway answers, retry (Decisions 2026-12-15 M6b: #60, #61, #65, #67, #71, #72)."""

from decimal import Decimal

from sqlalchemy import func, select

from app.integrations import payment
from app.models import AuditLog
from tests.fulfilment_factories import cancel
from tests.integration.test_payments import callback as gateway_callback
from tests.integration.test_payments import pay
from tests.refund_factories import (
    admin,
    approved,
    case,
    decide,
    moderator,
    nobody,
    open_refund,
    refund_result,
    refunds_in_db,
    reject,
    set_support_limit,
    support,
    txns_in_db,
)


def _audit(session, entity: str, entity_id: int, action: str) -> int:
    session.expire_all()
    return session.scalar(select(func.count()).select_from(AuditLog).where(
        AuditLog.entity_name == entity, AuditLog.entity_id == str(entity_id), AuditLog.action == action))


# --- opening a refund from a complaint ---------------------------------------------------------------

def test_assignee_opens_a_refund_and_the_buyer_sees_it(demo_client, session, fake_ocr):
    c = case(demo_client, session, fake_ocr)
    r = open_refund(demo_client, c["sp"], c["cid"], 20000)
    assert r.status_code == 201, r.text
    body = r.json()
    assert (body["status"], body["amount"], body["complaint_id"], body["shop_order_id"]) == ("UNDER_REVIEW", 20000, c["cid"], c["so1"])
    assert body["opened_at"].endswith("+07:00") and body["collected"] == c["total"]
    assert _audit(session, "REFUND", body["refund_id"], "OPEN") == 1
    mine = demo_client.get("/buyers/me/refunds", headers=c["hb"]).json()
    assert [(x["refund_id"], x["status"]) for x in mine] == [(body["refund_id"], "UNDER_REVIEW")]
    order = demo_client.get(f"/buyers/me/orders/{c['order']['order_id']}", headers=c["hb"]).json()
    assert [x["refund_id"] for so in order["shop_orders"] for x in so["refunds"]] == [body["refund_id"]]


def test_only_the_assignee_can_open_a_refund_and_closed_cases_cannot(demo_client, session, fake_ocr):
    c = case(demo_client, session, fake_ocr)
    other = support(demo_client, session, email="sp2@san.vn")
    r = open_refund(demo_client, other, c["cid"], 1000)
    assert (r.status_code, r.json()["error"]["code"]) == (409, "NOT_ASSIGNEE")
    assert demo_client.post(f"/staff/complaints/{c['cid']}/close", headers=c["sp"], json={"reason": "Trùng"}).status_code == 200
    r = open_refund(demo_client, c["sp"], c["cid"], 1000)
    assert (r.status_code, r.json()["error"]["code"]) == (409, "COMPLAINT_STATUS_CONFLICT")
    assert refunds_in_db(session) == []


def test_a_refund_can_follow_a_resolved_complaint(demo_client, session, fake_ocr):
    c = case(demo_client, session, fake_ocr)
    assert demo_client.post(f"/staff/complaints/{c['cid']}/resolve", headers=c["sp"],
                            json={"verification": "CONFIRMED", "resolution": "Hoàn tiền cho người mua"}).status_code == 200
    assert open_refund(demo_client, c["sp"], c["cid"], 10000).status_code == 201


def test_opening_a_refund_needs_complaint_handle_and_a_known_complaint(demo_client, session, fake_ocr):
    c = case(demo_client, session, fake_ocr)
    r = open_refund(demo_client, admin(demo_client, session), c["cid"], 1000)
    assert (r.status_code, r.json()["error"]["code"]) == (403, "PERMISSION_DENIED")
    r = open_refund(demo_client, c["sp"], 99999, 1000)
    assert (r.status_code, r.json()["error"]["code"]) == (404, "COMPLAINT_NOT_FOUND")
    r = open_refund(demo_client, c["sp"], c["cid"], 0)
    assert r.status_code == 422


# --- the cap: amount ≤ collected − already refunded ---------------------------------------------------

def test_refunds_stay_within_what_was_collected(demo_client, session, fake_ocr):
    c = case(demo_client, session, fake_ocr)
    assert open_refund(demo_client, c["sp"], c["cid"], c["total"] - 1000).status_code == 201
    r = open_refund(demo_client, c["sp"], c["cid"], 1001)
    assert (r.status_code, r.json()["error"]["code"]) == (409, "REFUND_EXCEEDS_COLLECTED")
    assert r.json()["error"]["details"]["available"] == 1000
    assert open_refund(demo_client, c["sp"], c["cid"], 1000).status_code == 201


def test_a_rejected_refund_frees_its_amount(demo_client, session, fake_ocr):
    c = case(demo_client, session, fake_ocr)
    first = open_refund(demo_client, c["sp"], c["cid"], c["total"]).json()
    assert open_refund(demo_client, c["sp"], c["cid"], 1000).status_code == 409
    assert reject(demo_client, c["sp"], first["refund_id"]).status_code == 200
    assert open_refund(demo_client, c["sp"], c["cid"], c["total"]).status_code == 201


def test_nothing_is_collected_on_a_cod_shop_order_that_is_not_delivered(demo_client, session, fake_ocr):
    from tests.support_factories import complain, promise_passed, shipping
    p = shipping(demo_client, session, fake_ocr)
    promise_passed(session, p["shipment_id"])
    cid = complain(demo_client, p["hb"], p["so1"], issue_type="NOT_RECEIVED", n_files=0).json()["complaint_id"]
    sp = support(demo_client, session)
    assert demo_client.post(f"/staff/complaints/{cid}/claim", headers=sp).status_code == 200
    r = open_refund(demo_client, sp, cid, 1000)
    assert (r.status_code, r.json()["error"]["code"]) == (409, "REFUND_EXCEEDS_COLLECTED")
    assert r.json()["error"]["details"]["available"] == 0


def test_a_complaint_refund_belongs_to_its_own_shop_order_only(demo_client, session, fake_ocr):
    from tests.support_factories import complain
    c = case(demo_client, session, fake_ocr, q2=1)
    first = open_refund(demo_client, c["sp"], c["cid"], c["total"]).json()
    assert first["shop_order_id"] == c["so1"]
    # shop 2 of the same order is still PLACED: it cannot be complained about, so it cannot be refunded from here
    r = complain(demo_client, c["hb"], c["so2"])
    assert (r.status_code, r.json()["error"]["code"]) == (409, "COMPLAINT_NOT_ALLOWED")
    assert [x.shop_order_id for x in refunds_in_db(session)] == [c["so1"]]


def test_included_in_charge_is_read_from_the_audit_log_not_a_column(demo_client, session, fake_ocr):
    """Shop 2 is cancelled before the charge is requested, so the charge never covered it: nothing is collected there."""
    from app.models import ShopOrder
    from app.modules.refunds import service as refunds
    from tests.fulfilment_factories import placed
    p = placed(demo_client, session, fake_ocr, method="ONLINE")
    assert cancel(demo_client, p["hb"], p["so2"]).status_code == 200
    txn = pay(demo_client, p["hb"], p["order"]["order_id"]).json()
    assert gateway_callback(demo_client, txn["request_ref"], txn["amount"]).status_code == 200
    session.expire_all()
    so1, so2 = session.get(ShopOrder, p["so1"]), session.get(ShopOrder, p["so2"])
    assert refunds.collected(session, so1) == txn["amount"] > 0
    assert refunds.collected(session, so2) == 0


# --- approval, the Support limit and escalation -------------------------------------------------------

def test_support_approves_within_the_limit_and_the_payout_transaction_is_created(demo_client, session, fake_ocr):
    c = approved(demo_client, session, fake_ocr, amount=20000)
    r = c["refund"]
    assert r["decided_by"] is not None and r["decided_at"].endswith("+07:00")
    txn = c["txn"]
    assert (txn["amount"], txn["send_status"], txn["result_status"], txn["is_simulated"]) == (20000, "SENT", "PENDING", True)
    (db,) = txns_in_db(session, "REFUND")
    assert db.refund_id == c["refund_id"] and db.order_id == c["order"]["order_id"] and db.amount == Decimal(20000)
    assert _audit(session, "REFUND", c["refund_id"], "APPROVE") == 1 and _audit(session, "PAYMENT_TXN", db.txn_id, "CREATE") == 1


def test_above_the_support_limit_the_refund_is_escalated_and_only_the_administrator_decides(demo_client, session, fake_ocr):
    c = case(demo_client, session, fake_ocr)
    set_support_limit(session, 5000)
    rid = open_refund(demo_client, c["sp"], c["cid"], 20000).json()["refund_id"]
    r = decide(demo_client, c["sp"], rid, "approve")
    assert r.status_code == 200 and r.json()["status"] == "ESCALATED" and r.json()["payments"] == []
    assert txns_in_db(session, "REFUND") == [] and _audit(session, "REFUND", rid, "ESCALATE") == 1
    again = decide(demo_client, c["sp"], rid, "approve")
    assert (again.status_code, again.json()["error"]["code"]) == (403, "PERMISSION_DENIED")
    assert reject(demo_client, c["sp"], rid).status_code == 403
    done = decide(demo_client, admin(demo_client, session), rid, "approve")
    assert done.status_code == 200 and done.json()["status"] == "APPROVED" and len(done.json()["payments"]) == 1


def test_the_administrator_can_reject_an_escalated_refund(demo_client, session, fake_ocr):
    c = case(demo_client, session, fake_ocr)
    set_support_limit(session, 5000)
    rid = open_refund(demo_client, c["sp"], c["cid"], 20000).json()["refund_id"]
    assert decide(demo_client, c["sp"], rid, "approve").json()["status"] == "ESCALATED"
    r = reject(demo_client, admin(demo_client, session), rid, "Đã kiểm tra, không hoàn")
    assert r.status_code == 200 and r.json()["status"] == "REJECTED"
    assert _audit(session, "REFUND", rid, "REJECT") == 1 and txns_in_db(session, "REFUND") == []


def test_refund_decisions_need_refund_approve_and_a_decided_refund_cannot_be_decided_again(demo_client, session, fake_ocr):
    c = case(demo_client, session, fake_ocr)
    rid = open_refund(demo_client, c["sp"], c["cid"], 20000).json()["refund_id"]
    none = nobody(demo_client, session)
    for call in (decide(demo_client, none, rid, "approve"), reject(demo_client, none, rid),
                 demo_client.get("/staff/refunds", headers=none), demo_client.get(f"/staff/refunds/{rid}", headers=none)):
        assert (call.status_code, call.json()["error"]["code"]) == (403, "PERMISSION_DENIED")
    assert decide(demo_client, c["sp"], rid, "approve").status_code == 200
    for call in (decide(demo_client, c["sp"], rid, "approve"), reject(demo_client, c["sp"], rid)):
        assert (call.status_code, call.json()["error"]["code"]) == (409, "REFUND_STATUS_CONFLICT")
    assert len(txns_in_db(session, "REFUND")) == 1


def test_the_same_staff_member_may_open_and_approve_a_refund(demo_client, session, fake_ocr):
    """Docs do not forbid it; recorded in open-issues #72 as a segregation-of-duties limitation."""
    c = approved(demo_client, session, fake_ocr, amount=15000)
    assert c["refund"]["status"] == "APPROVED"


def test_the_queue_and_detail_list_refunds_by_status(demo_client, session, fake_ocr):
    c = case(demo_client, session, fake_ocr)
    rid = open_refund(demo_client, c["sp"], c["cid"], 20000).json()["refund_id"]
    other = open_refund(demo_client, c["sp"], c["cid"], 1000).json()["refund_id"]
    reject(demo_client, c["sp"], other)
    ids = lambda status: [x["refund_id"] for x in demo_client.get("/staff/refunds", params={"status": status}, headers=c["sp"]).json()]  # noqa: E731
    assert ids("UNDER_REVIEW") == [rid] and ids("REJECTED") == [other]
    detail = demo_client.get(f"/staff/refunds/{rid}", headers=c["sp"]).json()
    assert detail["collected"] == c["total"] and detail["order_id"] == c["order"]["order_id"]
    assert demo_client.get("/staff/refunds/99999", headers=c["sp"]).json()["error"]["code"] == "REFUND_NOT_FOUND"


def test_a_buyer_sees_only_their_own_refunds(demo_client, session, fake_ocr):
    from tests.order_factories import buyer
    c = case(demo_client, session, fake_ocr)
    rid = open_refund(demo_client, c["sp"], c["cid"], 20000).json()["refund_id"]
    other, _ = buyer(demo_client, email="other@example.com")
    assert demo_client.get("/buyers/me/refunds", headers=other).json() == []
    r = demo_client.get(f"/buyers/me/refunds/{rid}", headers=other)
    assert (r.status_code, r.json()["error"]["code"]) == (404, "REFUND_NOT_FOUND")
    assert demo_client.get(f"/buyers/me/refunds/{rid}", headers=c["hb"]).status_code == 200


# --- payout: the gateway answers -----------------------------------------------------------------------

def test_a_successful_payout_completes_the_refund(demo_client, session, fake_ocr):
    c = approved(demo_client, session, fake_ocr, amount=20000)
    r = refund_result(demo_client, c["sp"], c["txn"]["txn_id"], "SUCCESS")
    assert r.status_code == 200 and r.json()["result_status"] == "SUCCESS" and r.json()["confirmed_at"].endswith("+07:00")
    (refund,) = refunds_in_db(session)
    assert refund.status == "COMPLETED"
    assert _audit(session, "PAYMENT_TXN", c["txn"]["txn_id"], "SUCCESS") == 1 and _audit(session, "REFUND", c["refund_id"], "COMPLETE") == 1
    assert demo_client.get(f"/buyers/me/refunds/{c['refund_id']}", headers=c["hb"]).json()["status"] == "COMPLETED"


def test_a_failed_payout_fails_the_refund_and_staff_can_retry_it(demo_client, session, fake_ocr):
    c = approved(demo_client, session, fake_ocr, amount=20000)
    assert refund_result(demo_client, c["sp"], c["txn"]["txn_id"], "FAILED").json()["result_status"] == "FAILED"
    assert refunds_in_db(session)[0].status == "FAILED"
    retry = decide(demo_client, c["sp"], c["refund_id"], "retry")
    assert retry.status_code == 200 and retry.json()["status"] == "APPROVED"
    assert len(retry.json()["payments"]) == 2 and retry.json()["payments"][-1]["result_status"] == "PENDING"
    assert _audit(session, "REFUND", c["refund_id"], "RETRY") == 1
    assert refund_result(demo_client, c["sp"], retry.json()["payments"][-1]["txn_id"]).status_code == 200
    assert refunds_in_db(session)[0].status == "COMPLETED"


def test_retry_only_works_on_a_failed_refund(demo_client, session, fake_ocr):
    c = approved(demo_client, session, fake_ocr, amount=20000)
    r = decide(demo_client, c["sp"], c["refund_id"], "retry")
    assert (r.status_code, r.json()["error"]["code"]) == (409, "REFUND_STATUS_CONFLICT")


def test_retry_checks_the_cap_again_under_the_same_locks(demo_client, session, fake_ocr):
    """FAILED refund of everything, a new refund opened in between, then the retry would go over the cap."""
    c = approved(demo_client, session, fake_ocr)  # the whole collected amount
    assert refund_result(demo_client, c["sp"], c["txn"]["txn_id"], "FAILED").status_code == 200
    assert open_refund(demo_client, c["sp"], c["cid"], 1000).status_code == 201  # FAILED no longer counts
    r = decide(demo_client, c["sp"], c["refund_id"], "retry")
    assert (r.status_code, r.json()["error"]["code"]) == (409, "REFUND_EXCEEDS_COLLECTED")
    assert refunds_in_db(session)[0].status == "FAILED" and len(txns_in_db(session, "REFUND")) == 1


def test_retry_above_the_support_limit_needs_the_administrator(demo_client, session, fake_ocr):
    c = approved(demo_client, session, fake_ocr, amount=20000)
    refund_result(demo_client, c["sp"], c["txn"]["txn_id"], "FAILED")
    set_support_limit(session, 5000)
    r = decide(demo_client, c["sp"], c["refund_id"], "retry")
    assert (r.status_code, r.json()["error"]["code"]) == (403, "PERMISSION_DENIED")
    assert decide(demo_client, admin(demo_client, session), c["refund_id"], "retry").status_code == 200


def test_a_payout_the_gateway_cannot_receive_fails_the_refund_and_can_be_retried(demo_client, session, fake_ocr):
    class Down:
        def create_payment(self, request_ref, amount):
            raise RuntimeError("gateway down")

        def create_refund(self, request_ref, amount):
            raise RuntimeError("gateway down")

    c = case(demo_client, session, fake_ocr)
    rid = open_refund(demo_client, c["sp"], c["cid"], 20000).json()["refund_id"]
    payment.set_gateway(Down())
    try:
        r = decide(demo_client, c["sp"], rid, "approve")
    finally:
        payment.set_gateway(None)
    assert r.status_code == 200 and r.json()["status"] == "FAILED"
    assert (r.json()["payments"][0]["send_status"], r.json()["payments"][0]["result_status"]) == ("SEND_FAILED", "FAILED")
    assert decide(demo_client, c["sp"], rid, "retry").json()["status"] == "APPROVED"


def test_the_signed_callback_settles_a_refund_and_a_wrong_amount_needs_a_check(demo_client, session, fake_ocr):
    c = approved(demo_client, session, fake_ocr, amount=20000)
    bad = gateway_callback(demo_client, c["txn"]["request_ref"], 19999)
    assert bad.status_code == 200 and bad.json()["result_status"] == "NEEDS_CHECK"
    assert refunds_in_db(session)[0].status == "APPROVED" and _audit(session, "PAYMENT_TXN", c["txn"]["txn_id"], "NEEDS_CHECK") == 1
    forged = demo_client.post("/payments/gateway/callback", content=b"{}", headers={"X-Gateway-Signature": "x"})
    assert forged.status_code == 401


def test_the_callback_with_the_right_amount_completes_the_refund_once(demo_client, session, fake_ocr):
    c = approved(demo_client, session, fake_ocr, amount=20000)
    ok = gateway_callback(demo_client, c["txn"]["request_ref"], 20000, gateway_ref="GW-R1")
    assert ok.status_code == 200 and ok.json()["result_status"] == "SUCCESS"
    assert gateway_callback(demo_client, c["txn"]["request_ref"], 20000, gateway_ref="GW-R1").status_code == 200
    assert refunds_in_db(session)[0].status == "COMPLETED" and _audit(session, "REFUND", c["refund_id"], "COMPLETE") == 1


def test_the_demo_refund_result_needs_refund_approve(demo_client, session, fake_ocr):
    c = approved(demo_client, session, fake_ocr, amount=20000)
    r = refund_result(demo_client, moderator(demo_client, session), c["txn"]["txn_id"])
    assert (r.status_code, r.json()["error"]["code"]) == (403, "PERMISSION_DENIED")
    r = refund_result(demo_client, c["sp"], 99999)
    assert (r.status_code, r.json()["error"]["code"]) == (404, "PAYMENT_NOT_FOUND")


# --- refunds opened by the system (cancellation, late payment) use the same decision path ---------------

def test_a_refund_opened_by_a_paid_cancellation_is_approved_and_paid_out(demo_client, session, fake_ocr):
    from tests.fulfilment_factories import placed
    p = placed(demo_client, session, fake_ocr, method="ONLINE")
    txn = pay(demo_client, p["hb"], p["order"]["order_id"]).json()
    assert gateway_callback(demo_client, txn["request_ref"], txn["amount"]).status_code == 200
    assert cancel(demo_client, p["hb"], p["so1"]).status_code == 200
    (refund,) = refunds_in_db(session)
    assert refund.status == "UNDER_REVIEW" and refund.complaint_id is None
    sp = support(demo_client, session)
    a = decide(demo_client, sp, refund.refund_id, "approve")
    assert a.status_code == 200 and a.json()["status"] == "APPROVED" and a.json()["complaint_id"] is None
    assert refund_result(demo_client, sp, a.json()["payments"][0]["txn_id"]).status_code == 200
    assert refunds_in_db(session)[0].status == "COMPLETED"
