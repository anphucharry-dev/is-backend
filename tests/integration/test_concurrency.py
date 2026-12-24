"""README fixed fact: at most one PENDING seller_application per seller, guarded with
SELECT ... FOR UPDATE because MySQL has no partial unique index. Also: two moderators
deciding the same round at once, only one wins."""

import threading
import time
from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.core import clock
from app.core.db import new_session
from app.core.errors import AppError
from app.models import SellerApplication, SellerDecision
from app.modules.sellers import schemas, service
from app.modules.staff import service as staff_service
from app.shared.audit import Actor
from tests.factories import (
    application_payload,
    create_staff,
    register_seller,
    seed_roles,
    seller_reference_data,
)


def _run_together(n, fn):
    barrier = threading.Barrier(n)
    results: list[object] = [None] * n

    def worker(i):
        s = new_session()
        try:
            barrier.wait()
            results[i] = fn(s, i)
            s.commit()
        except AppError as exc:
            s.rollback()
            results[i] = exc
        finally:
            s.close()

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results


def test_parallel_submissions_leave_exactly_one_pending_round(client, session):
    ref = seller_reference_data(session)
    seller_id = register_seller(client, ref).json()["seller_id"]
    payload = schemas.ApplicationIn(**application_payload(ref))

    _run_together(5, lambda s, i: service.submit_round(s, seller_id, payload, [], []))

    session.expire_all()
    rows = session.scalars(select(SellerApplication).where(SellerApplication.seller_id == seller_id)).all()
    assert sorted(a.round_no for a in rows) == [1, 2, 3, 4, 5, 6]
    assert [a.round_no for a in rows if a.status == "PENDING"] == [6]


def test_two_moderators_deciding_the_same_round_only_one_wins(client, session, monkeypatch):
    # decide_application calls clock.today() right after its PENDING check. Sleeping there widens the
    # read-then-write window so that, without the row lock, both moderators would pass the check.
    real_today = clock.today

    def slow_today():
        time.sleep(0.3)
        return real_today()

    ref = seller_reference_data(session)
    seed_roles(session)
    mods = [create_staff(session, f"mod{i}@san.vn", ["Moderator"]) for i in range(2)]
    application_id = register_seller(client, ref).json()["application_id"]
    decision = schemas.DecisionIn(decision="REJECT", reason="Không đạt")
    monkeypatch.setattr(clock, "today", slow_today)

    results = _run_together(2, lambda s, i: staff_service.decide_application(s, Actor.staff(mods[i]), application_id, decision))

    errors = [r for r in results if isinstance(r, AppError)]
    assert len(errors) == 1 and errors[0].code == "APPLICATION_NOT_PENDING"
    assert session.scalar(select(func.count()).select_from(SellerDecision)) == 1


# --- M2: product versions (at most one DRAFT, one PENDING, one decision per version) ------------

def _slow(monkeypatch, name):
    """Sleep inside clock.<name>() so that, without the product row lock, parallel requests would
    all pass their read-then-write check (same trick as the moderator test above)."""
    real = getattr(clock, name)

    def slow():
        time.sleep(0.3)
        return real()

    monkeypatch.setattr(clock, name, slow)


def _product_setup(client, session, fake_ocr):
    from tests.product_factories import active_seller, product_reference, submitted_version

    ref = product_reference(session)
    seller_id, h = active_seller(client, session, ref)
    product_id, version_id = submitted_version(client, h, ref, fake_ocr)
    return ref, seller_id, h, product_id, version_id


def test_parallel_new_drafts_leave_exactly_one_draft(client, session, fake_ocr, monkeypatch):
    from app.models import ProductVersion, Seller
    from app.modules.products import service as product_service

    _, seller_id, _, product_id, _ = _product_setup(client, session, fake_ocr)
    _slow(monkeypatch, "now")
    results = _run_together(4, lambda s, i: product_service.open_draft(s, s.get(Seller, seller_id), product_id))

    session.expire_all()
    drafts = session.scalars(select(ProductVersion).where(ProductVersion.product_id == product_id,
                                                          ProductVersion.review_status == "DRAFT")).all()
    assert len(drafts) == 1
    assert sorted(type(r).__name__ for r in results).count("Conflict") == 3


def test_parallel_submissions_leave_exactly_one_pending_version(client, session, fake_ocr, monkeypatch):
    """Two DRAFTs cannot exist through the API (see above); they are written directly here to
    race two submissions of the same product."""
    from app.models import ProductVersion, Seller, VersionAvoidStatus, VersionImage
    from app.modules.products import service as product_service

    _, seller_id, h, product_id, v1 = _product_setup(client, session, fake_ocr)
    base = session.get(ProductVersion, v1)
    drafts = []
    for no in (2, 3):
        d = ProductVersion(product_id=product_id, version_no=no, review_status="DRAFT", submitted_at=None, conflict_flag=False,
                           **{f: getattr(base, f) for f in product_service.CONTENT_FIELDS})
        session.add(d)
        session.flush()
        for s in session.scalars(select(VersionAvoidStatus).where(VersionAvoidStatus.version_id == v1)).all():
            session.add(VersionAvoidStatus(version_id=d.version_id, avoid_item_id=s.avoid_item_id, status=s.status, label_conflict=False))
        for img in session.scalars(select(VersionImage).where(VersionImage.version_id == v1)).all():
            session.add(VersionImage(version_id=d.version_id, face=img.face, file_url=img.file_url, uploaded_at=img.uploaded_at))
        drafts.append(d.version_id)
    session.commit()

    _slow(monkeypatch, "now")
    _run_together(2, lambda s, i: product_service.submit(s, s.get(Seller, seller_id), drafts[i]))

    session.expire_all()
    pending = session.scalars(select(ProductVersion.version_no).where(ProductVersion.product_id == product_id,
                                                                      ProductVersion.review_status == "PENDING")).all()
    assert len(pending) == 1


def test_two_moderators_deciding_the_same_version_only_one_wins(client, session, fake_ocr, monkeypatch):
    from app.models import VersionDecision
    from app.modules.products import review
    from app.modules.products.schemas import VersionDecisionIn

    *_, version_id = _product_setup(client, session, fake_ocr)
    mods = [create_staff(session, f"mod-p{i}@san.vn", ["Moderator"]) for i in range(2)]
    _slow(monkeypatch, "today")
    decision = VersionDecisionIn(decision="APPROVE", reason="Đạt")
    results = _run_together(2, lambda s, i: review.decide(s, Actor.staff(mods[i]), version_id, decision))

    errors = [r for r in results if isinstance(r, AppError)]
    assert len(errors) == 1 and errors[0].code == "VERSION_NOT_PENDING"
    assert session.scalar(select(func.count()).select_from(VersionDecision)) == 1


def _in_order(monkeypatch, first, second):
    """Runs both at once with `first` holding the product lock: it sleeps in clock.now(), `second` starts meanwhile."""
    real, started = clock.now, threading.Event()

    def slow_now():
        if threading.current_thread().name == "first" and not started.is_set():
            started.set()
            time.sleep(0.6)
        return real()

    monkeypatch.setattr(clock, "now", slow_now)
    results = {}

    def worker(name, fn):
        s = new_session()
        try:
            results[name] = fn(s)
            s.commit()
        except AppError as exc:
            s.rollback()
            results[name] = exc
        finally:
            s.close()

    a = threading.Thread(target=worker, args=("first", first), name="first")
    b = threading.Thread(target=worker, args=("second", second), name="second")
    a.start()
    assert started.wait(10)
    b.start()
    a.join()
    b.join()
    return results["first"], results["second"]


@pytest.mark.parametrize("decision", ["APPROVE", "REQUEST_MORE", "REJECT"])
@pytest.mark.parametrize("seller_first", [True, False])
def test_withdraw_racing_with_a_decision(client, session, fake_ocr, monkeypatch, seller_first, decision):
    from app.models import ProductVersion, Seller, VersionDecision
    from app.modules.products import review
    from app.modules.products import service as product_service
    from app.modules.products.schemas import VersionDecisionIn

    _, seller_id, _, product_id, version_id = _product_setup(client, session, fake_ocr)
    mod = create_staff(session, "mod-w@san.vn", ["Moderator"])

    def withdraw(s):
        return product_service.withdraw(s, s.get(Seller, seller_id), version_id)

    def decide(s):
        return review.decide(s, Actor.staff(mod), version_id, VersionDecisionIn(decision=decision, reason="Lý do"))

    won, lost = _in_order(monkeypatch, *((withdraw, decide) if seller_first else (decide, withdraw)))
    assert not isinstance(won, AppError), won
    assert isinstance(lost, AppError) and lost.code == ("VERSION_WITHDRAWN" if seller_first else "VERSION_NOT_WITHDRAWABLE")
    session.expire_all()
    rows = session.scalars(select(ProductVersion).where(ProductVersion.product_id == product_id).order_by(ProductVersion.version_no)).all()
    decided = {"APPROVE": "APPROVED", "REQUEST_MORE": "NEED_MORE", "REJECT": "REJECTED"}[decision]
    assert [v.review_status for v in rows] == (["SUPERSEDED", "DRAFT"] if seller_first else [decided])
    assert session.scalar(select(func.count()).select_from(VersionDecision)) == (0 if seller_first else 1)


# --- M4: order confirmation (cart rows, then batches by batch_id, FOR UPDATE) ---------------------

def _order_setup(client, session, fake_ocr, stock: int):
    from tests.order_factories import buyer, market, on_sale, put_item, quote
    m = market(client, session, fake_ocr)
    expiry = (clock.today() + timedelta(days=100)).isoformat()
    p = on_sale(client, m["h1"], m["ref"], fake_ocr, product_name="Phần cuối", batches=((expiry, stock),))
    return m, p, buyer, put_item, quote


def _buyer_id(session, email):
    from app.models import Buyer
    session.expire_all()
    return session.scalar(select(Buyer.buyer_id).where(Buyer.email == email))


def test_two_buyers_racing_for_the_last_unit_only_one_gets_it(client, session, fake_ocr, monkeypatch):
    from app.models import Address, Order, StockReservation
    from app.modules.orders import schemas as order_schemas
    from app.modules.orders import service as order_service

    m, p, buyer, put_item, quote = _order_setup(client, session, fake_ocr, stock=1)
    people = []
    for email in ("a1@example.com", "a2@example.com"):
        h, address_id = buyer(client, email=email)
        assert put_item(client, h, p, 1).status_code == 200
        assert quote(client, h, address_id).json()["ready"]
        people.append((_buyer_id(session, email), address_id))
    _slow(monkeypatch, "now")
    results = _run_together(2, lambda s, i: order_service.place_order(s, people[i][0], order_schemas.OrderIn(
        address_id=people[i][1], payment_method="COD", request_key=f"race-last-unit-{i}")))

    session.expire_all()
    assert sorted(type(r).__name__ for r in results) == ["Conflict", "tuple"]
    assert next(r for r in results if isinstance(r, AppError)).code == "INSUFFICIENT_STOCK"
    assert session.scalar(select(func.count()).select_from(Order)) == 1
    assert session.scalar(select(func.sum(StockReservation.quantity))) == 1
    assert session.get(Address, people[0][1]) is not None


def test_same_buyer_confirming_twice_with_different_keys_creates_one_order(client, session, fake_ocr, monkeypatch):
    from app.models import Order
    from app.modules.orders import schemas as order_schemas
    from app.modules.orders import service as order_service
    from tests.order_factories import market, ready_cart

    m = market(client, session, fake_ocr)
    ready_cart(client, m)
    buyer_id = _buyer_id(session, "an@example.com")
    _slow(monkeypatch, "now")
    results = _run_together(2, lambda s, i: order_service.place_order(s, buyer_id, order_schemas.OrderIn(
        address_id=m["address_id"], payment_method="COD", request_key=f"double-click-{i}")))

    session.expire_all()
    assert session.scalar(select(func.count()).select_from(Order)) == 1
    errors = [r for r in results if isinstance(r, AppError)]
    assert len(errors) == 1 and errors[0].code == "CART_EMPTY" and errors[0].status_code == 422


def test_same_request_key_in_parallel_creates_one_order(client, session, fake_ocr, monkeypatch):
    from app.models import Order
    from app.modules.orders import schemas as order_schemas
    from app.modules.orders import service as order_service
    from tests.order_factories import market, ready_cart

    m = market(client, session, fake_ocr)
    ready_cart(client, m)
    buyer_id = _buyer_id(session, "an@example.com")
    _slow(monkeypatch, "now")
    results = _run_together(2, lambda s, i: order_service.place_order(s, buyer_id, order_schemas.OrderIn(
        address_id=m["address_id"], payment_method="COD", request_key="same-key-parallel")))

    session.expire_all()
    assert session.scalar(select(func.count()).select_from(Order)) == 1
    assert all(isinstance(r, tuple) for r in results), results
    assert results[0][0].order_id == results[1][0].order_id
    assert sorted(created for _, created in results) == [False, True]


# --- M5a: cancel job and a late SUCCESS callback at once (ORDERS row lock) -----------------------

def test_cancel_job_and_late_payment_callback_cancel_once(client, session, fake_ocr, monkeypatch):
    from app import jobs
    from app.models import AuditLog, Refund
    from app.modules.payments import schemas as pay_schemas
    from app.modules.payments import service as pay_service
    from tests.order_factories import market, place, ready_cart

    m = market(client, session, fake_ocr)
    ready_cart(client, m)
    order = place(client, m["hb"], m["address_id"], payment_method="ONLINE").json()
    txn = client.post(f"/buyers/me/orders/{order['order_id']}/payments", headers=m["hb"]).json()
    later = clock.now() + timedelta(minutes=31)
    monkeypatch.setattr(clock, "now", lambda: (time.sleep(0.3), later)[1])
    data = pay_schemas.CallbackIn(request_ref=txn["request_ref"], gateway_ref="GW-RACE-0001", amount=txn["amount"],
                                  result="SUCCESS")
    results = _run_together(2, lambda s, i: jobs.cancel_unpaid_orders() if i == 0 else pay_service.handle_callback(s, data))

    assert not any(isinstance(r, Exception) for r in results), results
    session.expire_all()
    assert session.scalar(select(func.count()).select_from(AuditLog).where(
        AuditLog.entity_name == "SHOP_ORDER", AuditLog.action == "CANCEL")) == 2
    assert session.scalar(select(func.count()).select_from(Refund)) == 2


# --- M5b: buyer cancels while the shop rejects (lock chain ORDERS → PAYMENT_TXN → SHOP_ORDER) -----

def test_buyer_cancel_and_shop_reject_at_once_only_one_wins(client, session, fake_ocr, monkeypatch):
    from app.models import AuditLog, Buyer, OrderLine, ShopOrder, StockReservation
    from app.modules.orders import fulfilment
    from tests.fulfilment_factories import placed

    p = placed(client, session, fake_ocr, q2=0)
    buyer_id = session.scalar(select(Buyer.buyer_id))
    real_now = clock.now
    monkeypatch.setattr(clock, "now", lambda: (time.sleep(0.3), real_now())[1])
    results = _run_together(2, lambda s, i: fulfilment.cancel_by_buyer(s, buyer_id, p["so1"], "Đổi ý") if i == 0
                            else fulfilment.reject(s, p["s1"], p["so1"], "Hết hàng"))

    assert sum(isinstance(r, AppError) for r in results) == 1, results
    assert next(r for r in results if isinstance(r, AppError)).code in ("CANCEL_NOT_ALLOWED", "SHOP_ORDER_STATUS_CONFLICT")
    session.expire_all()
    assert session.scalar(select(func.count()).select_from(AuditLog).where(
        AuditLog.entity_name == "SHOP_ORDER", AuditLog.action.in_(("CANCEL", "REJECT")))) == 1
    assert session.get(ShopOrder, p["so1"]).status in ("CANCELLED", "REJECTED")
    assert set(session.scalars(select(StockReservation.status).join(OrderLine, OrderLine.line_id == StockReservation.line_id)
                               .where(OrderLine.shop_order_id == p["so1"]))) == {"RELEASED"}


# --- M6a: complaint rows are locked before their status is read --------------------------------------

def _complaint_case(demo_client, session, fake_ocr):
    from app.models import Buyer, Staff
    from tests.support_factories import claim, complain, delivered, support

    p = delivered(demo_client, session, fake_ocr)
    cid = complain(demo_client, p["hb"], p["so1"]).json()["complaint_id"]
    claim(demo_client, support(demo_client, session), cid)
    return (p, cid, session.scalar(select(Buyer.buyer_id)),
            session.scalar(select(Staff.staff_id).where(Staff.email == "sp@san.vn")))


def test_buyer_withdraw_and_staff_resolve_at_once_only_one_wins(demo_client, session, fake_ocr, monkeypatch):
    from app.models import AuditLog, Complaint
    from app.modules.complaints import service as complaints

    _, cid, buyer_id, staff_id = _complaint_case(demo_client, session, fake_ocr)
    real_now = clock.now
    monkeypatch.setattr(clock, "now", lambda: (time.sleep(0.3), real_now())[1])
    results = _run_together(2, lambda s, i: complaints.withdraw(s, buyer_id, cid) if i == 0
                            else complaints.resolve(s, staff_id, cid, "CONFIRMED", "Đã xác minh"))

    assert sum(isinstance(r, AppError) for r in results) == 1, results
    assert next(r for r in results if isinstance(r, AppError)).code == "COMPLAINT_STATUS_CONFLICT"
    session.expire_all()
    assert session.get(Complaint, cid).status in ("CLOSED", "RESOLVED")
    assert session.scalar(select(func.count()).select_from(AuditLog).where(
        AuditLog.entity_name == "COMPLAINT", AuditLog.action.in_(("WITHDRAW", "RESOLVE")))) == 1


def test_two_complaints_for_the_same_order_at_once_only_one_is_saved(demo_client, session, fake_ocr, monkeypatch):
    from app.models import Complaint
    from app.modules.complaints import service as complaints
    from tests.support_factories import delivered

    p = delivered(demo_client, session, fake_ocr)
    from app.models import Buyer
    buyer_id = session.scalar(select(Buyer.buyer_id))
    real_now = clock.now
    monkeypatch.setattr(clock, "now", lambda: (time.sleep(0.3), real_now())[1])
    results = _run_together(2, lambda s, i: complaints.submit(s, buyer_id, p["so1"], None, "DAMAGED", "Hộp móp", []))

    assert sum(isinstance(r, AppError) for r in results) == 1, results
    assert next(r for r in results if isinstance(r, AppError)).code == "COMPLAINT_EXISTS"
    session.expire_all()
    assert session.scalar(select(func.count()).select_from(Complaint)) == 1


# --- M6b: refunds of one shop order are serialised by the ORDERS lock ----------------------------------

def test_two_refunds_for_the_same_shop_order_at_once_cannot_exceed_what_was_collected(demo_client, session, fake_ocr, monkeypatch):
    from app.models import Refund, Staff
    from app.modules.refunds import service as refunds
    from tests.refund_factories import case

    c = case(demo_client, session, fake_ocr)
    staff_id = session.scalar(select(Staff.staff_id).where(Staff.email == "sp@san.vn"))
    half = c["total"] // 2 + 1000  # two of them are more than was collected
    real_now = clock.now
    monkeypatch.setattr(clock, "now", lambda: (time.sleep(0.3), real_now())[1])
    results = _run_together(2, lambda s, i: refunds.open_from_complaint(s, staff_id, c["cid"], half, "Hoàn một phần"))

    assert sum(isinstance(r, AppError) for r in results) == 1, results
    assert next(r for r in results if isinstance(r, AppError)).code == "REFUND_EXCEEDS_COLLECTED"
    session.expire_all()
    assert session.scalar(select(func.count()).select_from(Refund)) == 1


# --- 2026-12-24: the shop's answer and the staff's decision are serialised by the COMPLAINT lock ---------

@pytest.mark.parametrize("shop_first", [True, False])
def test_a_shop_answer_racing_with_a_decision(demo_client, session, fake_ocr, monkeypatch, shop_first):
    from app.models import AuditLog, Complaint
    from app.modules.complaints import service as complaints

    p, cid, _, staff_id = _complaint_case(demo_client, session, fake_ocr)
    answer = lambda s: complaints.explain(s, p["s1"], cid, "Hàng đóng gói đúng quy cách", False, [])  # noqa: E731

    def resolve(s):
        complaints._lock(s, cid)  # the lock is held before the clock is read, as `_in_order` expects
        return complaints.resolve(s, staff_id, cid, "CONFIRMED", "Đã xác minh hộp móp")

    first, second = _in_order(monkeypatch, *((answer, resolve) if shop_first else (resolve, answer)))
    session.expire_all()
    case = session.get(Complaint, cid)
    assert not isinstance(first, AppError) and case.status == "RESOLVED"
    if shop_first:  # the decision waited and was made with the answer on file
        assert not isinstance(second, AppError) and second.seller_agrees is False and case.seller_explanation
    else:  # too late: nothing of the answer is kept
        assert second.code == "COMPLAINT_STATUS_CONFLICT" and case.seller_explanation is None
        assert session.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == "EXPLAIN")) == 0


def test_two_staff_claiming_at_once_and_two_answers_at_once(demo_client, session, fake_ocr, monkeypatch):
    from app.models import Complaint, Staff
    from app.modules.complaints import service as complaints
    from tests.support_factories import complain, delivered

    p = delivered(demo_client, session, fake_ocr)
    cid = complain(demo_client, p["hb"], p["so1"]).json()["complaint_id"]
    staff = list(session.scalars(select(Staff.staff_id).where(Staff.email.in_(["sp@san.vn", "mod@san.vn"]))))
    real_now = clock.now
    monkeypatch.setattr(clock, "now", lambda: (time.sleep(0.3), real_now())[1])
    claims = _run_together(2, lambda s, i: complaints.claim(s, staff[i], cid))
    assert [r.code for r in claims if isinstance(r, AppError)] == ["COMPLAINT_ASSIGNED"], claims
    answers = _run_together(2, lambda s, i: complaints.explain(s, p["s1"], cid, f"Câu trả lời số {i} của shop", bool(i), []))
    assert [r.code for r in answers if isinstance(r, AppError)] == ["COMPLAINT_ALREADY_ANSWERED"], answers
    session.expire_all()
    won = next(r for r in answers if not isinstance(r, AppError))
    assert session.get(Complaint, cid).seller_explanation == won.seller_explanation
