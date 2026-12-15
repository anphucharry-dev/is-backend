"""#49 · NEEDS_CHECK reconciliation: staff settle a payment transaction that the gateway answered oddly
(Decisions 2026-12-15 M6b: #62, #66; REFUND_APPROVE is used temporarily)."""

from datetime import timedelta

from sqlalchemy import func, select, update

from app.core import clock
from app.models import AuditLog, Order, PaymentTxn
from tests.fulfilment_factories import placed
from tests.integration.test_payments import callback as gateway_callback
from tests.integration.test_payments import pay
from tests.refund_factories import (
    approved,
    moderator,
    refunds_in_db,
    shop_order_status,
    support,
    txns_in_db,
)


def _needs_check(client, session, ocr) -> dict:
    """An ONLINE order whose only CHARGE got an answer with the wrong amount."""
    p = placed(client, session, ocr, method="ONLINE")
    txn = pay(client, p["hb"], p["order"]["order_id"]).json()
    r = gateway_callback(client, txn["request_ref"], txn["amount"] - 1)
    assert r.json()["result_status"] == "NEEDS_CHECK"
    return {**p, "txn": txn, "sp": support(client, session)}


def reconcile(client, h, txn_id: int, decision: str, note: str = "Đối soát với sao kê cổng thanh toán"):
    return client.post(f"/staff/payments/{txn_id}/reconcile", headers=h, json={"decision": decision, "note": note})


def _audit(session, txn_id: int, action: str) -> AuditLog | None:
    session.expire_all()
    return session.scalars(select(AuditLog).where(AuditLog.entity_name == "PAYMENT_TXN", AuditLog.entity_id == str(txn_id),
                                                  AuditLog.action == action)).first()


def test_staff_list_the_transactions_that_need_a_check(demo_client, session, fake_ocr):
    n = _needs_check(demo_client, session, fake_ocr)
    r = demo_client.get("/staff/payments", headers=n["sp"])
    assert r.status_code == 200
    assert [(t["txn_id"], t["txn_type"], t["result_status"], t["order_id"]) for t in r.json()] == [
        (n["txn"]["txn_id"], "CHARGE", "NEEDS_CHECK", n["order"]["order_id"])]
    assert r.json()[0]["confirmed_at"].endswith("+07:00")
    assert demo_client.get("/staff/payments", params={"result_status": "SUCCESS"}, headers=n["sp"]).json() == []
    denied = demo_client.get("/staff/payments", headers=moderator(demo_client, session))
    assert (denied.status_code, denied.json()["error"]["code"]) == (403, "PERMISSION_DENIED")


def test_confirming_success_runs_the_callback_success_path(demo_client, session, fake_ocr):
    n = _needs_check(demo_client, session, fake_ocr)
    r = reconcile(demo_client, n["sp"], n["txn"]["txn_id"], "CONFIRM_SUCCESS")
    assert r.status_code == 200 and r.json()["result_status"] == "SUCCESS"
    order = demo_client.get(f"/buyers/me/orders/{n['order']['order_id']}", headers=n["hb"]).json()
    assert order["payment_status"] == "PAID" and {s["status"] for s in order["shop_orders"]} == {"PLACED"}
    row = _audit(session, n["txn"]["txn_id"], "RECONCILE")
    assert row is not None and row.staff_id is not None and "sao kê" in row.reason and _audit(session, n["txn"]["txn_id"], "SUCCESS")


def test_the_deadline_is_judged_by_when_the_payment_arrived_not_when_staff_settled(demo_client, session, fake_ocr):
    n = _needs_check(demo_client, session, fake_ocr)
    old = clock.now() - timedelta(hours=3)  # the answer arrived 10 minutes after placing; staff only settle it now
    session.execute(update(Order).where(Order.order_id == n["order"]["order_id"]).values(placed_at=old))
    session.execute(update(PaymentTxn).where(PaymentTxn.txn_id == n["txn"]["txn_id"]).values(confirmed_at=old + timedelta(minutes=10)))
    session.commit()
    reconcile(demo_client, n["sp"], n["txn"]["txn_id"], "CONFIRM_SUCCESS")
    assert {shop_order_status(session, n["so1"]), shop_order_status(session, n["so2"])} == {"PLACED"}


def test_a_payment_that_arrived_late_is_confirmed_into_cancellation_and_refunds(demo_client, session, fake_ocr):
    p = placed(demo_client, session, fake_ocr, method="ONLINE")
    txn = pay(demo_client, p["hb"], p["order"]["order_id"]).json()
    session.execute(update(Order).where(Order.order_id == p["order"]["order_id"]).values(placed_at=clock.now() - timedelta(hours=1)))
    session.commit()
    assert gateway_callback(demo_client, txn["request_ref"], txn["amount"] - 1).json()["result_status"] == "NEEDS_CHECK"
    sp = support(demo_client, session)
    assert reconcile(demo_client, sp, txn["txn_id"], "CONFIRM_SUCCESS").status_code == 200
    assert {shop_order_status(session, p["so1"]), shop_order_status(session, p["so2"])} == {"CANCELLED"}
    assert sorted(r.status for r in refunds_in_db(session)) == ["UNDER_REVIEW", "UNDER_REVIEW"]


def test_marking_a_charge_failed_lets_the_buyer_pay_again(demo_client, session, fake_ocr):
    n = _needs_check(demo_client, session, fake_ocr)
    r = reconcile(demo_client, n["sp"], n["txn"]["txn_id"], "MARK_FAILED")
    assert r.status_code == 200 and r.json()["result_status"] == "FAILED"
    assert pay(demo_client, n["hb"], n["order"]["order_id"]).status_code == 201


def test_a_duplicate_payment_cannot_be_confirmed(demo_client, session, fake_ocr):
    n = _needs_check(demo_client, session, fake_ocr)
    # create_charge refuses a second charge while one needs a check, so the other SUCCESS (a race or a gateway
    # replay) is inserted directly
    session.add(PaymentTxn(order_id=n["order"]["order_id"], txn_type="CHARGE", request_ref="other-request", gateway_ref="GW-OTHER",
                           amount=n["txn"]["amount"], send_status="SENT", result_status="SUCCESS", is_simulated=True,
                           requested_at=clock.now(), confirmed_at=clock.now()))
    session.commit()
    r = reconcile(demo_client, n["sp"], n["txn"]["txn_id"], "CONFIRM_SUCCESS")
    assert (r.status_code, r.json()["error"]["code"]) == (409, "DUPLICATE_PAYMENT")
    assert reconcile(demo_client, n["sp"], n["txn"]["txn_id"], "MARK_FAILED").status_code == 200


def test_a_transaction_is_settled_only_once_and_only_if_it_needs_a_check(demo_client, session, fake_ocr):
    n = _needs_check(demo_client, session, fake_ocr)
    assert reconcile(demo_client, n["sp"], n["txn"]["txn_id"], "MARK_FAILED").status_code == 200
    again = reconcile(demo_client, n["sp"], n["txn"]["txn_id"], "CONFIRM_SUCCESS")
    assert (again.status_code, again.json()["error"]["code"]) == (409, "PAYMENT_NOT_RECONCILABLE")
    pending = pay(demo_client, n["hb"], n["order"]["order_id"]).json()
    assert reconcile(demo_client, n["sp"], pending["txn_id"], "MARK_FAILED").json()["error"]["code"] == "PAYMENT_NOT_RECONCILABLE"
    assert session.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == "RECONCILE")) == 1


def test_reconcile_needs_permission_a_known_transaction_and_a_note(demo_client, session, fake_ocr):
    n = _needs_check(demo_client, session, fake_ocr)
    r = reconcile(demo_client, moderator(demo_client, session), n["txn"]["txn_id"], "MARK_FAILED")
    assert (r.status_code, r.json()["error"]["code"]) == (403, "PERMISSION_DENIED")
    r = reconcile(demo_client, n["sp"], 99999, "MARK_FAILED")
    assert (r.status_code, r.json()["error"]["code"]) == (404, "PAYMENT_NOT_FOUND")
    assert reconcile(demo_client, n["sp"], n["txn"]["txn_id"], "MARK_FAILED", note="").status_code == 422
    assert reconcile(demo_client, n["sp"], n["txn"]["txn_id"], "MAYBE").status_code == 422


def _checked_payout(client, session, ocr) -> dict:
    a = approved(client, session, ocr, amount=20000)
    assert gateway_callback(client, a["txn"]["request_ref"], 19999).json()["result_status"] == "NEEDS_CHECK"
    return a


def test_a_refund_payout_that_needs_a_check_can_be_confirmed(demo_client, session, fake_ocr):
    a = _checked_payout(demo_client, session, fake_ocr)
    r = reconcile(demo_client, a["sp"], a["txn"]["txn_id"], "CONFIRM_SUCCESS")
    assert r.status_code == 200 and r.json()["result_status"] == "SUCCESS"
    assert refunds_in_db(session)[0].status == "COMPLETED" and _audit(session, a["txn"]["txn_id"], "RECONCILE") is not None


def test_a_refund_payout_that_needs_a_check_can_be_marked_failed(demo_client, session, fake_ocr):
    a = _checked_payout(demo_client, session, fake_ocr)
    assert reconcile(demo_client, a["sp"], a["txn"]["txn_id"], "MARK_FAILED").status_code == 200
    assert refunds_in_db(session)[0].status == "FAILED" and txns_in_db(session, "REFUND")[0].result_status == "FAILED"
    assert session.scalar(select(func.count()).select_from(PaymentTxn).where(PaymentTxn.result_status == "NEEDS_CHECK")) == 0
