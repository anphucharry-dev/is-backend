"""UC06 · Pay online with the simulated gateway (Decisions 2026-12-15 M5a: #44–#47, deadline in the
callback, demo routes)."""

import json
import uuid
from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.integrations import payment
from app.models import AuditLog, PaymentTxn, Refund, ShopOrder, StockReservation
from tests.order_factories import buyer, market, place, ready_cart


@pytest.fixture
def m(client, session, fake_ocr):
    return market(client, session, fake_ocr)


def online_order(client, m) -> dict:
    ready_cart(client, m)
    r = place(client, m["hb"], m["address_id"], payment_method="ONLINE")
    assert r.status_code == 201, r.text
    return r.json()


def pay(client, h, order_id: int):
    return client.post(f"/buyers/me/orders/{order_id}/payments", headers=h)


def callback(client, request_ref: str, amount: int, result: str = "SUCCESS", gateway_ref: str | None = None,
             signature: str | None = None):
    raw = json.dumps({"request_ref": request_ref, "gateway_ref": gateway_ref or f"GW-{uuid.uuid4().hex[:16]}",
                      "amount": amount, "result": result}).encode()
    return client.post("/payments/gateway/callback", content=raw,
                       headers={"Content-Type": "application/json", "X-Gateway-Signature": signature or payment.sign(raw)})


def _status(session, order_id: int) -> set[str]:
    session.expire_all()
    return set(session.scalars(select(ShopOrder.status).where(ShopOrder.order_id == order_id)))


# --- creating a charge -----------------------------------------------------------------------------

def test_charge_is_created_with_the_amount_from_the_database(client, session, m):
    order = online_order(client, m)
    r = pay(client, m["hb"], order["order_id"])
    assert r.status_code == 201, r.text
    txn = r.json()
    assert txn["amount"] == order["grand_total"] == 160000
    assert (txn["send_status"], txn["result_status"], txn["is_simulated"]) == ("SENT", "PENDING", True)
    assert txn["request_ref"] and txn["payment_page"] and txn["requested_at"].endswith("+07:00")
    detail = client.get(f"/buyers/me/orders/{order['order_id']}", headers=m["hb"]).json()
    assert detail["payment_status"] == "PENDING" and [p["txn_id"] for p in detail["payments"]] == [txn["txn_id"]]
    assert detail["pay_before"].endswith("+07:00")


def test_cod_orders_and_other_buyers_orders_cannot_be_paid(client, m):
    ready_cart(client, m)
    cod = place(client, m["hb"], m["address_id"]).json()
    r = pay(client, m["hb"], cod["order_id"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "NOT_ONLINE_ORDER"
    other, _ = buyer(client, email="binh@example.com")
    r = pay(client, other, cod["order_id"])
    assert r.status_code == 404 and r.json()["error"]["code"] == "ORDER_NOT_FOUND"


def test_only_one_live_charge_retry_after_failure(client, m):
    order = online_order(client, m)
    first = pay(client, m["hb"], order["order_id"]).json()
    r = pay(client, m["hb"], order["order_id"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "PAYMENT_EXISTS"
    assert callback(client, first["request_ref"], first["amount"], result="FAILED").status_code == 200
    second = pay(client, m["hb"], order["order_id"])
    assert second.status_code == 201 and second.json()["request_ref"] != first["request_ref"]


def test_no_new_charge_after_the_deadline(client, m, fixed_clock):
    order = online_order(client, m)
    fixed_clock.advance(minutes=30)
    r = pay(client, m["hb"], order["order_id"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "PAYMENT_WINDOW_CLOSED"


# --- callback ----------------------------------------------------------------------------------------

def test_success_marks_the_charge_paid_once(client, session, m):
    order = online_order(client, m)
    txn = pay(client, m["hb"], order["order_id"]).json()
    r = callback(client, txn["request_ref"], txn["amount"], gateway_ref="GW-DUP-0001")
    assert r.status_code == 200 and r.json()["result_status"] == "SUCCESS" and r.json()["confirmed_at"].endswith("+07:00")
    again = callback(client, txn["request_ref"], txn["amount"], gateway_ref="GW-DUP-0001")  # duplicate answer
    assert again.status_code == 200 and again.json()["result_status"] == "SUCCESS"
    session.expire_all()
    assert session.scalar(select(func.count()).select_from(PaymentTxn)) == 1
    assert session.scalar(select(func.count()).select_from(AuditLog).where(
        AuditLog.entity_name == "PAYMENT_TXN", AuditLog.action == "SUCCESS")) == 1
    assert _status(session, order["order_id"]) == {"PLACED"}
    detail = client.get(f"/buyers/me/orders/{order['order_id']}", headers=m["hb"]).json()
    assert detail["payment_status"] == "PAID"


def test_bad_signature_is_refused(client, m):
    order = online_order(client, m)
    txn = pay(client, m["hb"], order["order_id"]).json()
    r = callback(client, txn["request_ref"], txn["amount"], signature="0" * 64)
    assert r.status_code == 401 and r.json()["error"]["code"] == "INVALID_SIGNATURE"
    r = client.post("/payments/gateway/callback", json={"request_ref": txn["request_ref"]})
    assert r.status_code == 401


def test_unknown_reference_and_amount_mismatch(client, session, m):
    order = online_order(client, m)
    txn = pay(client, m["hb"], order["order_id"]).json()
    r = callback(client, "no-such-ref", txn["amount"])
    assert r.status_code == 404 and r.json()["error"]["code"] == "PAYMENT_NOT_FOUND"
    r = callback(client, txn["request_ref"], txn["amount"] - 1000)
    assert r.status_code == 200 and r.json()["result_status"] == "NEEDS_CHECK"
    assert _status(session, order["order_id"]) == {"PLACED"}


def test_second_success_on_a_paid_order_needs_check(client, session, m):
    order = online_order(client, m)
    txn = pay(client, m["hb"], order["order_id"]).json()
    callback(client, txn["request_ref"], txn["amount"])
    # a second charge written behind the API's back (e.g. a gateway double charge)
    session.add(PaymentTxn(order_id=order["order_id"], txn_type="CHARGE", request_ref="manual-second-charge",
                           amount=txn["amount"], send_status="SENT", result_status="PENDING", is_simulated=True,
                           requested_at=session.get(PaymentTxn, txn["txn_id"]).requested_at))
    session.commit()
    r = callback(client, "manual-second-charge", txn["amount"])
    assert r.status_code == 200 and r.json()["result_status"] == "NEEDS_CHECK"
    session.expire_all()
    assert session.scalar(select(func.count()).select_from(Refund)) == 0


@pytest.mark.parametrize("seconds,late", [(29 * 60 + 59, False), (30 * 60 + 1, True)])
def test_callback_checks_the_30_minute_deadline_itself(client, session, m, fixed_clock, seconds, late):
    order = online_order(client, m)
    txn = pay(client, m["hb"], order["order_id"]).json()
    fixed_clock.advance(seconds=seconds)
    r = callback(client, txn["request_ref"], txn["amount"])
    assert r.status_code == 200 and r.json()["result_status"] == "SUCCESS"
    session.expire_all()
    if not late:
        assert _status(session, order["order_id"]) == {"PLACED"}
        assert session.scalar(select(func.count()).select_from(Refund)) == 0
        return
    assert _status(session, order["order_id"]) == {"CANCELLED"}
    shop_orders = session.scalars(select(ShopOrder).where(ShopOrder.order_id == order["order_id"])).all()
    assert {s.cancelled_by for s in shop_orders} == {"SYSTEM"}
    assert set(session.scalars(select(StockReservation.status))) == {"RELEASED"}
    refunds = session.scalars(select(Refund).order_by(Refund.shop_order_id)).all()
    assert [(int(r.amount), r.status, r.complaint_id) for r in refunds] == [(80000, "UNDER_REVIEW", None), (80000, "UNDER_REVIEW", None)]
    assert refunds[0].reason == "Thanh toán đến sau khi đơn đã hủy"


def test_payment_after_the_job_cancelled_keeps_cancelled_and_opens_refunds(client, session, m, fixed_clock):
    from app import jobs

    order = online_order(client, m)
    txn = pay(client, m["hb"], order["order_id"]).json()
    fixed_clock.advance(minutes=31)
    assert jobs.cancel_unpaid_orders() == 1
    r = callback(client, txn["request_ref"], txn["amount"])
    assert r.json()["result_status"] == "SUCCESS"
    assert _status(session, order["order_id"]) == {"CANCELLED"}
    assert session.scalar(select(func.count()).select_from(Refund).where(Refund.status == "UNDER_REVIEW")) == 2
    assert session.scalar(select(func.count()).select_from(StockReservation).where(StockReservation.status == "RELEASED")) == 2


# --- demo routes ---------------------------------------------------------------------------------------

def test_demo_routes_do_not_exist_by_default(client, m):
    order = online_order(client, m)
    txn = pay(client, m["hb"], order["order_id"]).json()
    r = client.post(f"/demo/payments/{txn['txn_id']}/result", headers=m["hb"], json={"result": "SUCCESS"})
    assert r.status_code == 404
    assert not any(p.startswith("/demo") for p in client.get("/openapi.json").json()["paths"])


def test_demo_route_plays_the_gateway_for_the_orders_buyer_only(demo_client, session, m):
    order = online_order(demo_client, m)
    txn = pay(demo_client, m["hb"], order["order_id"]).json()
    other, _ = buyer(demo_client, email="binh@example.com")
    r = demo_client.post(f"/demo/payments/{txn['txn_id']}/result", headers=other, json={"result": "SUCCESS"})
    assert r.status_code == 404 and r.json()["error"]["code"] == "PAYMENT_NOT_FOUND"
    r = demo_client.post(f"/demo/payments/{txn['txn_id']}/result", headers=m["hb"], json={"result": "SUCCESS", "amount": 1})
    assert r.status_code == 422  # the amount is never taken from the request
    r = demo_client.post(f"/demo/payments/{txn['txn_id']}/result", headers=m["hb"], json={"result": "SUCCESS"})
    assert r.status_code == 200 and r.json()["result_status"] == "SUCCESS"
    session.expire_all()
    paid = session.get(PaymentTxn, txn["txn_id"])
    assert paid.gateway_ref and int(paid.amount) == 160000 and paid.confirmed_at is not None


def test_pressing_the_demo_button_twice_repeats_the_first_answer(demo_client, session, m):
    """QA Q01: a double click turned a paid order to NEEDS_CHECK."""
    order = online_order(demo_client, m)
    txn = pay(demo_client, m["hb"], order["order_id"]).json()
    url = f"/demo/payments/{txn['txn_id']}/result"
    first = demo_client.post(url, headers=m["hb"], json={"result": "SUCCESS"}).json()
    for result in ("SUCCESS", "FAILED"):
        again = demo_client.post(url, headers=m["hb"], json={"result": result})
        assert again.status_code == 200 and again.json()["result_status"] == "SUCCESS"
    session.expire_all()
    assert session.get(PaymentTxn, txn["txn_id"]).result_status == "SUCCESS" == first["result_status"]
    assert demo_client.get(f"/buyers/me/orders/{order['order_id']}", headers=m["hb"]).json()["payment_status"] == "PAID"


def test_late_deadline_constant():
    from app.modules.payments import service
    assert service.PAYMENT_WINDOW == timedelta(minutes=30)
