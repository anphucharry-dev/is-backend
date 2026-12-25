"""Package 4 of the staff area (docs/qa/ADMIN_PLAN.md): Hoàn tiền & đối soát (UC15, open-issues #99b).

The page tells the person what will happen before they press. So every announcement here (`if_confirmed`, `if_failed`) is
made from a real case, then the button is pressed, and what is announced is compared with what the tables say afterwards.
Written from UC15 and the frozen contract, not from the code."""

from dataclasses import dataclass, field

import pytest
from sqlalchemy import func, select

from app import jobs
from app.core import clock
from app.integrations import payment
from app.models import PaymentTxn, Refund, ShopOrder
from app.modules.orders import lifecycle
from app.modules.payments import service as payments
from tests.fulfilment_factories import accept, cancel, demo_event, placed, reject, seller_event, shipped
from tests.race import in_order, refusal
from tests.refund_factories import (
    admin,
    approved,
    callback,
    case,
    decide,
    moderator,
    nobody,
    open_refund,
    refund_result,
    set_support_limit,
    support,
)

REFUNDS, PAYMENTS = "/staff/refunds/board", "/staff/payments/board"
NOTE = "Đã đối chiếu với sao kê của cổng"
BUYER_DATA = ("Nguyễn An", "an@example.com", "0901234567", "Nguyễn Huệ")
CLOSED = {"CANCELLED", "REJECTED"}


def err(r) -> tuple[int, str]:
    return r.status_code, r.json()["error"]["code"]


def ok(r, status: int = 200):
    assert r.status_code == status, r.text
    return r.json()


def board(client, h, url: str = PAYMENTS, **q) -> dict:
    r = client.get(url, headers=h, params=q)
    body = ok(r)
    assert not any(word in r.text for word in BUYER_DATA), "the buyer is named"
    return body


def pay(client, p, order: dict | None = None) -> dict:
    return ok(client.post(f"/buyers/me/orders/{(order or p['order'])['order_id']}/payments", headers=p["hb"]), 201)


def reconcile(client, h, txn_id: int, confirm: bool):
    return client.post(f"/staff/payments/{txn_id}/reconcile", headers=h,
                       json={"decision": "CONFIRM_SUCCESS" if confirm else "MARK_FAILED", "note": NOTE})


def second_charge(session, p, status: str, ref: str = "other-charge") -> None:
    """A double charge at the gateway: the API never makes a second one while the first is alive."""
    now = clock.now()
    paid = status == "SUCCESS"
    session.add(PaymentTxn(order_id=p["order"]["order_id"], txn_type="CHARGE", request_ref=ref, gateway_ref=f"GW-{ref}" if paid else None,
                           amount=160000, send_status="SENT", result_status=status, is_simulated=True, requested_at=now,
                           confirmed_at=now if paid else None))
    session.commit()


# --- every way a charge comes to need a check -----------------------------------------------------------------------------------
# Two shops, 80 000 each (goods + fee), one online order. Each builder leaves exactly one NEEDS_CHECK charge.

@dataclass
class Expected:
    causes: list[str]
    reported: int | None
    confirmed: str
    counts: tuple[int, int, int]  # orders kept, orders cancelled, refunds opened when it is confirmed
    failed: str


@dataclass
class Case:
    build: object
    expected: Expected
    later: dict = field(default_factory=dict)  # time that passes before staff look at it


def _wrong(c, s, p, clk):
    txn = pay(c, p)
    ok(callback(c, txn["request_ref"], 159000))
    return txn


def _late(c, s, p, clk):
    txn = pay(c, p)
    clk.advance(minutes=31)
    ok(callback(c, txn["request_ref"], 159000))
    return txn


def _late_after_the_job(c, s, p, clk):
    txn = pay(c, p)
    clk.advance(minutes=31)
    assert jobs.cancel_unpaid_orders() == 1
    ok(callback(c, txn["request_ref"], 159000))
    return txn


def _in_time_then_the_job(c, s, p, clk):
    """The job leaves the order alone while the payment is being checked."""
    txn = _wrong(c, s, p, clk)
    clk.advance(minutes=31)
    assert jobs.cancel_unpaid_orders() == 0
    return txn


def _late_then_the_job(c, s, p, clk):
    txn = _late(c, s, p, clk)
    assert jobs.cancel_unpaid_orders() == 0
    return txn


def _in_time_then_both_rejected(c, s, p, clk):
    """Not the buyer but the shops closed it, each saying no; staff look at the payment after the 30 minutes."""
    txn = _wrong(c, s, p, clk)
    ok(reject(c, p["h1"], p["so1"]))
    ok(reject(c, p["h2"], p["so2"]))
    clk.advance(minutes=31)
    assert jobs.cancel_unpaid_orders() == 0
    return txn


def _one_cancelled(c, s, p, clk):
    txn = _wrong(c, s, p, clk)
    ok(cancel(c, p["hb"], p["so1"]))
    return txn


def _covers_one_shop(c, s, p, clk):
    ok(cancel(c, p["hb"], p["so1"]))
    txn = pay(c, p)  # only shop 2 is in this charge
    assert txn["amount"] == 80000
    ok(callback(c, txn["request_ref"], 79000))
    return txn


def _second_answer(c, s, p, clk):
    txn = pay(c, p)
    ok(callback(c, txn["request_ref"], 160000))
    ok(callback(c, txn["request_ref"], 160000))
    return txn


def _second_answer_after_a_refund(c, s, p, clk):
    txn = pay(c, p)
    ok(callback(c, txn["request_ref"], 160000))
    ok(cancel(c, p["hb"], p["so1"]))  # paid, so a refund is open already
    ok(callback(c, txn["request_ref"], 160000))
    return txn


def _all_cancelled(c, s, p, clk):
    """Closed by the buyer within the 30 minutes: the window is open, yet there is nothing left to pay for."""
    txn = _wrong(c, s, p, clk)
    ok(cancel(c, p["hb"], p["so1"]))
    ok(cancel(c, p["hb"], p["so2"]))
    return txn


def _second_answer_all_refunded(c, s, p, clk):
    txn = pay(c, p)
    ok(callback(c, txn["request_ref"], 160000))
    ok(cancel(c, p["hb"], p["so1"]))
    ok(cancel(c, p["hb"], p["so2"]))
    ok(callback(c, txn["request_ref"], 160000))
    return txn


def _second_answer_one_accepted(c, s, p, clk):
    txn = pay(c, p)
    ok(callback(c, txn["request_ref"], 160000))
    ok(accept(c, p["h1"], p["so1"]))
    ok(callback(c, txn["request_ref"], 160000))
    return txn


def _answers_after_it_was_settled_as_failed(c, s, p, clk):
    """Paid, both shops accepted, a second answer, settled as failed; then the gateway answers a third time."""
    txn = pay(c, p)
    ok(callback(c, txn["request_ref"], 160000))
    ok(accept(c, p["h1"], p["so1"]))
    ok(accept(c, p["h2"], p["so2"]))
    ok(callback(c, txn["request_ref"], 160000))
    ok(reconcile(c, support(c, s), txn["txn_id"], confirm=False))
    ok(callback(c, txn["request_ref"], 160000))
    return txn


def _another_is_pending(c, s, p, clk):
    txn = _wrong(c, s, p, clk)
    second_charge(s, p, "PENDING")
    return txn


def _another_needs_a_check(c, s, p, clk):
    txn = _wrong(c, s, p, clk)
    second_charge(s, p, "NEEDS_CHECK")
    return txn


def _wrong_then_second(c, s, p, clk):
    txn = _wrong(c, s, p, clk)
    ok(callback(c, txn["request_ref"], 160000))
    return txn


def _reused_request(c, s, p) -> dict:
    """A new charge, and an older one that has the reference GW-SAME."""
    second_charge(s, p, "FAILED", "older-charge")
    old = s.scalars(select(PaymentTxn).where(PaymentTxn.request_ref == "older-charge")).one()
    old.gateway_ref = "GW-SAME"
    s.commit()
    return pay(c, p)


def _reused(c, s, p, clk):
    txn = _reused_request(c, s, p)
    ok(callback(c, txn["request_ref"], 160000, gateway_ref="GW-SAME"))
    return txn


def _reused_late(c, s, p, clk):
    clk.advance(minutes=29)
    txn = _reused_request(c, s, p)
    clk.advance(minutes=2)
    ok(callback(c, txn["request_ref"], 160000, gateway_ref="GW-SAME"))
    return txn


def _reused_without_a_time(c, s, p, clk):
    """A row from before 2026-12-25: when the answer came stands in the log only."""
    txn = _reused(c, s, p, clk)
    s.expire_all()
    s.get(PaymentTxn, txn["txn_id"]).confirmed_at = None
    s.commit()
    return txn


def _already_paid(c, s, p, clk):
    ok(callback(c, pay(c, p)["request_ref"], 160000))
    second_charge(s, p, "PENDING")
    ok(callback(c, "other-charge", 160000))
    return {"txn_id": s.scalar(select(PaymentTxn.txn_id).where(PaymentTxn.request_ref == "other-charge"))}


def _unknown_reason(c, s, p, clk):
    txn = pay(c, p)
    lifecycle.needs_check(s, s.get(PaymentTxn, txn["txn_id"]), "something nobody foresaw")
    s.commit()
    return txn


CHARGES = {
    "wrong amount, in time": Case(_wrong, Expected(["AMOUNT_DIFFERS"], 159000, "ORDER_PAID", (2, 0, 0), "CAN_PAY_AGAIN")),
    "arrived in time, looked at after 30 minutes": Case(_wrong, Expected(["AMOUNT_DIFFERS"], 159000, "ORDER_PAID", (2, 0, 0), "UNPAID_WILL_CANCEL"), {"minutes": 31}),
    "arrived late": Case(_late, Expected(["AMOUNT_DIFFERS"], 159000, "LATE", (0, 2, 2), "UNPAID_WILL_CANCEL")),
    "arrived late, cancelled before": Case(_late_after_the_job, Expected(["AMOUNT_DIFFERS"], 159000, "LATE", (0, 0, 2), "NOTHING_LEFT")),
    "arrived late, the job has run since": Case(_late_then_the_job, Expected(["AMOUNT_DIFFERS"], 159000, "LATE", (0, 2, 2), "UNPAID_WILL_CANCEL")),
    "in time, the job has run since": Case(_in_time_then_the_job, Expected(["AMOUNT_DIFFERS"], 159000, "ORDER_PAID", (2, 0, 0), "UNPAID_WILL_CANCEL")),
    "in time, all closed since": Case(_in_time_then_both_rejected, Expected(["AMOUNT_DIFFERS"], 159000, "ALREADY_CLOSED", (0, 0, 2), "NOTHING_LEFT")),
    "in time, all closed by the buyer": Case(_all_cancelled, Expected(["AMOUNT_DIFFERS"], 159000, "ALREADY_CLOSED", (0, 0, 2), "NOTHING_LEFT")),
    "in time, one closed since": Case(_one_cancelled, Expected(["AMOUNT_DIFFERS"], 159000, "MIXED", (1, 0, 1), "CAN_PAY_AGAIN")),
    "covers one shop only": Case(_covers_one_shop, Expected(["AMOUNT_DIFFERS"], 79000, "ORDER_PAID", (1, 0, 0), "CAN_PAY_AGAIN")),
    "a second answer": Case(_second_answer, Expected(["SECOND_ANSWER"], None, "ORDER_PAID", (2, 0, 0), "BECOMES_UNPAID")),
    "a second answer, one refund open": Case(_second_answer_after_a_refund, Expected(["SECOND_ANSWER"], None, "MIXED", (1, 0, 0), "BECOMES_UNPAID")),
    "a second answer, all refunds open": Case(_second_answer_all_refunded, Expected(["SECOND_ANSWER"], None, "ALREADY_CLOSED", (0, 0, 0), "BECOMES_UNPAID")),
    "a second answer, one accepted": Case(_second_answer_one_accepted, Expected(["SECOND_ANSWER"], None, "ORDER_PAID", (2, 0, 0), "BECOMES_UNPAID")),
    # Accepted shop orders are open, but the job only cancels PLACED ones.
    "both accepted, settled as failed, answered again": Case(_answers_after_it_was_settled_as_failed, Expected(["SECOND_ANSWER"], None, "ORDER_PAID", (2, 0, 0), "NOTHING_LEFT")),
    "another charge is pending": Case(_another_is_pending, Expected(["AMOUNT_DIFFERS"], 159000, "ORDER_PAID", (2, 0, 0), "OTHER_CHARGE_OPEN")),
    "another charge needs a check": Case(_another_needs_a_check, Expected(["AMOUNT_DIFFERS"], 159000, "ORDER_PAID", (2, 0, 0), "OTHER_CHARGE_OPEN")),
    "another charge is pending, after 30 minutes": Case(_another_is_pending, Expected(["AMOUNT_DIFFERS"], 159000, "ORDER_PAID", (2, 0, 0), "UNPAID_WILL_CANCEL"), {"minutes": 31}),
    # The job waits for the other one, so nothing is cancelled yet even now.
    "another charge needs a check, after 30 minutes": Case(_another_needs_a_check, Expected(["AMOUNT_DIFFERS"], 159000, "ORDER_PAID", (2, 0, 0), "OTHER_CHARGE_OPEN"), {"minutes": 31}),
    "wrong amount, then a second answer": Case(_wrong_then_second, Expected(["AMOUNT_DIFFERS", "SECOND_ANSWER"], 159000, "ORDER_PAID", (2, 0, 0), "CAN_PAY_AGAIN")),
    "a reference used before": Case(_reused, Expected(["REFERENCE_REUSED"], None, "ORDER_PAID", (2, 0, 0), "CAN_PAY_AGAIN")),
    # When the answer came decides, not when staff look at it.
    "a reference used before, after 30 minutes": Case(_reused, Expected(["REFERENCE_REUSED"], None, "ORDER_PAID", (2, 0, 0), "UNPAID_WILL_CANCEL"), {"minutes": 31}),
    "a reference used before, no time in the row": Case(_reused_without_a_time, Expected(["REFERENCE_REUSED"], None, "ORDER_PAID", (2, 0, 0), "UNPAID_WILL_CANCEL"), {"minutes": 31}),
    "a reference used before, answered late": Case(_reused_late, Expected(["REFERENCE_REUSED"], None, "LATE", (0, 2, 2), "UNPAID_WILL_CANCEL"), {"hours": 2}),
    "already paid": Case(_already_paid, Expected(["ALREADY_PAID"], None, "BLOCKED_ALREADY_PAID", (0, 0, 0), "STAYS_PAID")),
    "a reason nobody foresaw": Case(_unknown_reason, Expected(["OTHER"], None, "ORDER_PAID", (2, 0, 0), "CAN_PAY_AGAIN")),
}


def facts(session, order_id: int) -> dict:
    session.expire_all()
    orders = dict(session.execute(select(ShopOrder.shop_order_id, ShopOrder.status).where(ShopOrder.order_id == order_id)).all())
    refunds = session.scalar(select(func.count()).select_from(Refund).where(Refund.shop_order_id.in_(orders)))
    paid = session.scalar(select(func.count()).select_from(PaymentTxn).where(
        PaymentTxn.order_id == order_id, PaymentTxn.txn_type == "CHARGE", PaymentTxn.result_status == "SUCCESS"))
    return {"open": {i for i, st in orders.items() if st not in CLOSED}, "placed": {i for i, st in orders.items() if st == "PLACED"}, "closed": {i for i, st in orders.items() if st in CLOSED}, "refunds": refunds, "paid": paid}


@pytest.fixture
def desk(demo_client, session, fake_ocr, fixed_clock):
    p = placed(demo_client, session, fake_ocr, method="ONLINE")
    return {"c": demo_client, "p": p, "sp": support(demo_client, session), "clock": fixed_clock}


def _announced(desk, session, name: str) -> tuple[dict, dict, Expected]:
    k, c = CHARGES[name], desk["c"]
    txn = k.build(c, session, desk["p"], desk["clock"])
    if k.later:
        desk["clock"].advance(**k.later)
    [item] = [i for i in board(c, desk["sp"])["items"] if i["txn_id"] == txn["txn_id"]]
    return item, facts(session, desk["p"]["order"]["order_id"]), k.expected


@pytest.mark.parametrize("name", CHARGES)
def test_what_is_announced_for_confirming_a_charge_is_what_happens(desk, session, name):
    item, before, want = _announced(desk, session, name)
    assert (sorted(item["causes"]), item["reported_amount"]) == (want.causes, want.reported)
    said = item["if_confirmed"]
    assert said["outcome"] == want.confirmed
    assert (said["orders_kept"], said["orders_cancelled"], said["refunds_opened"]) == want.counts  # blocked: 0, 0, 0

    r = reconcile(desk["c"], desk["sp"], item["txn_id"], confirm=True)
    after = facts(session, desk["p"]["order"]["order_id"])
    if want.confirmed == "BLOCKED_ALREADY_PAID":
        assert err(r) == (409, "DUPLICATE_PAYMENT") and after == before
        return
    assert ok(r)["result_status"] == "SUCCESS" and after["paid"] == 1
    assert (len(after["open"]), len(before["open"] - after["open"]), after["refunds"] - before["refunds"]) == want.counts
    # The full amount of the order counts as paid, whatever the gateway reported.
    assert int(session.get(PaymentTxn, item["txn_id"]).amount) == item["amount"]
    assert item["txn_id"] not in {i["txn_id"] for i in board(desk["c"], desk["sp"])["items"]}


@pytest.mark.parametrize("name", CHARGES)
def test_what_is_announced_for_a_charge_that_failed_is_what_happens(desk, session, name):
    c, p = desk["c"], desk["p"]
    item, before, want = _announced(desk, session, name)
    said = item["if_failed"]["outcome"]
    assert said == want.failed
    assert ok(reconcile(c, desk["sp"], item["txn_id"], confirm=False))["result_status"] == "FAILED"
    after = facts(session, p["order"]["order_id"])
    assert (after["open"], after["refunds"]) == (before["open"], before["refunds"])  # nothing else moves at that moment
    again = c.post(f"/buyers/me/orders/{p['order']['order_id']}/payments", headers=p["hb"])
    if said == "CAN_PAY_AGAIN":
        assert after["paid"] == 0 and again.status_code == 201
    elif said == "UNPAID_WILL_CANCEL":
        assert after["paid"] == 0 and again.status_code == 409
        jobs.cancel_unpaid_orders()
        end = facts(session, p["order"]["order_id"])
        assert end["placed"] == set() and end["open"] == before["open"] - before["placed"]
    elif said == "OTHER_CHARGE_OPEN":
        assert after["paid"] == 0 and before["placed"] and err(again) == (409, "PAYMENT_EXISTS")
        jobs.cancel_unpaid_orders()  # the window is still open, or the job waits for the other charge: nothing is cancelled
        assert facts(session, p["order"]["order_id"]) == after
    elif said == "NOTHING_LEFT":
        assert after["paid"] == 0 and after["placed"] == set()
        if not after["open"]:
            assert again.status_code == 409
        desk["clock"].advance(minutes=31)
        jobs.cancel_unpaid_orders()
        assert facts(session, p["order"]["order_id"]) == after == {**before, "paid": 0}
    elif said == "STAYS_PAID":
        assert after["paid"] == 1 and err(again) == (409, "PAYMENT_EXISTS")
        order = ok(c.get(f"/buyers/me/orders/{p['order']['order_id']}", headers=p["hb"]))
        assert order["payment_status"] == "PAID"
    else:
        assert said == "BECOMES_UNPAID" and after["paid"] == 0
        desk["clock"].advance(minutes=31)  # then the job takes the PLACED ones; what a shop accepted goes on
        jobs.cancel_unpaid_orders()
        assert facts(session, p["order"]["order_id"])["open"] == before["open"] - before["placed"]


def test_the_list_says_what_is_needed_to_look_it_up_at_the_gateway(desk, session):
    c, p = desk["c"], desk["p"]
    assert board(c, desk["sp"]) == {"items": [], "total": 0, "page": 1, "page_size": 20}
    txn = _wrong(c, session, p, desk["clock"])
    [item] = board(c, desk["sp"])["items"]
    assert (item["txn_type"], item["order_id"], item["refund_id"], item["refund_status"]) == ("CHARGE", p["order"]["order_id"], None, None)
    assert sorted(item["shop_names"]) == ["Bếp Xanh", "Chay An"]
    assert (item["amount"], item["reported_amount"], item["is_simulated"]) == (160000, 159000, True)
    assert item["requested_at"].endswith("+07:00") and item["confirmed_at"].endswith("+07:00")
    # Settled, then the gateway answers once more: only what came after the settlement counts.
    ok(reconcile(c, desk["sp"], txn["txn_id"], confirm=True))
    ok(callback(c, txn["request_ref"], 160000))
    [item] = board(c, desk["sp"])["items"]
    assert (item["causes"], item["reported_amount"]) == (["SECOND_ANSWER"], None)
    ad = admin(c, session)
    assert board(c, ad)["total"] == 1 and board(c, ad, page=2, page_size=1)["items"] == []
    for h in (moderator(c, session), nobody(c, session)):
        assert err(c.get(PAYMENTS, headers=h)) == (403, "PERMISSION_DENIED")
    for bad in ({"page": 0}, {"page_size": 51}):
        assert err(c.get(PAYMENTS, headers=ad, params=bad)) == (422, "VALIDATION_ERROR")


# --- payouts that need a check -----------------------------------------------------------------------------------------------------

class Down:
    def create_payment(self, request_ref, amount):
        raise RuntimeError("gateway down")

    create_refund = create_payment


def _payout_wrong(c, s, ocr):
    a = approved(c, s, ocr, amount=20000)
    ok(callback(c, a["txn"]["request_ref"], 19000))
    return a, a["txn"]["txn_id"]


def _payout_second(c, s, ocr):
    a = approved(c, s, ocr, amount=20000)
    ok(callback(c, a["txn"]["request_ref"], 20000))
    ok(callback(c, a["txn"]["request_ref"], 20000))
    return a, a["txn"]["txn_id"]


def _payout_unexpected(c, s, ocr):
    """It could not be sent, so the refund failed; then the gateway answers it all the same."""
    k = case(c, s, ocr)
    rid = ok(open_refund(c, k["sp"], k["cid"], 20000), 201)["refund_id"]
    payment.set_gateway(Down())
    try:
        r = ok(decide(c, k["sp"], rid, "approve"))
    finally:
        payment.set_gateway(None)
    assert r["status"] == "FAILED"
    ok(callback(c, r["payments"][0]["request_ref"], 20000))
    return {**k, "refund_id": rid}, r["payments"][0]["txn_id"]


def _payout_sent_again_and_wrong(c, s, ocr):
    """The first try failed for good; the second one is the payment that needs a check."""
    a = approved(c, s, ocr, amount=20000)
    ok(refund_result(c, a["sp"], a["txn"]["txn_id"], "FAILED"))
    again = ok(decide(c, a["sp"], a["refund_id"], "retry"))["payments"][-1]
    assert again["txn_id"] != a["txn"]["txn_id"]
    ok(callback(c, again["request_ref"], 19000))
    return a, again["txn_id"]


def _payout_unexpected_and_sent_again(c, s, ocr):
    a, txn_id = _payout_unexpected(c, s, ocr)
    assert ok(decide(c, a["sp"], a["refund_id"], "retry"))["status"] == "APPROVED"
    return a, txn_id


PAYOUTS = {  # name: builder, causes, reported, refund now, outcome if confirmed, refund after, outcome if failed, refund after, other payouts
    "wrong amount": (_payout_wrong, ["AMOUNT_DIFFERS"], 19000, "APPROVED", "REFUND_COMPLETED", "COMPLETED", "REFUND_FAILED", "FAILED", 0),
    "a second answer": (_payout_second, ["SECOND_ANSWER"], None, "COMPLETED", "REFUND_UNCHANGED", "COMPLETED", "REFUND_UNCHANGED", "COMPLETED", 0),
    "an answer nobody waited for": (_payout_unexpected, ["UNEXPECTED_ANSWER"], None, "FAILED", "REFUND_UNCHANGED", "FAILED", "REFUND_UNCHANGED", "FAILED", 0),
    "answered, but sent again": (_payout_unexpected_and_sent_again, ["UNEXPECTED_ANSWER"], None, "APPROVED", "REFUND_COMPLETED", "COMPLETED", "REFUND_FAILED", "FAILED", 1),
    "sent again, wrong amount": (_payout_sent_again_and_wrong, ["AMOUNT_DIFFERS"], 19000, "APPROVED", "REFUND_COMPLETED", "COMPLETED", "REFUND_FAILED", "FAILED", 1),
}


@pytest.mark.parametrize("confirm", [True, False], ids=["confirmed", "failed"])
@pytest.mark.parametrize("name", PAYOUTS)
def test_what_is_announced_for_a_payout_is_what_happens(demo_client, session, fake_ocr, name, confirm):
    build, causes, reported, now, yes, after_yes, no, after_no, _ = PAYOUTS[name]
    a, txn_id = build(demo_client, session, fake_ocr)
    [item] = board(demo_client, a["sp"])["items"]
    assert (item["txn_id"], item["txn_type"], item["refund_id"], item["refund_status"]) == (txn_id, "REFUND", a["refund_id"], now)
    assert (item["causes"], item["reported_amount"], item["shop_names"], item["amount"]) == (causes, reported, ["Chay An"], 20000)
    assert (item["if_confirmed"]["outcome"], item["if_failed"]["outcome"]) == (yes, no)
    ok(reconcile(demo_client, a["sp"], txn_id, confirm))
    session.expire_all()
    status = session.get(Refund, a["refund_id"]).status
    assert status == (after_yes if confirm else after_no)
    if not confirm and no == "REFUND_FAILED":  # "gửi lại được"
        assert ok(decide(demo_client, a["sp"], a["refund_id"], "retry"))["status"] == "APPROVED"


@pytest.mark.parametrize("name", PAYOUTS)
def test_the_board_counts_the_other_tries_of_the_same_payout(demo_client, session, fake_ocr, name):
    """"Kiểm tra kỹ để không chuyển tiền hai lần" is shown from this number."""
    a, txn_id = PAYOUTS[name][0](demo_client, session, fake_ocr)
    [item] = board(demo_client, a["sp"])["items"]
    assert (item["txn_id"], item["other_payouts"]) == (txn_id, PAYOUTS[name][-1])


def test_the_codes_to_look_a_payment_up_at_the_gateway_are_on_the_board(desk, session):
    txn = _wrong(desk["c"], session, desk["p"], desk["clock"])
    [item] = board(desk["c"], desk["sp"])["items"]
    known = session.scalar(select(PaymentTxn.gateway_ref).where(PaymentTxn.txn_id == txn["txn_id"]))
    assert known and (item["request_ref"], item["gateway_ref"]) == (txn["request_ref"], known)


def test_a_charge_has_no_other_payouts(desk, session):
    _another_is_pending(desk["c"], session, desk["p"], desk["clock"])
    assert [i["other_payouts"] for i in board(desk["c"], desk["sp"])["items"]] == [0]


# --- the refunds -----------------------------------------------------------------------------------------------------------------------

def test_refunds_are_sorted_into_tabs_with_the_words_of_each_step(demo_client, session, fake_ocr):
    c = demo_client
    k = case(c, session, fake_ocr)
    sp, ad = k["sp"], admin(c, session)
    empty = board(c, sp, REFUNDS, tab="todo")
    assert (empty["items"], empty["total"], empty["counts"]) == ([], 0, {"todo": 0, "moving": 0, "done": 0, "failed": 0})
    new = lambda amount: ok(open_refund(c, sp, k["cid"], amount), 201)["refund_id"]  # noqa: E731
    ids = {n: new(1000 * n) for n in range(1, 8)}
    for n in (3, 4, 5, 6):
        ok(decide(c, sp, ids[n], "approve"))
    pay_of = lambda n: ok(c.get(f"/staff/refunds/{ids[n]}", headers=sp))["payments"][0]["txn_id"]  # noqa: E731
    ok(refund_result(c, sp, pay_of(4)))
    ok(refund_result(c, sp, pay_of(5), "FAILED"))
    ok(refund_result(c, sp, pay_of(6), "FAILED"))
    ok(decide(c, sp, ids[6], "retry"))
    ok(decide(c, sp, ids[7], "reject", reason="Không đủ căn cứ"))
    set_support_limit(session, 1500)
    ok(decide(c, sp, ids[2], "approve"))  # 2 000 > 1 500: goes to the Administrator

    tabs = {t: board(c, ad, REFUNDS, tab=t) for t in ("todo", "moving", "done", "failed")}
    assert {t: {i["refund_id"]: i["status"] for i in b["items"]} for t, b in tabs.items()} == {
        "todo": {ids[1]: "UNDER_REVIEW", ids[2]: "ESCALATED"}, "moving": {ids[3]: "APPROVED", ids[6]: "APPROVED"},
        "done": {ids[4]: "COMPLETED", ids[7]: "REJECTED"}, "failed": {ids[5]: "FAILED"}}
    assert all(b["counts"] == {"todo": 2, "moving": 2, "done": 2, "failed": 1} for b in tabs.values())

    done = next(i for i in tabs["done"]["items"] if i["refund_id"] == ids[4])
    assert (done["amount"], done["order_id"], done["shop_order_id"], done["shop_name"]) == (4000, k["order"]["order_id"], k["so1"], "Chay An")
    assert (done["source"], done["complaint_id"], done["decided_by_name"]) == ("COMPLAINT", k["cid"], "sp") and done["tracking_code"]
    assert done["opened_at"].endswith("+07:00") and done["decided_at"].endswith("+07:00")
    assert [x["result_status"] for x in done["payments"]] == ["SUCCESS"]
    again = next(i for i in tabs["moving"]["items"] if i["refund_id"] == ids[6])
    assert [x["result_status"] for x in again["payments"]] == ["FAILED", "PENDING"]  # both tries are shown
    fresh = next(i for i in tabs["todo"]["items"] if i["refund_id"] == ids[1])
    assert (fresh["decided_at"], fresh["decided_by_name"], fresh["payments"]) == (None, None, [])

    # What this person may do: the same block as on the page of a complaint.
    seen = {n: board(c, h, REFUNDS, tab="todo")["viewer"] for n, h in (("sp", sp), ("ad", ad))}
    assert (seen["sp"]["refund_limit"], seen["ad"]["refund_limit"]) == (1500, None)
    assert seen["sp"]["can_decide_refund"] and seen["ad"]["can_decide_refund"]
    assert seen["sp"] == ok(c.get(f"/staff/complaints/{k['cid']}", headers=sp))["viewer"]

    pages = [board(c, ad, REFUNDS, tab="todo", page=n, page_size=1) for n in (1, 2)]
    assert {p["items"][0]["refund_id"] for p in pages} == {ids[1], ids[2]} and pages[0]["total"] == 2
    for bad in ({"tab": "tat-ca"}, {"tab": "todo", "page": 0}, {"tab": "todo", "page_size": 51}):
        assert err(c.get(REFUNDS, headers=ad, params=bad)) == (422, "VALIDATION_ERROR"), bad
    assert err(c.get(REFUNDS, headers=nobody(c, session), params={"tab": "todo"})) == (403, "PERMISSION_DENIED")


def test_each_refund_says_where_it_comes_from(demo_client, session, fake_ocr, fixed_clock):
    c = demo_client
    p = placed(c, session, fake_ocr, method="ONLINE")
    ad = admin(c, session)
    ok(callback(c, pay(c, p)["request_ref"], 160000))
    ok(cancel(c, p["hb"], p["so1"]))
    ok(reject(c, p["h2"], p["so2"]))
    source = lambda: {i["shop_order_id"]: i["source"] for i in board(c, ad, REFUNDS, tab="todo", page_size=50)["items"]}  # noqa: E731
    assert source() == {p["so1"]: "BUYER_CANCELLED", p["so2"]: "SHOP_REFUSED"}

    def order(**kinds) -> dict:
        from tests.order_factories import put_item
        for x in ("p1", "p2"):
            assert put_item(c, p["hb"], p[x], 1).status_code == 200
        shops = {str(p[k]): kinds.get(k, "DELIVERY") for k in ("s1", "s2")}
        assert ok(c.post("/buyers/me/quotes", headers=p["hb"], json={"address_id": p["address_id"], "shops": shops}))["ready"]
        body = {"address_id": p["address_id"], "payment_method": "ONLINE", "request_key": f"source-{fixed_clock.value:%H%M%S%f}-{len(kinds)}", "shops": shops}
        o = ok(c.post("/buyers/me/orders", headers=p["hb"], json=body), 201)
        return {**o, "of": {s["seller_id"]: s["shop_order_id"] for s in o["shop_orders"]}}

    o = order(s2="PICKUP")
    charge = pay(c, p, o)
    ok(callback(c, charge["request_ref"], charge["amount"]))
    shipment = shipped(c, p["h1"], o["of"][p["s1"]])
    ok(seller_event(c, p["h1"], shipment))
    ok(demo_event(c, p["h1"], shipment, "FAILED"))
    ok(accept(c, p["h2"], o["of"][p["s2"]]))
    fixed_clock.advance(days=4)
    assert jobs.cancel_pickup_no_shows() == 1
    got = source()
    assert (got[o["of"][p["s1"]]], got[o["of"][p["s2"]]]) == ("DELIVERY_FAILED", "PICKUP_MISSED")

    late = order()
    charge = pay(c, p, late)
    fixed_clock.advance(minutes=31)
    ok(callback(c, charge["request_ref"], charge["amount"]))
    assert {source()[i] for i in late["of"].values()} == {"LATE_PAYMENT"}

    session.add(Refund(shop_order_id=p["so1"], amount=1000, reason="Lý do cũ không còn dùng", status="UNDER_REVIEW", opened_at=clock.now()))
    session.commit()
    assert "OTHER" in {i["source"] for i in board(c, ad, REFUNDS, tab="todo", page_size=50)["items"] if i["amount"] == 1000}


# --- the simulated payout answers once -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("first, second, status", [("SUCCESS", "SUCCESS", "COMPLETED"), ("SUCCESS", "FAILED", "COMPLETED"), ("FAILED", "SUCCESS", "FAILED")])
def test_pressing_the_simulated_payout_twice_repeats_the_first_answer(demo_client, session, fake_ocr, first, second, status):
    a = approved(demo_client, session, fake_ocr, amount=20000)
    one = ok(refund_result(demo_client, a["sp"], a["txn"]["txn_id"], first))
    two = ok(refund_result(demo_client, a["sp"], a["txn"]["txn_id"], second))
    assert one == two and two["result_status"] == first
    session.expire_all()
    assert session.get(Refund, a["refund_id"]).status == status and board(demo_client, a["sp"])["total"] == 0


def test_two_presses_of_the_simulated_payout_at_the_same_moment(demo_client, session, fake_ocr):
    a = approved(demo_client, session, fake_ocr, amount=20000)
    session.commit()
    press = lambda s: payments.demo_refund_result(s, a["txn"]["txn_id"], "SUCCESS")  # noqa: E731
    r = in_order(press, press)
    assert r.waited and refusal(r.second) is None and r.second.result_status == "SUCCESS"
    session.expire_all()
    assert session.get(Refund, a["refund_id"]).status == "COMPLETED"
    assert session.get(PaymentTxn, a["txn"]["txn_id"]).result_status == "SUCCESS"


def test_two_people_settling_the_same_payment_only_the_first_counts(desk, session):
    c, p = desk["c"], desk["p"]
    txn = _wrong(c, session, p, desk["clock"])
    from app.models import Staff
    staff = session.scalar(select(Staff.staff_id).where(Staff.email == "sp@san.vn"))
    session.commit()
    r = in_order(lambda s: payments.reconcile(s, staff, txn["txn_id"], "CONFIRM_SUCCESS", NOTE), lambda s: payments.reconcile(s, staff, txn["txn_id"], "MARK_FAILED", NOTE))
    assert r.waited and refusal(r.second) == "PAYMENT_NOT_RECONCILABLE"
    session.expire_all()
    assert session.get(PaymentTxn, txn["txn_id"]).result_status == "SUCCESS"
