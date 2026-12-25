"""Package 3 of the staff area (docs/qa/ADMIN_PLAN.md): from a confirmed case to a hidden product or a locked batch (UC16).

Written from UC16, the business rules (M6b #63, #68-#70, #73) and the frozen contract, not from the code."""

from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.core import clock
from app.models import (
    AuditLog,
    Batch,
    Buyer,
    Measure,
    Order,
    Permission,
    Product,
    ProductVersion,
    Refund,
    Role,
    RolePermission,
    ShopOrder,
    Staff,
    VersionImage,
)
from app.modules.measures import service as measures
from app.modules.orders import schemas as order_schemas
from app.modules.orders import service as orders
from tests.factories import create_staff, files
from tests.fulfilment_factories import cancel, demo_event, seller_event, shipped
from tests.integration.test_image_search import by_image
from tests.integration.test_image_search_visual import visual_product
from tests.order_factories import buyer, market, on_sale, place, put_item, quote
from tests.product_factories import active_seller, add_label_photos, decide, product_reference, staff_headers, submitted_version
from tests.queries import count_queries
from tests.race import all_at_once, in_order, refusal
from tests.support_factories import act, claim, complain, line_ids

M = "/staff/measures"
WHY = "Bao bì phồng, có mùi lạ"
BUYER_DATA = ("Nguyễn An", "an@example.com", "0901234567", "Nguyễn Huệ", "buyer_id")


def err(r) -> tuple[int, str]:
    return r.status_code, r.json()["error"]["code"]


def ok(r, status: int = 200):
    assert r.status_code == status, r.text
    return r.json()


def private(r):
    """The answer, after checking that it names no buyer."""
    body = ok(r)
    for word in BUYER_DATA:
        assert word not in r.text, word
    return body


def targets(client, h, **q):
    return private(client.get(f"{M}/targets", headers=h, params=q))


def submit(client, h, **body):
    action = "LOCK_BATCH" if "batch_id" in body else "HIDE_PRODUCT"
    return client.post(f"{M}/submit", headers=h, json={"action": action, "reason": WHY, **body})


def propose(client, h, **body) -> int:
    action = "LOCK_BATCH" if "batch_id" in body else "HIDE_PRODUCT"
    return ok(client.post(M, headers=h, json={"action": action, "reason": WHY, **body}), 201)["measure_id"]


def step(client, h, measure_id: int, action: str, reason: str | None = None):
    return client.post(f"{M}/{measure_id}/{action}", headers=h, json={"reason": reason} if reason else None)


def detail(client, h, measure_id: int) -> dict:
    return private(client.get(f"{M}/{measure_id}/detail", headers=h))


def board(client, h, tab: str, **q) -> dict:
    return private(client.get(f"{M}/board", headers=h, params={"tab": tab, **q}))


def measure_rows(session) -> tuple[int, int]:
    session.expire_all()
    return (session.scalar(select(func.count()).select_from(Measure)),
            session.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.entity_name == "MEASURE")))


def order_of(client, m, h_shop, items: dict[int, int], deliver: bool = False) -> int:
    """One shop order of these products; delivered when asked."""
    for product_id, quantity in items.items():
        assert put_item(client, m["hb"], product_id, quantity).status_code == 200
    assert quote(client, m["hb"], m["address_id"]).json()["ready"]
    so = ok(place(client, m["hb"], m["address_id"]), 201)["shop_orders"][0]["shop_order_id"]
    if deliver:
        shipment = shipped(client, h_shop, so)
        assert seller_event(client, h_shop, shipment).status_code == 200
        assert demo_event(client, h_shop, shipment, "DELIVERED").status_code == 200
    return so


def batches_of(session, product_id: int) -> list[int]:
    return list(session.scalars(select(Batch.batch_id).where(Batch.product_id == product_id).order_by(Batch.expiry_date)))


@pytest.fixture
def w(demo_client, session, fake_ocr):
    """Shop 1 delivered one order of p1 (2) and p3 (1); the buyer complained about p3, the shop answered with a file,
    Support confirmed it. p3 has two batches, the order took the one that expires first. p4 was never ordered."""
    c, m = demo_client, market(demo_client, session, fake_ocr)
    near, far = ((clock.today() + timedelta(days=d)).isoformat() for d in (60, 200))
    p3 = on_sale(c, m["h1"], m["ref"], fake_ocr, price=50000, product_name="Chà bông nấm", barcode="8930000000019", batches=((near, 10), (far, 10)))
    p4 = on_sale(c, m["h1"], m["ref"], fake_ocr, product_name="Mì căn")
    so = order_of(c, m, m["h1"], {m["p1"]: 2, p3: 1}, deliver=True)
    line = next(x for x in line_ids(session, so) if _product_of_line(session, x) == p3)
    cid = ok(complain(c, m["hb"], so, line_id=line), 201)["complaint_id"]
    r = c.post(f"/sellers/me/complaints/{cid}/explanation", headers=m["h1"],
               data={"explanation": "Lô này bảo quản sai nhiệt độ", "agrees": "true"}, files=files(1))
    assert r.status_code == 200, r.text
    sp, ad = staff_headers(c, "sp@san.vn"), staff_headers(c, "admin@san.vn")
    assert claim(c, sp, cid).status_code == 200
    ok(act(c, sp, cid, "resolve"))
    used, unused = batches_of(session, p3)
    return {**m, "c": c, "p3": p3, "p4": p4, "so": so, "cid": cid, "sp": sp, "ad": ad, "mo": staff_headers(c), "used": used, "unused": unused}


def _product_of_line(session, line_id: int) -> int:
    from app.models import OrderLine, ProductVersion
    return session.scalar(select(ProductVersion.product_id).join(OrderLine, OrderLine.version_id == ProductVersion.version_id)
                          .where(OrderLine.line_id == line_id))


def without_decide(client, session) -> dict[str, str]:
    """Someone who may propose and not decide: a role of the owner's own making."""
    role = Role(role_name="Người đề xuất")
    session.add(role)
    session.flush()
    session.add(RolePermission(role_id=role.role_id, updated_at=clock.now(), permission_id=session.scalar(
        select(Permission.permission_id).where(Permission.permission_code == "MEASURE_PROPOSE"))))
    session.commit()
    create_staff(session, "de.xuat@san.vn", ["Người đề xuất"])
    return staff_headers(client, "de.xuat@san.vn")


# --- choosing a target ----------------------------------------------------------------------------------------------------

def test_targets_of_a_case_come_first_with_what_this_person_may_do_at_once(w, session):
    c, sp = w["c"], w["sp"]
    page = targets(c, sp, complaint_id=w["cid"])
    assert (page["total"], page["page"], page["page_size"]) == (2, 1, 20)
    assert [i["product_id"] for i in page["items"]] == [w["p3"], w["p1"]]  # the product complained about is first
    first = page["items"][0]
    assert (first["product_name"], first["barcode"], first["seller_id"], first["shop_name"]) == ("Chà bông nấm", "8930000000019", w["s1"], "Chay An")
    assert first["image_id"] is not None and (first["staff_hidden"], first["live_measure_id"]) == (False, None)
    # Support locks a batch of the confirmed case itself; hiding a product is always the Administrator's decision.
    assert all((i["in_case"], i["hide_now"]) == (True, False) and all(b["lock_now"] for b in i["batches"]) for i in page["items"])
    rows = {b["batch_id"]: b for b in first["batches"]}
    assert set(rows) == {w["used"], w["unused"]}
    assert (rows[w["used"]]["in_case"], rows[w["unused"]]["in_case"]) == (True, False)  # which batch the buyer received
    assert (rows[w["used"]]["quantity_on_hand"], rows[w["unused"]]["quantity_on_hand"]) == (9, 10)  # one was delivered
    assert not any(b["is_locked"] or b["live_measure_id"] for b in first["batches"]) and rows[w["used"]]["expiry_date"] < rows[w["unused"]]["expiry_date"]

    # Someone who holds both roles decides everything at once; someone who may only propose decides nothing.
    create_staff(session, "both@san.vn", ["Support", "Administrator"])
    both = targets(c, staff_headers(c, "both@san.vn"), complaint_id=w["cid"])["items"][0]
    assert both["hide_now"] is True and all(b["lock_now"] for b in both["batches"])
    only = targets(c, without_decide(c, session), complaint_id=w["cid"])["items"][0]
    assert only["hide_now"] is False and not any(b["lock_now"] for b in only["batches"])


def test_the_open_orders_of_a_target_are_the_ones_the_measure_then_shows(w, session):
    """p3: 9 left in the first batch, 10 in the second. Orders: 5 (first), 6 (4 from the first and 2 from the second),
    3 (second) and one that is cancelled. So 3 orders have the product, 2 took from the first batch, 2 from the second."""
    c, sp = w["c"], w["sp"]
    order_of(c, w, w["h1"], {w["p3"]: 5, w["p1"]: 1})
    order_of(c, w, w["h1"], {w["p3"]: 6})
    sent = order_of(c, w, w["h1"], {w["p3"]: 3})
    assert seller_event(c, w["h1"], shipped(c, w["h1"], sent)).status_code == 200  # on its way: still open
    gone = order_of(c, w, w["h1"], {w["p3"]: 1, w["p1"]: 1})
    assert cancel(c, w["hb"], gone).status_code == 200
    case = {i["product_id"]: i for i in targets(c, sp, complaint_id=w["cid"])["items"]}
    of_batch = {b["batch_id"]: b["open_orders"] for b in case[w["p3"]]["batches"]}
    assert (case[w["p3"]]["open_orders"], case[w["p1"]]["open_orders"]) == (3, 1)  # the delivered order is not open
    assert of_batch == {w["used"]: 2, w["unused"]: 2}  # the order of 6 counts for both batches, once for the product
    searched = {i["product_id"]: i["open_orders"] for i in targets(c, sp, q="Chay An")["items"]}
    assert searched == {w["p3"]: 3, w["p1"]: 1, w["p4"]: 0}
    for batch_id, orders_open in of_batch.items():
        assert private_created(submit(c, sp, batch_id=batch_id, complaint_id=w["cid"]))["open_orders"] == orders_open
    for product_id in (w["p3"], w["p1"]):
        assert private_created(submit(c, sp, product_id=product_id, complaint_id=w["cid"]))["open_orders"] == searched[product_id]


def test_a_case_that_is_not_confirmed_gives_no_power_to_lock_at_once(demo_client, session, fake_ocr):
    from tests.refund_factories import case
    k = case(demo_client, session, fake_ocr)  # claimed, not decided
    [item] = targets(demo_client, k["sp"], complaint_id=k["cid"])["items"]
    assert item["product_id"] == k["p1"] and item["in_case"] is True and not any(b["lock_now"] for b in item["batches"])


def test_targets_are_found_by_product_barcode_or_shop_and_paged(w):
    c, sp = w["c"], w["sp"]
    found = lambda q, **more: [i["product_id"] for i in targets(c, sp, q=q, **more)["items"]]  # noqa: E731
    assert found("chà bông") == found(" 8930000000019 ") == [w["p3"]]
    assert found("Bếp Xanh") == [w["p2"]] and sorted(found("Chay An")) == sorted([w["p1"], w["p3"], w["p4"]])
    assert found("%%") == found("__") == found("không có") == []
    pages = [targets(c, sp, q="Chay An", page=p, page_size=2) for p in (1, 2)]
    assert [(len(p["items"]), p["total"]) for p in pages] == [(2, 3), (1, 3)]
    assert len({i["product_id"] for p in pages for i in p["items"]}) == 3
    [loose] = targets(c, sp, q="chà bông")["items"]  # found without a case: nothing backs an immediate lock
    assert (loose["in_case"], loose["hide_now"]) == (False, False) and not any(b["in_case"] or b["lock_now"] for b in loose["batches"])

    lock, hide = propose(c, sp, batch_id=w["used"]), propose(c, sp, product_id=w["p3"])
    [busy] = targets(c, sp, q="chà bông")["items"]
    assert busy["live_measure_id"] == hide and {b["batch_id"]: b["live_measure_id"] for b in busy["batches"]} == {w["used"]: lock, w["unused"]: None}
    ok(step(c, w["ad"], hide, "apply"))
    ok(step(c, w["ad"], lock, "apply"))
    [busy] = targets(c, sp, q="chà bông")["items"]  # a hidden product can still be found here
    assert busy["staff_hidden"] is True and {b["batch_id"]: b["is_locked"] for b in busy["batches"]} == {w["used"]: True, w["unused"]: False}


def test_targets_refuse_bad_input_and_other_people(w):
    c, sp = w["c"], w["sp"]
    get = lambda h=None, **q: c.get(f"{M}/targets", headers=h, params=q)  # noqa: E731
    for bad in ({}, {"q": "a"}, {"q": "  a  "}, {"q": "a" * 101}, {"q": "nấm", "page": 0}, {"q": "nấm", "page_size": 51}, {"complaint_id": "một"}):
        assert err(get(sp, **bad)) == (422, "VALIDATION_ERROR"), bad
    assert err(get(sp, complaint_id=999999)) == (404, "COMPLAINT_NOT_FOUND")
    for h in (w["mo"], w["ad"]):  # the Administrator decides, Support proposes
        assert err(get(h, q="nấm")) == (403, "PERMISSION_DENIED")
    assert err(get(q="nấm")) == (401, "NOT_AUTHENTICATED")


# --- one step --------------------------------------------------------------------------------------------------------------

def test_support_locks_a_batch_of_the_confirmed_case_in_one_step(w, session):
    c, sp = w["c"], w["sp"]
    d = private_created(submit(c, sp, batch_id=w["used"], complaint_id=w["cid"]))
    assert (d["status"], d["action"], d["batch_id"], d["proposed_by_name"], d["decided_by_name"], d["reason"]) == ("APPLIED", "LOCK_BATCH", w["used"], "sp", "sp", WHY)
    session.expire_all()
    assert session.get(Batch, w["used"]).is_locked is True and session.get(Batch, w["unused"]).is_locked is False
    log = session.scalars(select(AuditLog.action).where(AuditLog.entity_name == "MEASURE", AuditLog.entity_id == str(d["measure_id"])).order_by(AuditLog.log_id))
    assert log.all() == ["PROPOSE", "APPLY"]  # the same trail as in two steps
    assert c.get(f"/products/{w['p3']}").status_code == 200  # the other batch is still sold
    # The unused batch of the same product is within Support's authority too: the rule asks for the product, not the batch.
    assert private_created(submit(c, sp, batch_id=w["unused"], complaint_id=w["cid"]))["status"] == "APPLIED"
    assert c.get("/products/search", params={"q": "Chà bông"}).json()["total"] == 0


def private_created(r) -> dict:
    assert r.status_code == 201, r.text
    for word in BUYER_DATA:
        assert word not in r.text, word
    return r.json()


def test_beyond_supports_authority_one_step_sends_it_to_the_administrator(w, session):
    c, sp = w["c"], w["sp"]
    hide = private_created(submit(c, sp, product_id=w["p3"], complaint_id=w["cid"]))
    assert (hide["status"], hide["decided_by_name"], hide["decided_at"]) == ("ESCALATED", None, None)
    loose = private_created(submit(c, sp, batch_id=w["used"]))  # no case behind it
    assert loose["status"] == "ESCALATED"
    session.expire_all()
    assert not session.get(Product, w["p3"]).staff_hidden and not session.get(Batch, w["used"]).is_locked
    assert c.get("/staff/badges", headers=w["ad"]).json()["measures"] == 2 and c.get("/staff/badges", headers=sp).json()["measures"] == 0


def test_someone_who_may_only_propose_leaves_a_proposal_and_someone_with_every_right_applies_it(w, session):
    c = w["c"]
    d = private_created(submit(c, without_decide(c, session), batch_id=w["used"], complaint_id=w["cid"]))
    assert d["status"] == "PROPOSED" and d["actions"] == {"apply": False, "reject": False, "lift": False}
    create_staff(session, "both@san.vn", ["Support", "Administrator"])
    done = private_created(submit(c, staff_headers(c, "both@san.vn"), product_id=w["p3"]))
    session.expire_all()
    assert done["status"] == "APPLIED" and session.get(Product, w["p3"]).staff_hidden is True


def test_a_refused_step_leaves_nothing_behind(w, session):
    c, sp = w["c"], w["sp"]
    p2_batch = batches_of(session, w["p2"])[0]
    p4_batch = batches_of(session, w["p4"])[0]
    for body in ({"product_id": w["p2"]}, {"batch_id": p2_batch}, {"product_id": w["p4"]}, {"batch_id": p4_batch}):  # other shop; same shop, other product
        assert err(submit(c, sp, complaint_id=w["cid"], **body)) == (409, "CASE_PRODUCT_MISMATCH"), body
    for body, code in (({"product_id": 999999}, "PRODUCT_NOT_FOUND"), ({"batch_id": 999999}, "BATCH_NOT_FOUND"),
                       ({"product_id": w["p3"], "complaint_id": 999999}, "COMPLAINT_NOT_FOUND")):
        assert err(submit(c, sp, **body)) == (404, code)
    for body in ({}, {"product_id": w["p3"], "action": "LOCK_BATCH"}, {"product_id": w["p3"], "reason": "  "}, {"product_id": w["p3"], "reason": "a" * 501}):
        assert err(submit(c, sp, **body)) == (422, "VALIDATION_ERROR"), body
    for h in (w["mo"], w["ad"]):
        assert err(submit(c, h, product_id=w["p3"])) == (403, "PERMISSION_DENIED")
    assert err(submit(c, None, product_id=w["p3"])) == (401, "NOT_AUTHENTICATED")
    assert measure_rows(session) == (0, 0)
    private_created(submit(c, sp, product_id=w["p3"], complaint_id=w["cid"]))
    rows = measure_rows(session)
    assert err(submit(c, sp, product_id=w["p3"], complaint_id=w["cid"])) == (409, "MEASURE_EXISTS") and measure_rows(session) == rows


# --- the list -----------------------------------------------------------------------------------------------------------------

def test_the_board_sorts_every_measure_into_one_of_three_tabs(w):
    c, sp, ad = w["c"], w["sp"], w["ad"]
    assert board(c, sp, "pending") == {"items": [], "total": 0, "page": 1, "page_size": 20, "counts": {"pending": 0, "active": 0, "ended": 0}}
    proposed = propose(c, sp, product_id=w["p4"])
    escalated = private_created(submit(c, sp, product_id=w["p3"], complaint_id=w["cid"]))["measure_id"]
    applied = private_created(submit(c, sp, batch_id=w["used"], complaint_id=w["cid"]))["measure_id"]
    lifted = private_created(submit(c, sp, batch_id=w["unused"], complaint_id=w["cid"]))["measure_id"]
    ok(step(c, sp, lifted, "lift", "Kiểm tra lại, lô này tốt"))
    rejected = propose(c, sp, product_id=w["p2"])
    ok(step(c, ad, rejected, "reject", "Chưa đủ căn cứ"))
    tabs = {t: board(c, ad, t) for t in ("pending", "active", "ended")}
    assert {t: sorted(i["measure_id"] for i in b["items"]) for t, b in tabs.items()} == {
        "pending": [proposed, escalated], "active": [applied], "ended": sorted([lifted, rejected])}
    assert all(b["counts"] == {"pending": 2, "active": 1, "ended": 2} for b in tabs.values())  # every tab shows all three numbers

    [lock] = tabs["active"]["items"]
    assert (lock["product_id"], lock["product_name"], lock["shop_name"], lock["seller_id"], lock["batch_id"]) == (w["p3"], "Chà bông nấm", "Chay An", w["s1"], w["used"])
    assert lock["batch_code"] and lock["image_id"] and lock["complaint_id"] == w["cid"] and lock["tracking_code"]
    assert (lock["action"], lock["status"], lock["proposed_by_name"], lock["decided_by_name"], lock["lifted_at"]) == ("LOCK_BATCH", "APPLIED", "sp", "sp", None)
    ended = {i["measure_id"]: i for i in tabs["ended"]["items"]}
    assert ended[rejected]["decided_by_name"] == "admin" and (ended[rejected]["complaint_id"], ended[rejected]["batch_id"]) == (None, None)
    assert ended[lifted]["lifted_at"].endswith("+07:00")
    pages = [board(c, ad, "pending", page=p, page_size=1) for p in (1, 2)]
    assert {p["items"][0]["measure_id"] for p in pages} == {proposed, escalated} and pages[0]["total"] == 2
    for bad in ({"tab": "tat-ca"}, {"tab": "pending", "page": 0}, {"tab": "pending", "page_size": 51}):
        assert err(c.get(f"{M}/board", headers=ad, params=bad)) == (422, "VALIDATION_ERROR"), bad
    assert err(c.get(f"{M}/board", headers=w["mo"], params={"tab": "pending"})) == (403, "PERMISSION_DENIED")


# --- one measure ------------------------------------------------------------------------------------------------------------------

def test_the_detail_shows_the_case_and_every_order_with_the_product(w, session):
    c, sp, ad = w["c"], w["sp"], w["ad"]
    waiting = order_of(c, w, w["h1"], {w["p3"]: 3})
    sent = order_of(c, w, w["h1"], {w["p3"]: 2})
    assert seller_event(c, w["h1"], shipped(c, w["h1"], sent)).status_code == 200
    gone = order_of(c, w, w["h1"], {w["p3"]: 1})
    assert cancel(c, w["hb"], gone).status_code == 200
    order_of(c, w, w["h1"], {w["p1"]: 1})  # another product: not affected
    mid = private_created(submit(c, sp, product_id=w["p3"], complaint_id=w["cid"]))["measure_id"]
    d = detail(c, ad, mid)
    assert {o["shop_order_id"]: (o["status"], o["quantity"], o["open"]) for o in d["orders"]} == {
        waiting: ("PLACED", 3, True), sent: ("SHIPPING", 2, True), w["so"]: ("DELIVERED", 1, False)}
    assert [o["open"] for o in d["orders"]] == [True, True, False] and all(o["placed_at"].endswith("+07:00") for o in d["orders"])
    assert (d["open_orders"], d["delivered_orders"]) == (2, 1)

    k = d["case"]
    assert (k["complaint_id"], k["status"], k["verification"], k["issue_type"]) == (w["cid"], "RESOLVED", "CONFIRMED", "DAMAGED")
    assert k["tracking_code"] and k["description"] == "Hộp bị móp, nước tương rỉ ra ngoài" and k["resolution"] == "Đã xác minh, hoàn tiền một phần"
    assert (k["seller_explanation"], k["seller_agrees"]) == ("Lô này bảo quản sai nhiệt độ", True)
    assert sorted(e["submitted_by"] for e in k["evidence"]) == ["BUYER", "SELLER"]
    assert k["can_open"] is False and detail(c, sp, mid)["case"]["can_open"] is True  # the Administrator opens a case only when it has a refund


def test_a_batch_is_traced_to_the_orders_that_took_from_it(w):
    c, sp = w["c"], w["sp"]
    waiting = order_of(c, w, w["h1"], {w["p3"]: 9})  # the rest of the first batch
    other = order_of(c, w, w["h1"], {w["p3"]: 4})  # only from the second batch
    lock = private_created(submit(c, sp, batch_id=w["used"], complaint_id=w["cid"]))
    assert [(o["shop_order_id"], o["status"], o["quantity"], o["open"]) for o in lock["orders"]] == [
        (waiting, "PLACED", 9, True), (w["so"], "DELIVERED", 1, False)]
    assert (lock["open_orders"], lock["delivered_orders"]) == (1, 1) and lock["batch_code"]
    second = private_created(submit(c, sp, batch_id=w["unused"], complaint_id=w["cid"]))
    assert [(o["shop_order_id"], o["quantity"]) for o in second["orders"]] == [(other, 4)]


def test_the_case_is_shown_only_for_a_product_of_that_order(w, session):
    c, sp, ad = w["c"], w["sp"], w["ad"]
    stranger = propose(c, sp, product_id=w["p2"], complaint_id=w["cid"])  # the older endpoint accepts any case
    good = propose(c, sp, product_id=w["p3"], complaint_id=w["cid"])
    alone = propose(c, sp, product_id=w["p4"])
    assert detail(c, ad, stranger)["case"] is None and detail(c, ad, alone)["case"] is None
    evidence = [e["evidence_id"] for e in detail(c, ad, good)["case"]["evidence"]]
    for e in evidence:
        assert err(c.get(f"{M}/{stranger}/evidence/{e}/file", headers=ad)) == (404, "EVIDENCE_NOT_FOUND")
        assert err(c.get(f"{M}/{alone}/evidence/{e}/file", headers=ad)) == (404, "EVIDENCE_NOT_FOUND")
    assert err(c.get(f"{M}/999999/detail", headers=ad)) == (404, "MEASURE_NOT_FOUND")


# --- the staff lists and the page of the complaint name the products -------------------------------------------------------------

def test_a_complaint_names_its_product_and_without_a_line_every_product_of_the_order(w):
    c, sp = w["c"], w["sp"]
    whole = order_of(c, w, w["h1"], {w["p1"]: 1, w["p4"]: 2}, deliver=True)
    cid = ok(complain(c, w["hb"], whole), 201)["complaint_id"]
    names = {x["complaint_id"]: sorted(x["product_names"]) for x in ok(c.get("/staff/complaints", headers=sp))}
    assert names == {w["cid"]: ["Chà bông nấm"], cid: ["Mì căn", "Nước tương"]}  # the first order also had Nước tương


def test_a_refund_names_the_product_of_its_complaint_or_every_product_of_the_shop_order(w, session):
    """An order at two shops: the refund of shop 1 does not name what shop 2 sold."""
    c, sp = w["c"], w["sp"]
    for product_id in (w["p1"], w["p2"], w["p4"]):
        assert put_item(c, w["hb"], product_id, 1).status_code == 200
    assert quote(c, w["hb"], w["address_id"]).json()["ready"]
    of = {s["seller_id"]: s["shop_order_id"] for s in ok(place(c, w["hb"], w["address_id"]), 201)["shop_orders"]}
    rows = [(w["so"], w["cid"], ["Chà bông nấm"]), (w["so"], None, ["Chà bông nấm", "Nước tương"]),
            (of[w["s1"]], None, ["Mì căn", "Nước tương"]), (of[w["s2"]], None, ["Tương ớt"])]
    expected = {}
    for shop_order_id, complaint_id, names in rows:
        r = Refund(shop_order_id=shop_order_id, complaint_id=complaint_id, amount=1000, reason="Kiểm thử", status="UNDER_REVIEW", opened_at=clock.now())
        session.add(r)
        session.commit()
        expected[r.refund_id] = names
    items = ok(c.get("/staff/refunds/board", headers=sp, params={"tab": "todo"}))["items"]
    assert {i["refund_id"]: sorted(i["product_names"]) for i in items} == expected


def test_more_complaints_or_refunds_ask_the_database_no_more_often(w, session):
    c, sp = w["c"], w["sp"]

    def refund(shop_order_id: int) -> None:
        session.add(Refund(shop_order_id=shop_order_id, amount=1000, reason="Kiểm thử", status="UNDER_REVIEW", opened_at=clock.now()))
        session.commit()

    lists = {"complaints": lambda: ok(c.get("/staff/complaints", headers=sp)),
             "refunds": lambda: ok(c.get("/staff/refunds/board", headers=sp, params={"tab": "todo"}))["items"]}
    refund(w["so"])
    assert [len(get()) for get in lists.values()] == [1, 1]
    one = {name: count_queries(get) for name, get in lists.items()}
    for items in ({w["p1"]: 1}, {w["p4"]: 1}, {w["p1"]: 1, w["p3"]: 1}):
        so = order_of(c, w, w["h1"], items, deliver=True)
        ok(complain(c, w["hb"], so), 201)
        refund(so)
    assert [len(get()) for get in lists.values()] == [4, 4]
    assert {name: count_queries(get) for name, get in lists.items()} == one


def test_the_case_shows_every_measure_that_waits_or_is_in_force_on_its_product(w, session):
    c, sp, ad = w["c"], w["sp"], w["ad"]
    whole = order_of(c, w, w["h1"], {w["p1"]: 1, w["p3"]: 1}, deliver=True)
    all_products = ok(complain(c, w["hb"], whole), 201)["complaint_id"]
    code = session.get(Batch, w["unused"]).batch_code

    def live(complaint_id: int = w["cid"], h=sp) -> list[tuple]:
        rows = ok(c.get(f"/staff/complaints/{complaint_id}", headers=h))["live_measures"]
        return [(m["measure_id"], m["action"], m["status"], m["product_name"], m["batch_code"]) for m in rows]

    assert live() == live(all_products) == []
    lock = propose(c, sp, batch_id=w["unused"])  # another batch than the buyer received: still the same product
    locked = (lock, "LOCK_BATCH", "PROPOSED", "Chà bông nấm", code)
    assert live() == live(h=w["mo"]) == live(all_products) == [locked]
    hide = propose(c, sp, product_id=w["p3"])
    assert ok(step(c, sp, hide, "apply"))["status"] == "ESCALATED"
    assert live() == [locked, (hide, "HIDE_PRODUCT", "ESCALATED", "Chà bông nấm", None)]
    ok(step(c, ad, hide, "apply"))
    ok(step(c, ad, lock, "apply"))
    in_force = [(lock, "LOCK_BATCH", "APPLIED", "Chà bông nấm", code), (hide, "HIDE_PRODUCT", "APPLIED", "Chà bông nấm", None)]
    assert live() == in_force

    # Another product of the same order belongs to the complaint about the whole order, not to the one about Chà bông nấm.
    other = propose(c, sp, product_id=w["p1"])
    propose(c, sp, product_id=w["p4"])  # in neither order
    assert live() == in_force and live(all_products) == [*in_force, (other, "HIDE_PRODUCT", "PROPOSED", "Nước tương", None)]
    ok(step(c, ad, other, "reject", "Chưa đủ căn cứ"))
    assert live(all_products) == in_force
    ok(step(c, ad, hide, "lift", "Đã khắc phục"))
    assert live() == in_force[:1]
    ok(step(c, ad, lock, "lift", "Đã khắc phục"))
    assert live() == live(all_products) == []


def test_the_actions_follow_the_status_and_the_person(w):
    c, sp, ad = w["c"], w["sp"], w["ad"]
    may = lambda mid: ["".join(k[0] for k in ("apply", "reject", "lift") if detail(c, h, mid)["actions"][k]) for h in (sp, ad)]  # noqa: E731
    hide = propose(c, sp, product_id=w["p3"], complaint_id=w["cid"])
    assert may(hide) == ["ar", "ar"]
    ok(step(c, sp, hide, "apply"))
    assert may(hide) == ["", "ar"]  # ESCALATED: only the Administrator
    ok(step(c, ad, hide, "apply"))
    assert may(hide) == ["", "l"]
    lock = private_created(submit(c, sp, batch_id=w["used"], complaint_id=w["cid"]))["measure_id"]
    assert may(lock) == ["l", "l"]
    ok(step(c, sp, lock, "lift", "Lô đã được kiểm tra lại"))
    ok(step(c, ad, hide, "lift", "Nhãn đã sửa đúng"))
    assert may(lock) == may(hide) == ["", ""]
    d = detail(c, sp, hide)
    assert (d["status"], d["lift_reason"], d["lifted_by_name"], d["decided_by_name"]) == ("LIFTED", "Nhãn đã sửa đúng", "admin", "admin")
    refused = propose(c, sp, product_id=w["p4"])
    ok(step(c, ad, refused, "reject", "Chưa đủ căn cứ"))
    d = detail(c, sp, refused)
    assert (d["status"], d["decision_reason"], d["lift_reason"], d["lifted_by_name"]) == ("REJECTED", "Chưa đủ căn cứ", None, None)


def test_who_decides_may_open_the_files_of_the_case(w, session):
    c, sp, ad = w["c"], w["sp"], w["ad"]
    mid = private_created(submit(c, sp, product_id=w["p3"], complaint_id=w["cid"]))["measure_id"]
    evidence = [e["evidence_id"] for e in detail(c, ad, mid)["case"]["evidence"]]
    url = lambda e: f"{M}/{mid}/evidence/{e}/file"  # noqa: E731
    downloads = lambda: session.scalar(select(func.count()).select_from(AuditLog).where(  # noqa: E731
        AuditLog.entity_name == "COMPLAINT_EVIDENCE", AuditLog.action == "DOWNLOAD_FILE"))
    before = downloads()
    for e in evidence:
        r = c.get(url(e), headers=ad)
        assert r.status_code == 200 and r.content.startswith(b"%PDF") and r.headers["content-type"] == "application/pdf"
        assert "no-store" in r.headers["cache-control"] and r.headers["x-content-type-options"] == "nosniff"
    session.commit()
    assert downloads() == before + len(evidence) == before + 2
    row = session.scalars(select(AuditLog).where(AuditLog.entity_name == "COMPLAINT_EVIDENCE").order_by(AuditLog.log_id.desc())).first()
    assert (row.entity_id, row.staff_id) == (str(evidence[-1]), session.scalar(select(Staff.staff_id).where(Staff.email == "admin@san.vn")))
    assert err(c.get(url(evidence[0]), headers=w["mo"])) == (403, "PERMISSION_DENIED")
    for h in (w["hb"], w["h1"]):
        assert err(c.get(url(evidence[0]), headers=h)) == (403, "WRONG_ACCOUNT_KIND")
    assert err(c.get(url(evidence[0]))) == (401, "NOT_AUTHENTICATED")
    assert err(c.get(url(999999), headers=ad)) == (404, "EVIDENCE_NOT_FOUND")

    # A file of another case of the same shop does not open through this measure.
    so = order_of(c, w, w["h1"], {w["p3"]: 1}, deliver=True)
    other = ok(complain(c, w["hb"], so), 201)
    [file] = other["evidence"]
    assert err(c.get(url(file["evidence_id"]), headers=ad)) == (404, "EVIDENCE_NOT_FOUND")
    session.commit()
    assert downloads() == before + 2  # a refusal is not written down as a download
    # This page did not widen anything else: the case itself stays closed to the Administrator.
    assert c.get(f"/complaint-evidence/{evidence[0]}/file", headers=ad).status_code in (403, 404)


def test_the_photo_stays_visible_to_who_decides_while_the_product_is_hidden(w, session):
    c, ad = w["c"], w["ad"]
    image_id = next(i for i in targets(c, w["sp"], q="chà bông")["items"])["image_id"]
    public = f"/product-images/{image_id}/file"
    assert session.get(VersionImage, image_id).face == "FRONT"
    seen = c.get(public)
    assert seen.status_code == 200
    hide = propose(c, w["sp"], product_id=w["p3"], complaint_id=w["cid"])
    ok(step(c, ad, hide, "apply"))
    url = f"{M}/{hide}/photo"
    for h in (w["sp"], ad):
        r = c.get(url, headers=h)
        assert r.status_code == 200 and r.content == seen.content and r.headers["content-type"] == seen.headers["content-type"]
        assert "no-store" in r.headers["cache-control"] and r.headers["x-content-type-options"] == "nosniff"
    assert err(c.get(url)) == (401, "NOT_AUTHENTICATED") and err(c.get(url, headers=w["mo"])) == (403, "PERMISSION_DENIED")
    for h in (w["hb"], w["h1"]):
        assert err(c.get(url, headers=h)) == (403, "WRONG_ACCOUNT_KIND")
    # The public address did not open up for a hidden product.
    assert err(c.get(public)) == (401, "NOT_AUTHENTICATED") and err(c.get(public, headers=w["hb"])) == (403, "WRONG_ACCOUNT_KIND")
    assert err(c.get(f"{M}/999999/photo", headers=ad)) == (404, "MEASURE_NOT_FOUND")

    bare = propose(c, w["sp"], product_id=w["p4"])
    for image in session.scalars(select(VersionImage).join(ProductVersion, ProductVersion.version_id == VersionImage.version_id)
                                 .where(ProductVersion.product_id == w["p4"], VersionImage.face == "FRONT")):
        image.face = "INGREDIENTS"  # no front photo is left
    session.commit()
    assert err(c.get(f"{M}/{bare}/photo", headers=ad)) == (404, "IMAGE_NOT_FOUND")


def test_the_photo_is_the_one_buyers_saw_whatever_the_shop_sends_afterwards(client, session, fake_ocr):
    """The newest version with an APPROVE decision; nobody approved what waits, was sent back, was refused or was withdrawn."""
    ref = product_reference(session)
    _, h = active_seller(client, session, ref)
    sp, ad = staff_headers(client, "sp@san.vn"), staff_headers(client, "admin@san.vn")

    def photo(product_id: int):
        rows = [m for t in ("pending", "active") for m in board(client, ad, t)["items"] if m["product_id"] == product_id]
        return client.get(f"{M}/{rows[0]['measure_id']}/photo", headers=ad)

    def next_version(product_id: int) -> tuple[int, bytes]:
        """Version 2 with a front photo of its own, submitted."""
        v = ok(client.post(f"/sellers/me/products/{product_id}/versions", headers=h), 201)["version_id"]
        for i in ok(client.get(f"/sellers/me/versions/{v}", headers=h))["images"]:
            ok(client.delete(f"/sellers/me/versions/{v}/images/{i['image_id']}", headers=h))
        add_label_photos(client, h, v, fake_ocr)
        front = next(i for i in ok(client.get(f"/sellers/me/versions/{v}", headers=h))["images"] if i["face"] == "FRONT")
        ok(client.post(f"/sellers/me/versions/{v}/submit", headers=h))
        return v, client.get(f"/product-images/{front['image_id']}/file", headers=h).content

    got, want = {}, {}
    for end in ("PENDING", "REQUEST_MORE", "REJECT", "withdraw", "APPROVE"):
        pid = on_sale(client, h, ref, fake_ocr, product_name=f"Nước tương {end}")
        hide = propose(client, sp, product_id=pid)
        first = photo(pid)
        assert first.status_code == 200, end
        v2, second = next_version(pid)
        assert second != first.content
        if end == "withdraw":
            ok(client.post(f"/sellers/me/versions/{v2}/withdraw", headers=h), 201)
        elif end != "PENDING":
            ok(decide(client, v2, end))
        got[end], want[end] = photo(pid).content == first.content, end != "APPROVE"
        if end == "APPROVE":
            assert photo(pid).content == second
        ok(step(client, ad, hide, "apply"))
        assert (photo(pid).content == first.content) == want[end], f"{end}, hidden"
    assert got == want

    # Never approved: waiting, then refused.
    pid, v1 = submitted_version(client, h, ref, fake_ocr, product_name="Chưa từng duyệt")
    propose(client, sp, product_id=pid)
    assert err(photo(pid)) == (404, "IMAGE_NOT_FOUND")
    ok(decide(client, v1, "REJECT"))
    assert err(photo(pid)) == (404, "IMAGE_NOT_FOUND")


# --- what buyers see ------------------------------------------------------------------------------------------------------------------

def test_a_hidden_product_leaves_every_list_and_comes_back_when_lifted(w):
    c, ad, p3 = w["c"], w["ad"], w["p3"]
    lists = {"search": {"q": "Chà bông"}, "newest": {"page_size": 10}, "best selling": {"sort": "best_selling", "page_size": 10},
             "category": {"category_id": w["ref"]["cat_sauce"], "page_size": 8}, "blog ingredient": {"barcode": "8930000000019"}, "vegan": {"diet": "VEGAN"}}
    shown = lambda: {name: p3 in [i["product_id"] for i in ok(c.get("/products/search", params=q))["items"]] for name, q in lists.items()}  # noqa: E731
    assert shown() == dict.fromkeys(lists, True)
    assert put_item(c, w["hb"], p3, 1).status_code == 200 and quote(c, w["hb"], w["address_id"]).json()["ready"]

    mid = private_created(submit(c, w["sp"], product_id=p3, complaint_id=w["cid"]))["measure_id"]
    assert shown() == dict.fromkeys(lists, True)  # waiting for the Administrator changes nothing yet
    ok(step(c, ad, mid, "apply"))
    assert shown() == dict.fromkeys(lists, False) and c.get(f"/products/{p3}").status_code == 404
    [line] = ok(c.get("/buyers/me/cart", headers=w["hb"]))["shops"][0]["lines"]
    assert (line["product_id"], line["purchasable"]) == (p3, False)
    assert err(place(c, w["hb"], w["address_id"])) == (409, "CART_HAS_UNAVAILABLE_ITEMS")
    mine = ok(c.get("/sellers/me/measures", headers=w["h1"]))
    assert [(m["measure_id"], m["status"], m["reason"]) for m in mine] == [(mid, "APPLIED", WHY)]  # the shop sees it

    ok(step(c, ad, mid, "lift", "Nhãn đã sửa đúng"))
    assert shown() == dict.fromkeys(lists, True) and c.get(f"/products/{p3}").status_code == 200
    assert place(c, w["hb"], w["address_id"]).status_code == 201


def test_a_hidden_product_is_not_offered_as_a_similar_product(client, session, fake_ocr, fake_embedder):
    from tests.fakes import unit
    ref = product_reference(session)
    _, h = active_seller(client, session, ref)
    pid = visual_product(client, h, ref, fake_ocr, fake_embedder, 0, "Chà bông nấm")
    photo = fake_embedder.photo(unit((0, 1.0)))
    similar = lambda: [s["item"]["product_id"] for s in ok(by_image(client, photo))["similar"]]  # noqa: E731
    assert similar() == [pid]
    mid = ok(submit(client, staff_headers(client, "sp@san.vn"), product_id=pid), 201)["measure_id"]
    ad = staff_headers(client, "admin@san.vn")
    ok(step(client, ad, mid, "apply"))
    assert similar() == []
    ok(step(client, ad, mid, "lift", "Đã khắc phục"))
    assert similar() == [pid]


# --- at the same moment ------------------------------------------------------------------------------------------------------------------

@pytest.fixture
def rush(client, session, fake_ocr):
    """An escalated measure that hides p1, two people who may decide it, and buyers with p1 ready to be ordered."""
    m = market(client, session, fake_ocr)
    ids = [create_staff(session, f"ad{i}@san.vn", ["Administrator"]) for i in range(2)]
    sp = staff_headers(client, "sp@san.vn")
    hide = propose(client, sp, product_id=m["p1"])
    assert step(client, sp, hide, "apply").json()["status"] == "ESCALATED"
    people = []
    for i in range(3):
        h, address_id = buyer(client, email=f"b{i}@example.com")
        assert put_item(client, h, m["p1"], 1).status_code == 200 and quote(client, h, address_id).json()["ready"]
        people.append((session.scalar(select(Buyer.buyer_id).where(Buyer.email == f"b{i}@example.com")), address_id))
    session.commit()

    def checkout(i: int):
        return lambda s: orders.place_order(s, people[i][0], order_schemas.OrderIn(address_id=people[i][1], payment_method="COD", request_key=f"rush-order-{i}"))

    return {**m, "ids": ids, "hide": hide, "sp": sp, "checkout": checkout, "apply": lambda s: measures.apply(s, ids[0], hide)}


def orders_now(session) -> int:
    session.expire_all()
    return session.scalar(select(func.count()).select_from(Order)) or 0


@pytest.mark.parametrize("first, second, end", [("apply", "reject", "APPLIED"), ("reject", "apply", "REJECTED"), ("apply", "apply", "APPLIED")])
def test_two_people_deciding_the_same_measure_only_the_first_counts(session, rush, first, second, end):
    a, b = rush["ids"]
    run = {"apply": lambda who: lambda s: measures.apply(s, who, rush["hide"]), "reject": lambda who: lambda s: measures.reject(s, who, rush["hide"], "Chưa đủ căn cứ")}
    r = in_order(run[first](a), run[second](b))
    assert r.waited and refusal(r.second) == "MEASURE_STATUS_CONFLICT"
    session.expire_all()
    m = session.get(Measure, rush["hide"])
    assert (m.status, m.decided_by) == (end, a) and session.get(Product, rush["p1"]).staff_hidden is (end == "APPLIED")
    decided = select(func.count()).select_from(AuditLog).where(AuditLog.entity_name == "MEASURE", AuditLog.action.in_(["APPLY", "REJECT"]))
    assert session.scalar(decided) == 1


def test_two_people_starting_the_same_measure_leave_one(client, session, rush):
    lift = client.post(f"{M}/{rush['hide']}/reject", headers=staff_headers(client, "admin@san.vn"), json={"reason": "Làm lại từ đầu"})
    assert lift.status_code == 200
    session.commit()
    from app.modules.measures import schemas
    body = schemas.ProposeIn(action="HIDE_PRODUCT", product_id=rush["p1"], reason=WHY)
    out = all_at_once(*[lambda s, who=who: measures.propose(s, who, body) for who in rush["ids"]])
    assert sorted(str(refusal(r)) for r in out) == ["MEASURE_EXISTS", "None"]


def test_a_checkout_that_meets_a_hide_on_its_way_is_refused(session, rush):
    r = in_order(rush["apply"], rush["checkout"](0))
    assert r.waited, "the checkout did not wait for the measure"
    assert refusal(r.second) == "CART_HAS_UNAVAILABLE_ITEMS" and orders_now(session) == 0
    assert session.get(Product, rush["p1"]).staff_hidden is True


def test_a_hide_that_meets_a_checkout_on_its_way_waits_and_keeps_the_order(client, session, rush):
    r = in_order(rush["checkout"](0), rush["apply"])
    assert r.waited, "the measure did not wait for the checkout"
    assert refusal(r.second) is None and orders_now(session) == 1
    assert session.scalars(select(ShopOrder.status)).all() == ["PLACED"] and session.get(Product, rush["p1"]).staff_hidden is True
    assert detail(client, rush["sp"], rush["hide"])["open_orders"] == 1  # the order that slipped in before is traced


def test_a_batch_locked_while_somebody_checks_out_is_not_sold(client, session, rush):
    batch = batches_of(session, rush["p1"])[0]
    lock = propose(client, rush["sp"], batch_id=batch)
    session.commit()
    r = in_order(lambda s: measures.apply(s, rush["ids"][0], lock), rush["checkout"](0))
    assert r.waited and refusal(r.second) in ("CART_HAS_UNAVAILABLE_ITEMS", "INSUFFICIENT_STOCK") and orders_now(session) == 0


def test_many_checkouts_and_a_hide_at_once_never_break(session, rush):
    codes = [refusal(r) for r in all_at_once(*[rush["checkout"](i) for i in range(3)], rush["apply"])]
    assert codes[3] is None and set(codes[:3]) <= {None, "CART_HAS_UNAVAILABLE_ITEMS"}
    assert orders_now(session) == codes[:3].count(None) and session.get(Product, rush["p1"]).staff_hidden is True
