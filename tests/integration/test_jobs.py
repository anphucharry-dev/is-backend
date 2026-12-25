"""Scheduled job: an ONLINE order whose CHARGE is not SUCCESS 30 minutes after placed_at is cancelled
by SYSTEM and its reservations released once (ERD §8; Decisions 2026-12-15 M5a, #43, #49)."""

from datetime import timedelta

import pytest
from sqlalchemy import func, select, update

from app import jobs
from app.models import AuditLog, Order, PaymentTxn, Refund, ShopOrder, StockReservation
from tests.order_factories import market, place, ready_cart
from tests.refund_factories import callback, support


@pytest.fixture
def m(client, session, fake_ocr):
    return market(client, session, fake_ocr)


def _order(client, m, method="ONLINE") -> int:
    ready_cart(client, m)
    return place(client, m["hb"], m["address_id"], payment_method=method).json()["order_id"]


def _shop_orders(session, order_id):
    session.expire_all()
    return session.scalars(select(ShopOrder).where(ShopOrder.order_id == order_id)).all()


def test_unpaid_online_order_is_cancelled_after_30_minutes_not_before(client, session, m, fixed_clock):
    order_id = _order(client, m)
    fixed_clock.advance(minutes=29, seconds=59)
    assert jobs.cancel_unpaid_orders() == 0
    assert {s.status for s in _shop_orders(session, order_id)} == {"PLACED"}
    fixed_clock.advance(seconds=1)
    assert jobs.cancel_unpaid_orders() == 1
    rows = _shop_orders(session, order_id)
    assert {(s.status, s.cancelled_by) for s in rows} == {("CANCELLED", "SYSTEM")}
    assert all(s.cancel_reason and s.status_updated_at == fixed_clock.value for s in rows)
    assert set(session.scalars(select(StockReservation.status))) == {"RELEASED"}
    assert session.scalar(select(func.count()).select_from(AuditLog).where(
        AuditLog.entity_name == "SHOP_ORDER", AuditLog.action == "CANCEL", AuditLog.actor_type == "SYSTEM")) == 2
    detail = client.get(f"/products/{m['p1']}").json()
    assert detail["available_quantity"] == 10  # released stock is sellable again


def test_second_run_releases_nothing_more(client, session, m, fixed_clock):
    order_id = _order(client, m)
    fixed_clock.advance(minutes=31)
    assert jobs.cancel_unpaid_orders() == 1
    assert jobs.cancel_unpaid_orders() == 0
    session.expire_all()
    assert session.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == "CANCEL")) == 2
    assert len(_shop_orders(session, order_id)) == 2


def test_paid_and_cod_orders_are_left_alone(client, session, m, fixed_clock):
    online = _order(client, m)
    txn = client.post(f"/buyers/me/orders/{online}/payments", headers=m["hb"]).json()
    session.execute(update(PaymentTxn).where(PaymentTxn.txn_id == txn["txn_id"]).values(result_status="SUCCESS"))
    session.commit()
    cod = _order(client, m, method="COD")
    fixed_clock.advance(hours=2)
    assert jobs.cancel_unpaid_orders() == 0
    assert {s.status for s in _shop_orders(session, online) + _shop_orders(session, cod)} == {"PLACED"}


def test_orders_placed_before_the_job_existed_are_swept(client, session, m, fixed_clock):
    """#43: no start date; an M4 order placed days ago is cancelled on the first run."""
    order_id = _order(client, m)
    session.execute(update(Order).where(Order.order_id == order_id).values(placed_at=fixed_clock.value - timedelta(days=3)))
    session.commit()
    assert jobs.cancel_unpaid_orders() == 1
    assert {s.status for s in _shop_orders(session, order_id)} == {"CANCELLED"}


# --- an order whose payment is being checked waits (Decisions 2026-12-25, open issue 100) --------------------------------------
# Two shops, one online order of 60 000 + 45 000 + fees. Reconciling is done by Support through the API.

@pytest.fixture
def held(client, session, m, fixed_clock):
    """An online order with a charge that is still PENDING, and what a test does with it."""
    order_id = _order(client, m)
    txn = client.post(f"/buyers/me/orders/{order_id}/payments", headers=m["hb"]).json()
    return _Held(client, session, order_id, txn, support(client, session), fixed_clock)


class _Held:
    def __init__(self, client, session, order_id, txn, sp, clock):
        self.client, self.session, self.order_id, self.txn, self.sp, self.clock = client, session, order_id, txn, sp, clock

    def answer(self, off: int = -1000, gateway_ref: str | None = None) -> None:
        r = callback(self.client, self.txn["request_ref"], self.txn["amount"] + off, gateway_ref=gateway_ref)
        assert r.status_code == 200 and r.json()["result_status"] == "NEEDS_CHECK", r.text

    def reuse(self) -> None:
        """The reference of this answer belongs to another transaction already."""
        if self.session.scalar(select(PaymentTxn.txn_id).where(PaymentTxn.gateway_ref == "GW-USED-BEFORE")) is None:
            self.extra("FAILED", "older-charge", "GW-USED-BEFORE")
        self.answer(off=0, gateway_ref="GW-USED-BEFORE")

    def extra(self, status: str, ref: str, gateway_ref: str | None = None) -> int:
        row = PaymentTxn(order_id=self.order_id, txn_type="CHARGE", request_ref=ref, gateway_ref=gateway_ref, amount=self.txn["amount"],
                         send_status="SENT", result_status=status, is_simulated=True, requested_at=self.clock.value, confirmed_at=self.clock.value)
        self.session.add(row)
        self.session.commit()
        return row.txn_id

    def settle(self, decision: str, txn_id: int | None = None) -> None:
        r = self.client.post(f"/staff/payments/{txn_id or self.txn['txn_id']}/reconcile", headers=self.sp, json={"decision": decision, "note": "Đã tra ở cổng"})
        assert r.status_code == 200, r.text

    def arrived(self):
        self.session.expire_all()
        return self.session.get(PaymentTxn, self.txn["txn_id"]).confirmed_at

    def state(self) -> tuple:
        """Statuses of the shop orders and of their reservations, cancellations in the log, refunds."""
        orders = _shop_orders(self.session, self.order_id)
        count = lambda stmt: self.session.scalar(select(func.count()).select_from(stmt.subquery()))  # noqa: E731
        return ({s.status for s in orders}, set(self.session.scalars(select(StockReservation.status))),
                count(select(AuditLog.log_id).where(AuditLog.entity_name == "SHOP_ORDER", AuditLog.action == "CANCEL")),
                count(select(Refund.refund_id)))


WAITS = ({"PLACED"}, {"RESERVED"}, 0, 0)
UNPAID = ({"CANCELLED"}, {"RELEASED"}, 2, 0)
LATE = ({"CANCELLED"}, {"RELEASED"}, 2, 2)  # the money came too late: both cancelled, both paid back


def test_an_answer_in_time_keeps_the_order_however_late_staff_settle_it(held):
    held.clock.advance(minutes=29, seconds=59)
    held.answer()
    held.clock.advance(hours=5)
    assert jobs.cancel_unpaid_orders() == 0 and held.state() == WAITS
    held.settle("CONFIRM_SUCCESS")
    assert jobs.cancel_unpaid_orders() == 0 and held.state() == WAITS


def test_the_shop_can_accept_an_order_that_waited(held, m):
    held.answer()
    held.clock.advance(hours=5)
    so = next(s for s in _shop_orders(held.session, held.order_id) if s.seller_id == m["s1"]).shop_order_id
    accept = lambda: held.client.post(f"/sellers/me/shop-orders/{so}/accept", headers=m["h1"])  # noqa: E731
    assert jobs.cancel_unpaid_orders() == 0 and accept().status_code == 409  # not paid yet
    held.settle("CONFIRM_SUCCESS")
    assert accept().status_code == 200


def test_an_answer_at_the_deadline_is_late(held):
    held.clock.advance(minutes=30)
    held.answer()
    assert jobs.cancel_unpaid_orders() == 0 and held.state() == WAITS  # nobody has decided yet
    held.clock.advance(hours=2)
    held.settle("CONFIRM_SUCCESS")
    assert held.state() == LATE
    assert jobs.cancel_unpaid_orders() == 0 and held.state() == LATE


def test_a_payment_marked_failed_after_the_window_is_cancelled_by_the_next_run_once(held, m):
    held.answer()
    held.clock.advance(hours=3)
    held.settle("MARK_FAILED")
    assert held.state() == WAITS  # settling itself cancels nothing
    assert jobs.cancel_unpaid_orders() == 1 and held.state() == UNPAID
    assert held.client.get(f"/products/{m['p1']}").json()["available_quantity"] == 10
    assert jobs.cancel_unpaid_orders() == 0 and held.state() == UNPAID


def test_a_payment_marked_failed_inside_the_window_leaves_the_buyer_the_rest_of_it(held):
    held.answer()
    held.clock.advance(minutes=10)
    held.settle("MARK_FAILED")
    assert jobs.cancel_unpaid_orders() == 0 and held.state() == WAITS
    held.clock.advance(minutes=19, seconds=59)
    assert jobs.cancel_unpaid_orders() == 0 and held.state() == WAITS
    held.clock.advance(seconds=1)
    assert jobs.cancel_unpaid_orders() == 1 and held.state() == UNPAID


@pytest.mark.parametrize("minutes, end", [(29, WAITS), (31, LATE)], ids=["in time", "late"])
@pytest.mark.parametrize("older_row", [False, True], ids=["new row", "row without a time"])
def test_a_reused_reference_is_judged_by_when_its_answer_came(held, minutes, end, older_row):
    held.clock.advance(minutes=minutes)
    came = held.clock.value
    held.reuse()
    assert held.arrived() == came
    held.clock.advance(minutes=7)
    held.reuse()  # the gateway says it again: the first time stays
    assert held.arrived() == came
    if older_row:  # written before 2026-12-25: only the log knows when it was set aside
        held.session.execute(update(PaymentTxn).where(PaymentTxn.txn_id == held.txn["txn_id"]).values(confirmed_at=None))
        held.session.commit()
    held.clock.advance(days=1)
    assert jobs.cancel_unpaid_orders() == 0 and held.state() == WAITS
    held.settle("CONFIRM_SUCCESS")
    assert held.state() == end and held.arrived() == came
    assert held.session.get(PaymentTxn, held.txn["txn_id"]).gateway_ref is None  # the reference belongs to the other one
    assert jobs.cancel_unpaid_orders() == 0 and held.state() == end


@pytest.mark.parametrize("first, second, end", [(10, 20, WAITS), (10, 40, LATE), (31, 40, LATE)],
                         ids=["both in time", "the second one late", "both late"])
def test_after_a_reused_reference_the_usable_answer_decides(held, first, second, end):
    """The gateway answers twice: first with a reference that is used already, then with one of its own. The second answer
    settles the payment without staff, and its own time counts."""
    held.clock.advance(minutes=first)
    held.reuse()
    held.clock.advance(minutes=second - first)
    assert jobs.cancel_unpaid_orders() == 0 and held.state() == WAITS  # still being checked, also after the 30 minutes
    r = callback(held.client, held.txn["request_ref"], held.txn["amount"], gateway_ref="GW-OF-ITS-OWN")
    assert r.status_code == 200 and r.json()["result_status"] == "SUCCESS", r.text
    assert held.arrived() == held.clock.value and held.state() == end
    held.clock.advance(hours=5)
    assert jobs.cancel_unpaid_orders() == 0 and held.state() == end


def test_after_a_reused_reference_a_late_usable_answer_with_a_wrong_amount_is_late(held):
    held.clock.advance(minutes=10)
    held.reuse()
    held.clock.advance(minutes=30)
    held.answer(gateway_ref="GW-OF-ITS-OWN")
    late = held.clock.value
    held.clock.advance(hours=5)
    assert jobs.cancel_unpaid_orders() == 0 and held.arrived() == late and held.state() == WAITS
    held.settle("CONFIRM_SUCCESS")
    assert held.arrived() == late and held.state() == LATE


def test_a_second_payment_still_being_checked_holds_the_order(held):
    held.answer()
    other = held.extra("NEEDS_CHECK", "second-charge")
    held.clock.advance(hours=1)
    held.settle("MARK_FAILED")
    assert jobs.cancel_unpaid_orders() == 0 and held.state() == WAITS
    held.settle("MARK_FAILED", other)
    assert jobs.cancel_unpaid_orders() == 1 and held.state() == UNPAID


def test_scheduler_is_off_in_tests_and_registers_the_job():
    from app.core.config import get_settings
    assert get_settings().scheduler_enabled is False
    scheduler = jobs.build_scheduler()
    assert "cancel_unpaid_orders" in [j.id for j in scheduler.get_jobs()]  # exact list: M5b test below


# --- M5b ----------------------------------------------------------------------------------------------

def test_cancel_job_never_overwrites_a_rejected_shop_order(client, session, m, fixed_clock):
    order_id = _order(client, m)
    so2 = next(s for s in _shop_orders(session, order_id) if s.seller_id == m["s2"])
    r = client.post(f"/sellers/me/shop-orders/{so2.shop_order_id}/reject", headers=m["h2"], json={"reason": "Hết hàng"})
    assert r.status_code == 200
    fixed_clock.advance(minutes=31)
    assert jobs.cancel_unpaid_orders() == 1
    rows = {s.seller_id: (s.status, s.cancelled_by) for s in _shop_orders(session, order_id)}
    assert rows == {m["s1"]: ("CANCELLED", "SYSTEM"), m["s2"]: ("REJECTED", None)}


def test_delivered_shop_order_completes_3_days_after_the_delivered_event(demo_client, session, fake_ocr, fixed_clock):
    from tests.fulfilment_factories import demo_event, placed, shipped
    p = placed(demo_client, session, fake_ocr, q2=0)
    shipment_id = shipped(demo_client, p["h1"], p["so1"])
    demo_event(demo_client, p["h1"], shipment_id, "PICKED_UP")
    demo_event(demo_client, p["h1"], shipment_id, "DELIVERED")
    fixed_clock.advance(days=3, seconds=-1)
    assert jobs.complete_delivered_orders() == 0
    fixed_clock.advance(seconds=1)
    assert jobs.complete_delivered_orders() == 1
    assert jobs.complete_delivered_orders() == 0
    [so] = _shop_orders(session, p["order"]["order_id"])
    assert so.status == "COMPLETED"
    assert session.scalar(select(func.count()).select_from(AuditLog).where(
        AuditLog.entity_name == "SHOP_ORDER", AuditLog.action == "COMPLETE", AuditLog.actor_type == "SYSTEM")) == 1


def test_scheduler_registers_the_completion_job():
    assert {j.id for j in jobs.build_scheduler().get_jobs()} == {"cancel_unpaid_orders", "complete_delivered_orders", "cancel_pickup_no_shows",
                                                                "expire_documents"}
