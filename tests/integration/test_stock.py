"""Goods leave the batch at delivery, exactly once (owner's decision 2026-12-24, open-issues #98)."""

import json
import threading
import time

import pytest
from sqlalchemy import func, select, update

from app.core.db import new_session
from app.core.errors import AppError
from app.models import AuditLog, Batch, Buyer, StockReservation
from app.modules.orders import fulfilment, stock
from app.modules.orders import schemas as order_schemas
from app.modules.orders import service as order_service
from app.modules.products import rules
from app.modules.products import schemas as product_schemas
from app.modules.products import service as product_service
from tests.fulfilment_factories import accept, cancel, demo_event, placed, seller_event, shipped
from tests.integration.test_pickup import _confirm, _detail, _pickup_order
from tests.order_factories import FAR, buyer, market, on_sale, place, put_item, quote
from tests.refund_factories import admin, approved, refund_result


def batch(session, product_id: int) -> Batch:
    session.expire_all()
    return session.scalars(select(Batch).where(Batch.product_id == product_id)).one()


def available(client, product_id: int) -> int:
    return client.get(f"/products/{product_id}").json()["available_quantity"]


def rows(session, action: str) -> list[dict]:
    session.expire_all()
    return [{**json.loads(a.new_value), "old": json.loads(a.old_value), "batch_id": int(a.entity_id), "actor": a.actor_type} for a in session.scalars(
        select(AuditLog).where(AuditLog.entity_name == "BATCH", AuditLog.action == action).order_by(AuditLog.log_id))]


def on_the_way(client, h, shop_order_id: int) -> int:
    shipment = shipped(client, h, shop_order_id)
    assert seller_event(client, h, shipment).status_code == 200
    return shipment


def test_a_delivery_takes_the_goods_out_of_the_batch_once(demo_client, session, fake_ocr):
    p = placed(demo_client, session, fake_ocr, q2=0)  # 2 of 10
    assert available(demo_client, p["p1"]) == 8
    shipment = on_the_way(demo_client, p["h1"], p["so1"])
    assert batch(session, p["p1"]).quantity_on_hand == 10  # still the shop's until it is delivered
    assert demo_event(demo_client, p["h1"], shipment, "DELIVERED").status_code == 200
    b = batch(session, p["p1"])
    assert b.quantity_on_hand == 8 and available(demo_client, p["p1"]) == 8  # did not jump back to 10
    seen = next(x for x in demo_client.get(f"/sellers/me/products/{p['p1']}", headers=p["h1"]).json()["batches"])
    assert (seen["quantity_on_hand"], seen["reserved_quantity"], seen["available_quantity"]) == (8, 0, 8)
    again = demo_event(demo_client, p["h1"], shipment, "DELIVERED")
    assert (again.status_code, again.json()["error"]["code"]) == (409, "MILESTONE_EXISTS")
    assert demo_client.post(f"/buyers/me/shop-orders/{p['so1']}/confirm-receipt", headers=p["hb"]).status_code == 200
    assert batch(session, p["p1"]).quantity_on_hand == 8
    line = p["order"]["shop_orders"][0]["lines"][0]["line_id"]
    assert rows(session, "DELIVER") == [{"quantity_on_hand": 8, "delivered": 2, "shop_order_id": p["so1"], "line_ids": [line],
                                         "old": {"quantity_on_hand": 10}, "batch_id": b.batch_id, "actor": "PARTNER"}]


def test_a_pickup_takes_the_goods_too(client, session, fake_ocr):
    p = _pickup_order(client, session, fake_ocr)
    assert accept(client, p["h1"], p["so"]).status_code == 200
    code = _detail(client, p)["shop_orders"][0]["pickup_code"]
    assert _confirm(client, p, "SAI-MA-9999").status_code == 422 and batch(session, p["p1"]).quantity_on_hand == 10
    assert _confirm(client, p, code).status_code == 200
    assert _confirm(client, p, code).status_code == 409
    assert batch(session, p["p1"]).quantity_on_hand == 8 and len(rows(session, "DELIVER")) == 1


def test_released_goods_never_left(demo_client, session, fake_ocr):
    p = placed(demo_client, session, fake_ocr)
    assert cancel(demo_client, p["hb"], p["so2"]).status_code == 200
    shipment = on_the_way(demo_client, p["h1"], p["so1"])
    assert demo_event(demo_client, p["h1"], shipment, "FAILED").status_code == 200
    assert [batch(session, p[k]).quantity_on_hand for k in ("p1", "p2")] == [10, 10]
    assert [available(demo_client, p[k]) for k in ("p1", "p2")] == [10, 10] and rows(session, "DELIVER") == []


def test_a_refund_puts_nothing_back(demo_client, session, fake_ocr):
    c = approved(demo_client, session, fake_ocr)
    txn = demo_client.get(f"/staff/complaints/{c['cid']}", headers=c["sp"]).json()["refunds"][0]["payments"][0]["txn_id"]
    assert refund_result(demo_client, admin(demo_client, session), txn).status_code == 200
    assert batch(session, c["p1"]).quantity_on_hand == 8 and available(demo_client, c["p1"]) == 8


def test_a_line_from_two_batches_lowers_each_by_its_part(demo_client, session, fake_ocr):
    m = market(demo_client, session, fake_ocr)
    p = on_sale(demo_client, m["h1"], m["ref"], fake_ocr, product_name="Hai lô", batches=((FAR, 3), ("2099-01-01", 5)))
    put_item(demo_client, m["hb"], p, 6)
    quote(demo_client, m["hb"], m["address_id"])
    so = place(demo_client, m["hb"], m["address_id"]).json()["shop_orders"][0]["shop_order_id"]
    assert demo_event(demo_client, m["h1"], on_the_way(demo_client, m["h1"], so), "DELIVERED").status_code == 200
    session.expire_all()
    assert [b.quantity_on_hand for b in session.scalars(select(Batch).where(Batch.product_id == p).order_by(Batch.batch_id))] == [0, 2]


def test_never_below_zero_and_the_gap_is_recorded(demo_client, session, fake_ocr):
    p = placed(demo_client, session, fake_ocr, q2=0)
    shipment = on_the_way(demo_client, p["h1"], p["so1"])
    session.execute(update(Batch).where(Batch.product_id == p["p1"]).values(quantity_on_hand=1))  # by hand in the database
    session.commit()
    assert demo_event(demo_client, p["h1"], shipment, "DELIVERED").status_code == 200  # the goods did arrive
    assert batch(session, p["p1"]).quantity_on_hand == 0
    assert (rows(session, "DELIVER")[0]["delivered"], rows(session, "DELIVER")[0]["shortage"]) == (2, 1)


def test_the_shop_cannot_overwrite_a_number_that_changed_under_it(demo_client, session, fake_ocr):
    p = placed(demo_client, session, fake_ocr, q2=0)
    b = batch(session, p["p1"]).batch_id
    demo_event(demo_client, p["h1"], on_the_way(demo_client, p["h1"], p["so1"]), "DELIVERED")
    fix = lambda **kw: demo_client.patch(f"/sellers/me/batches/{b}", headers=p["h1"], json=kw)  # noqa: E731
    r = fix(quantity_on_hand=12, expected_quantity=10)
    assert (r.status_code, r.json()["error"]["code"], r.json()["error"]["details"]) == (409, "BATCH_QUANTITY_CHANGED", {"quantity_on_hand": 8})
    assert fix(quantity_on_hand=12, expected_quantity=8).json()["quantity_on_hand"] == 12
    assert "expected_quantity" not in rows(session, "UPDATE")[0]


# --- races: every writer of a batch goes through rules.lock_batches ------------------------------------------

def race(monkeypatch, first, second):
    """`first` holds its batch locks for a while; `second` starts meanwhile and has to wait."""
    real, started = rules.lock_batches, threading.Event()

    def slow(session, ids):
        out = real(session, ids)
        if threading.current_thread().name == "first" and not started.is_set():
            started.set()
            time.sleep(0.6)
        return out

    monkeypatch.setattr(rules, "lock_batches", slow)
    results = {}

    def worker(name, fn):
        s = new_session()
        try:
            results[name] = fn(s)
            s.commit()
        except AppError as exc:
            s.rollback()
            results[name] = exc
        except Exception as exc:  # a deadlock would land here
            s.rollback()
            results[name] = exc
        finally:
            s.close()

    threads = [threading.Thread(target=worker, args=(n, f), name=n) for n, f in (("first", first), ("second", second))]
    threads[0].start()
    assert started.wait(10)
    threads[1].start()
    for t in threads:
        t.join()
    monkeypatch.setattr(rules, "lock_batches", real)
    return results["first"], results["second"]


def deliver(seller_id: int, shipment_id: int):
    return lambda s: fulfilment.record_event(s, seller_id, shipment_id, "DELIVERED", None, "SIMULATED")


def order_of(client, m, product_id: int, quantity: int, email: str) -> dict:
    h, address = buyer(client, email=email)
    assert put_item(client, h, product_id, quantity).status_code == 200
    assert quote(client, h, address).json()["ready"]
    return {"h": h, "address": address, "go": lambda: place(client, h, address).json()["shop_orders"][0]["shop_order_id"]}


def test_two_deliveries_from_one_batch_at_once(demo_client, session, fake_ocr, monkeypatch):
    m = market(demo_client, session, fake_ocr)
    ships = [on_the_way(demo_client, m["h1"], order_of(demo_client, m, m["p1"], q, f"b{q}@example.com")["go"]()) for q in (2, 3)]
    out = race(monkeypatch, deliver(m["s1"], ships[0]), deliver(m["s1"], ships[1]))
    assert not any(isinstance(r, Exception) for r in out), out
    assert batch(session, m["p1"]).quantity_on_hand == 5
    assert [(r["old"]["quantity_on_hand"], r["quantity_on_hand"]) for r in rows(session, "DELIVER")] == [(10, 8), (8, 5)]


def test_the_same_delivery_reported_twice_at_once(demo_client, session, fake_ocr, monkeypatch):
    p = placed(demo_client, session, fake_ocr, q2=0)
    shipment = on_the_way(demo_client, p["h1"], p["so1"])
    first, second = race(monkeypatch, deliver(p["s1"], shipment), deliver(p["s1"], shipment))
    assert not isinstance(first, Exception) and second.code == "MILESTONE_EXISTS"
    assert batch(session, p["p1"]).quantity_on_hand == 8 and len(rows(session, "DELIVER")) == 1


@pytest.mark.parametrize("delivery_first", [True, False])
def test_a_delivery_racing_with_a_checkout_never_oversells(demo_client, session, fake_ocr, monkeypatch, delivery_first):
    """10 in the batch: 7 ordered by A, and B wants 4. Not enough before, during or after A's delivery."""
    m = market(demo_client, session, fake_ocr)
    b = order_of(demo_client, m, m["p1"], 4, "b@example.com")  # in the cart before A orders
    shipment = on_the_way(demo_client, m["h1"], order_of(demo_client, m, m["p1"], 7, "a@example.com")["go"]())
    buyer_id = session.scalar(select(Buyer.buyer_id).where(Buyer.email == "b@example.com"))
    checkout = lambda s: order_service.place_order(s, buyer_id, order_schemas.OrderIn(  # noqa: E731
        address_id=b["address"], payment_method="COD", request_key="race-checkout"))
    pair = (deliver(m["s1"], shipment), checkout)
    out = race(monkeypatch, *(pair if delivery_first else pair[::-1]))
    delivered, bought = out if delivery_first else out[::-1]
    assert not isinstance(delivered, Exception) and bought.code == "INSUFFICIENT_STOCK"
    assert batch(session, m["p1"]).quantity_on_hand == 3
    assert session.scalar(select(func.count()).select_from(StockReservation)) == 1


@pytest.mark.parametrize("delivery_first", [True, False])
def test_a_delivery_racing_with_the_shops_own_edit(demo_client, session, fake_ocr, monkeypatch, delivery_first):
    p = placed(demo_client, session, fake_ocr, q2=0)
    shipment, b = on_the_way(demo_client, p["h1"], p["so1"]), batch(session, p["p1"]).batch_id
    from app.models import Seller
    edit = lambda s: product_service.update_batch(s, s.get(Seller, p["s1"]), b, product_schemas.BatchPatchIn(  # noqa: E731
        quantity_on_hand=20, expected_quantity=10))
    pair = (deliver(p["s1"], shipment), edit)
    out = race(monkeypatch, *(pair if delivery_first else pair[::-1]))
    delivered, edited = out if delivery_first else out[::-1]
    assert not isinstance(delivered, Exception)
    if delivery_first:
        assert edited.code == "BATCH_QUANTITY_CHANGED" and batch(session, p["p1"]).quantity_on_hand == 8
    else:
        assert not isinstance(edited, Exception) and batch(session, p["p1"]).quantity_on_hand == 18


@pytest.mark.parametrize("delivery_first", [True, False])
def test_batches_are_locked_in_one_order_so_nobody_deadlocks(demo_client, session, fake_ocr, monkeypatch, delivery_first):
    """The product with the lower id has the batch with the higher id: locking in the order of the products would deadlock."""
    m = market(demo_client, session, fake_ocr)
    low = on_sale(demo_client, m["h1"], m["ref"], fake_ocr, product_name="Trước", batches=())
    high = on_sale(demo_client, m["h1"], m["ref"], fake_ocr, product_name="Sau", batches=((FAR, 10),))
    demo_client.post(f"/sellers/me/products/{low}/batches", headers=m["h1"], json={"batch_code": "MUON", "expiry_date": FAR, "quantity_on_hand": 10})
    assert batch(session, low).batch_id > batch(session, high).batch_id
    people = []
    for email in ("a@example.com", "b@example.com"):
        h, address = buyer(demo_client, email=email)
        for p in (low, high):
            put_item(demo_client, h, p, 2)
        assert quote(demo_client, h, address).json()["ready"]
        people.append((h, address))
    so = place(demo_client, *people[0]).json()["shop_orders"][0]["shop_order_id"]
    shipment = on_the_way(demo_client, m["h1"], so)
    buyer_id = session.scalar(select(Buyer.buyer_id).where(Buyer.email == "b@example.com"))
    pair = (deliver(m["s1"], shipment), lambda s: order_service.place_order(s, buyer_id, order_schemas.OrderIn(
        address_id=people[1][1], payment_method="COD", request_key="race-two-batches")))
    out = race(monkeypatch, *(pair if delivery_first else pair[::-1]))
    assert not any(isinstance(r, Exception) for r in out), out
    assert [batch(session, p).quantity_on_hand for p in (low, high)] == [8, 8]
    assert [available(demo_client, p) for p in (low, high)] == [6, 6]


# --- deliveries from before the change -------------------------------------------------------------------------

@pytest.fixture
def old_delivery(demo_client, session, fake_ocr, monkeypatch):
    """2 of 10 delivered by the old code: FULFILLED, nothing subtracted, no BATCH row in the audit log."""
    p = placed(demo_client, session, fake_ocr, q2=0)
    with monkeypatch.context() as old:
        old.setattr(stock, "fulfil", lambda s, so, actor, now: s.execute(update(StockReservation).values(status="FULFILLED", closed_at=now)))
        assert demo_event(demo_client, p["h1"], on_the_way(demo_client, p["h1"], p["so1"]), "DELIVERED").status_code == 200
    assert batch(session, p["p1"]).quantity_on_hand == 10 and rows(session, "DELIVER") == []
    return p


def run(answer=None, **kw) -> tuple[int, list[str]]:
    from app.cli import correct_batch_stock
    asked = []

    def ask(question):
        asked.append(question)
        return question.split("(")[1].split(")")[0] if answer is None else answer

    return correct_batch_stock(ask=ask, **kw), asked


def test_the_correction_shows_asks_and_subtracts_once(demo_client, session, old_delivery, capsys):
    p = old_delivery
    code, asked = run(answer="sai tên")
    assert code == 1 and len(asked) == 1 and batch(session, p["p1"]).quantity_on_hand == 10  # shown, not written
    assert "tồn 10, đã giao chưa trừ 2" in capsys.readouterr().out
    h, address = buyer(demo_client, email="moi@example.com")  # a delivery made by the new code
    put_item(demo_client, h, p["p1"], 3)
    quote(demo_client, h, address)
    so = place(demo_client, h, address).json()["shop_orders"][0]["shop_order_id"]
    demo_event(demo_client, p["h1"], on_the_way(demo_client, p["h1"], so), "DELIVERED")
    assert batch(session, p["p1"]).quantity_on_hand == 7
    assert run()[0] == 0 and batch(session, p["p1"]).quantity_on_hand == 5  # only the old 2
    assert run() == (0, []) and batch(session, p["p1"]).quantity_on_hand == 5  # nothing left, nothing asked
    assert [(r["old"]["quantity_on_hand"], r["quantity_on_hand"], r["delivered"], r["actor"]) for r in rows(session, "CORRECT_STOCK")] == [(7, 5, 2, "SYSTEM")]


def test_a_number_the_shop_typed_after_the_delivery_is_left_alone(demo_client, session, old_delivery, capsys):
    p = old_delivery
    b = batch(session, p["p1"]).batch_id
    assert demo_client.patch(f"/sellers/me/batches/{b}", headers=p["h1"], json={"quantity_on_hand": 8}).status_code == 200
    assert run() == (0, []) and batch(session, p["p1"]).quantity_on_hand == 8
    assert "--include-edited" in capsys.readouterr().out
    assert run(include_edited=True)[0] == 0 and batch(session, p["p1"]).quantity_on_hand == 6


def test_the_correction_never_goes_below_what_open_orders_hold(demo_client, session, old_delivery):
    p = old_delivery
    h, address = buyer(demo_client, email="moi@example.com")
    put_item(demo_client, h, p["p1"], 9)  # possible only because the old 2 were never subtracted
    quote(demo_client, h, address)
    assert place(demo_client, h, address).status_code == 201
    assert run()[0] == 0
    assert batch(session, p["p1"]).quantity_on_hand == 9 and rows(session, "CORRECT_STOCK")[0]["shortage"] == 1
    assert demo_client.get(f"/sellers/me/products/{p['p1']}", headers=p["h1"]).json()["available_quantity"] == 0
    assert stock.find_corrections(session) == []
