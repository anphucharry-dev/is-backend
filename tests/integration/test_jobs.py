"""Scheduled job: an ONLINE order whose CHARGE is not SUCCESS 30 minutes after placed_at is cancelled
by SYSTEM and its reservations released once (ERD §8; Decisions 2026-12-15 M5a, #43, #49)."""

import logging
from datetime import timedelta

import pytest
from sqlalchemy import func, select, update

from app import jobs
from app.models import AuditLog, Order, PaymentTxn, ShopOrder, StockReservation
from tests.order_factories import market, place, ready_cart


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


def test_needs_check_charge_is_still_cancelled_with_a_warning(client, session, m, fixed_clock, caplog):
    order_id = _order(client, m)
    txn = client.post(f"/buyers/me/orders/{order_id}/payments", headers=m["hb"]).json()
    session.execute(update(PaymentTxn).where(PaymentTxn.txn_id == txn["txn_id"]).values(result_status="NEEDS_CHECK"))
    session.commit()
    fixed_clock.advance(minutes=31)
    with caplog.at_level(logging.WARNING, logger="app.jobs"):
        assert jobs.cancel_unpaid_orders() == 1
    assert "NEEDS_CHECK" in caplog.text and str(order_id) in caplog.text
    assert {s.status for s in _shop_orders(session, order_id)} == {"CANCELLED"}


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
