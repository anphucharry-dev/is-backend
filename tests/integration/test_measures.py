"""UC16 · Problem products: hide a product or lock a batch (Decisions 2026-12-15 M6b: #63, #68–#70, #73)."""

from sqlalchemy import func, select

from app.models import AuditLog, Batch, Product
from tests.fulfilment_factories import accept, demo_event, seller_event, waybill
from tests.refund_factories import admin, batch_of, case, moderator, support


def propose(client, h, action: str = "LOCK_BATCH", reason: str = "Lô có dấu hiệu hỏng", **target):
    return client.post("/staff/measures", headers=h, json={"action": action, "reason": reason, **target})


def step(client, h, measure_id: int, action: str, **body):
    return client.post(f"/staff/measures/{measure_id}/{action}", headers=h, json=body or None)


def _confirmed_case(client, session, ocr, q2: int = 0) -> dict:
    """A resolved, CONFIRMED complaint about shop 1's product, with that product's batch."""
    c = case(client, session, ocr, q2=q2)
    r = client.post(f"/staff/complaints/{c['cid']}/resolve", headers=c["sp"],
                    json={"verification": "CONFIRMED", "resolution": "Đã xác minh hàng lỗi"})
    assert r.status_code == 200, r.text
    return {**c, "batch": batch_of(session, c["p1"]).batch_id}


def _audit(session, measure_id: int, action: str) -> int:
    session.expire_all()
    return session.scalar(select(func.count()).select_from(AuditLog).where(
        AuditLog.entity_name == "MEASURE", AuditLog.entity_id == str(measure_id), AuditLog.action == action))


def _locked(session, batch_id: int) -> bool:
    session.expire_all()
    return session.get(Batch, batch_id).is_locked


def _hidden(session, product_id: int) -> bool:
    session.expire_all()
    return session.get(Product, product_id).staff_hidden


# --- proposing ----------------------------------------------------------------------------------------

def test_support_proposes_a_batch_lock_from_a_complaint(demo_client, session, fake_ocr):
    c = _confirmed_case(demo_client, session, fake_ocr)
    r = propose(demo_client, c["sp"], batch_id=c["batch"], complaint_id=c["cid"])
    assert r.status_code == 201, r.text
    m = r.json()
    assert (m["status"], m["action"], m["batch_id"], m["product_id"], m["complaint_id"]) == ("PROPOSED", "LOCK_BATCH", c["batch"], None, c["cid"])
    assert m["proposed_at"].endswith("+07:00") and m["decided_by"] is None and m["proposed_by"] is not None
    assert _audit(session, m["measure_id"], "PROPOSE") == 1 and not _locked(session, c["batch"])


def test_a_measure_names_exactly_the_target_of_its_action(demo_client, session, fake_ocr):
    c = _confirmed_case(demo_client, session, fake_ocr)
    for body in ({"action": "LOCK_BATCH"}, {"action": "LOCK_BATCH", "product_id": c["p1"]},
                 {"action": "HIDE_PRODUCT", "batch_id": c["batch"]}, {"action": "HIDE_PRODUCT"},
                 {"action": "HIDE_PRODUCT", "product_id": c["p1"], "batch_id": c["batch"]}):
        assert propose(demo_client, c["sp"], **body).status_code == 422, body


def test_unknown_targets_and_complaints_are_404_and_proposing_needs_measure_propose(demo_client, session, fake_ocr):
    c = _confirmed_case(demo_client, session, fake_ocr)
    for kwargs, code in (({"batch_id": 99999}, "BATCH_NOT_FOUND"), ({"action": "HIDE_PRODUCT", "product_id": 99999}, "PRODUCT_NOT_FOUND"),
                         ({"batch_id": c["batch"], "complaint_id": 99999}, "COMPLAINT_NOT_FOUND")):
        r = propose(demo_client, c["sp"], **kwargs)
        assert (r.status_code, r.json()["error"]["code"]) == (404, code)
    r = propose(demo_client, moderator(demo_client, session), batch_id=c["batch"])
    assert (r.status_code, r.json()["error"]["code"]) == (403, "PERMISSION_DENIED")


def test_only_one_live_measure_per_target(demo_client, session, fake_ocr):
    c = _confirmed_case(demo_client, session, fake_ocr)
    first = propose(demo_client, c["sp"], batch_id=c["batch"]).json()
    r = propose(demo_client, c["sp"], batch_id=c["batch"])
    assert (r.status_code, r.json()["error"]["code"]) == (409, "MEASURE_EXISTS")
    assert step(demo_client, c["sp"], first["measure_id"], "reject", reason="Chưa đủ căn cứ").status_code == 200
    assert propose(demo_client, c["sp"], batch_id=c["batch"]).status_code == 201


# --- applying: Support's authority (#63, #70) ----------------------------------------------------------

def test_support_applies_a_batch_lock_backed_by_a_confirmed_complaint(demo_client, session, fake_ocr):
    c = _confirmed_case(demo_client, session, fake_ocr)
    m = propose(demo_client, c["sp"], batch_id=c["batch"], complaint_id=c["cid"]).json()
    r = step(demo_client, c["sp"], m["measure_id"], "apply")
    assert r.status_code == 200, r.text
    assert (r.json()["status"], r.json()["decided_by"] is not None) == ("APPLIED", True) and r.json()["decided_at"].endswith("+07:00")
    assert _locked(session, c["batch"]) and _audit(session, m["measure_id"], "APPLY") == 1


def test_a_batch_lock_without_a_confirmed_matching_complaint_is_escalated(demo_client, session, fake_ocr):
    c = _confirmed_case(demo_client, session, fake_ocr)
    no_complaint = propose(demo_client, c["sp"], batch_id=c["batch"]).json()
    r = step(demo_client, c["sp"], no_complaint["measure_id"], "apply")
    assert r.status_code == 200 and r.json()["status"] == "ESCALATED" and r.json()["decided_by"] is None
    assert not _locked(session, c["batch"]) and _audit(session, no_complaint["measure_id"], "ESCALATE") == 1


def test_a_batch_of_another_product_or_an_unconfirmed_complaint_is_escalated(demo_client, session, fake_ocr):
    c = _confirmed_case(demo_client, session, fake_ocr)
    other_batch = batch_of(session, c["p2"]).batch_id  # product of shop 2, not in the complaint's shop order
    m = propose(demo_client, c["sp"], batch_id=other_batch, complaint_id=c["cid"]).json()
    assert step(demo_client, c["sp"], m["measure_id"], "apply").json()["status"] == "ESCALATED"
    assert not _locked(session, other_batch)


def test_a_complaint_that_was_not_confirmed_does_not_give_support_the_authority(demo_client, session, fake_ocr):
    c = case(demo_client, session, fake_ocr)
    r = demo_client.post(f"/staff/complaints/{c['cid']}/resolve", headers=c["sp"],
                         json={"verification": "NOT_CONFIRMED", "resolution": "Không xác minh được"})
    assert r.status_code == 200
    batch = batch_of(session, c["p1"]).batch_id
    m = propose(demo_client, c["sp"], batch_id=batch, complaint_id=c["cid"]).json()
    assert step(demo_client, c["sp"], m["measure_id"], "apply").json()["status"] == "ESCALATED"


def test_hiding_a_product_is_always_escalated_and_the_administrator_applies_it(demo_client, session, fake_ocr):
    c = _confirmed_case(demo_client, session, fake_ocr)
    m = propose(demo_client, c["sp"], "HIDE_PRODUCT", product_id=c["p1"], complaint_id=c["cid"]).json()
    r = step(demo_client, c["sp"], m["measure_id"], "apply")
    assert r.status_code == 200 and r.json()["status"] == "ESCALATED" and not _hidden(session, c["p1"])
    denied = step(demo_client, c["sp"], m["measure_id"], "apply")
    assert (denied.status_code, denied.json()["error"]["code"]) == (403, "PERMISSION_DENIED")
    ad = admin(demo_client, session)
    done = step(demo_client, ad, m["measure_id"], "apply")
    assert done.status_code == 200 and done.json()["status"] == "APPLIED"
    assert _hidden(session, c["p1"]) and demo_client.get(f"/products/{c['p1']}").status_code == 404


def test_the_administrator_can_reject_an_escalated_measure_and_support_cannot(demo_client, session, fake_ocr):
    c = _confirmed_case(demo_client, session, fake_ocr)
    m = propose(demo_client, c["sp"], "HIDE_PRODUCT", product_id=c["p1"]).json()
    step(demo_client, c["sp"], m["measure_id"], "apply")
    assert step(demo_client, c["sp"], m["measure_id"], "reject", reason="Không đủ").status_code == 403
    r = step(demo_client, admin(demo_client, session), m["measure_id"], "reject", reason="Chưa đủ căn cứ để ẩn")
    assert r.status_code == 200 and r.json()["status"] == "REJECTED" and not _hidden(session, c["p1"])
    assert _audit(session, m["measure_id"], "REJECT") == 1


def test_a_measure_is_decided_once(demo_client, session, fake_ocr):
    c = _confirmed_case(demo_client, session, fake_ocr)
    m = propose(demo_client, c["sp"], batch_id=c["batch"], complaint_id=c["cid"]).json()
    step(demo_client, c["sp"], m["measure_id"], "apply")
    for action in ("apply", "reject"):
        r = step(demo_client, c["sp"], m["measure_id"], action, **({"reason": "x"} if action == "reject" else {}))
        assert (r.status_code, r.json()["error"]["code"]) == (409, "MEASURE_STATUS_CONFLICT")
    r = step(demo_client, c["sp"], 99999, "apply")
    assert (r.status_code, r.json()["error"]["code"]) == (404, "MEASURE_NOT_FOUND")
    assert step(demo_client, moderator(demo_client, session), m["measure_id"], "apply").status_code == 403


# --- lifting ------------------------------------------------------------------------------------------

def test_support_lifts_a_batch_lock_and_only_the_administrator_lifts_a_hidden_product(demo_client, session, fake_ocr):
    c = _confirmed_case(demo_client, session, fake_ocr)
    lock = propose(demo_client, c["sp"], batch_id=c["batch"], complaint_id=c["cid"]).json()
    step(demo_client, c["sp"], lock["measure_id"], "apply")
    r = step(demo_client, c["sp"], lock["measure_id"], "lift", reason="Đã kiểm tra lại lô")
    assert r.status_code == 200 and r.json()["status"] == "LIFTED" and r.json()["lifted_at"].endswith("+07:00")
    assert not _locked(session, c["batch"]) and _audit(session, lock["measure_id"], "LIFT") == 1

    hide = propose(demo_client, c["sp"], "HIDE_PRODUCT", product_id=c["p1"]).json()
    step(demo_client, c["sp"], hide["measure_id"], "apply")
    ad = admin(demo_client, session)
    step(demo_client, ad, hide["measure_id"], "apply")
    denied = step(demo_client, c["sp"], hide["measure_id"], "lift", reason="Mở lại")
    assert (denied.status_code, denied.json()["error"]["code"]) == (403, "PERMISSION_DENIED") and _hidden(session, c["p1"])
    assert step(demo_client, ad, hide["measure_id"], "lift", reason="Đã khắc phục").json()["status"] == "LIFTED"
    assert not _hidden(session, c["p1"])


def test_only_an_applied_measure_can_be_lifted(demo_client, session, fake_ocr):
    c = _confirmed_case(demo_client, session, fake_ocr)
    m = propose(demo_client, c["sp"], batch_id=c["batch"]).json()
    r = step(demo_client, c["sp"], m["measure_id"], "lift", reason="Chưa áp dụng")
    assert (r.status_code, r.json()["error"]["code"]) == (409, "MEASURE_STATUS_CONFLICT")


# --- reading ------------------------------------------------------------------------------------------

def test_queue_detail_and_the_orders_a_measure_touches(demo_client, session, fake_ocr):
    c = _confirmed_case(demo_client, session, fake_ocr, q2=1)
    lock = propose(demo_client, c["sp"], batch_id=c["batch"], complaint_id=c["cid"]).json()
    hide = propose(demo_client, c["sp"], "HIDE_PRODUCT", product_id=c["p2"]).json()
    ids = lambda **q: sorted(x["measure_id"] for x in demo_client.get("/staff/measures", params=q, headers=c["sp"]).json())  # noqa: E731
    assert ids() == sorted([lock["measure_id"], hide["measure_id"]]) and ids(status="PROPOSED") == ids() and ids(status="APPLIED") == []
    assert demo_client.get(f"/staff/measures/{lock['measure_id']}", headers=c["sp"]).json()["batch_id"] == c["batch"]
    assert demo_client.get("/staff/measures/99999", headers=c["sp"]).json()["error"]["code"] == "MEASURE_NOT_FOUND"
    a = demo_client.get(f"/staff/measures/{lock['measure_id']}/affected-orders", headers=c["sp"]).json()
    assert a == []  # the only reservation on the batch is already FULFILLED, nothing is waiting for stock
    b = demo_client.get(f"/staff/measures/{hide['measure_id']}/affected-orders", headers=c["sp"]).json()
    assert [(x["shop_order_id"], x["status"], x["quantity"]) for x in b] == [(c["so2"], "PLACED", 1)]
    assert demo_client.get("/staff/measures", headers=moderator(demo_client, session)).status_code == 403


def test_a_shop_sees_only_the_measures_on_its_own_products_and_batches(demo_client, session, fake_ocr):
    c = _confirmed_case(demo_client, session, fake_ocr)
    m = propose(demo_client, c["sp"], batch_id=c["batch"], complaint_id=c["cid"]).json()
    step(demo_client, c["sp"], m["measure_id"], "apply")
    mine = demo_client.get("/sellers/me/measures", headers=c["h1"]).json()
    assert [(x["measure_id"], x["status"], x["batch_id"]) for x in mine] == [(m["measure_id"], "APPLIED", c["batch"])]
    assert demo_client.get("/sellers/me/measures", headers=c["h2"]).json() == []
    assert demo_client.get("/sellers/me/measures").status_code == 401
    assert demo_client.get("/sellers/me/measures", headers=c["hb"]).status_code == 403


# --- deliberate limits ---------------------------------------------------------------------------------

def test_locking_a_batch_does_not_stop_an_order_reserved_before_the_lock(demo_client, session, fake_ocr):
    """#73: existing reservations stay; the shop can still accept and ship an order placed before the lock."""
    from tests.fulfilment_factories import placed
    p = placed(demo_client, session, fake_ocr)
    sp = support(demo_client, session)
    batch = batch_of(session, p["p1"]).batch_id
    m = propose(demo_client, sp, batch_id=batch).json()
    ad = admin(demo_client, session)
    assert step(demo_client, ad, m["measure_id"], "apply").json()["status"] == "APPLIED" and _locked(session, batch)
    assert accept(demo_client, p["h1"], p["so1"]).status_code == 200
    w = waybill(demo_client, p["h1"], p["so1"])
    assert w.status_code == 201, w.text
    assert seller_event(demo_client, p["h1"], w.json()["shipment_id"]).status_code == 200
    assert demo_event(demo_client, p["h1"], w.json()["shipment_id"], "DELIVERED").status_code == 200
    from sqlalchemy import select as sel

    from app.models import OrderLine, StockReservation
    session.expire_all()
    assert set(session.scalars(sel(StockReservation.status).join(OrderLine, OrderLine.line_id == StockReservation.line_id)
                               .where(OrderLine.shop_order_id == p["so1"]))) == {"FULFILLED"}
