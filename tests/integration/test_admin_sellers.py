"""Package 2 of the staff area (docs/qa/ADMIN_PLAN.md): find a shop, see it, suspend and restore it (UC18).

Written from UC18 and the frozen contract, not from the code."""

from datetime import timedelta

import pytest
from sqlalchemy import func, select, update

from app import jobs
from app.core import clock
from app.models import Buyer, Document, Order, Seller, SellerApplication, SellerDecision, ShopOrder, Staff
from app.modules.orders import schemas as order_schemas
from app.modules.orders import service as orders
from app.modules.selling import service as selling
from tests.factories import create_doc_type, register_seller
from tests.fulfilment_factories import accept, cancel, demo_event, reject, seller_event, shipped, waybill
from tests.order_factories import buyer, market, on_sale, place, put_item, quote, ready_cart
from tests.product_factories import active_seller, product_reference, staff_headers, submitted_version
from tests.race import all_at_once, in_order, refusal

SEARCH = "/staff/sellers/search"
ADMIN, MOD, SUP = "admin@san.vn", "mod@san.vn", "sp@san.vn"


def err(r) -> tuple[int, str]:
    return r.status_code, r.json()["error"]["code"]


def ok(r, status: int = 200):
    assert r.status_code == status, r.text
    return r.json()


def set_status(session, seller_id: int, status: str) -> None:
    session.execute(update(Seller).where(Seller.seller_id == seller_id).values(selling_status=status))
    session.commit()


def set_paper(session, seller_id: int, doc_type_id: int, **values) -> None:
    session.execute(update(Document).where(Document.seller_id == seller_id, Document.doc_type_id == doc_type_id).values(**values))
    session.commit()


def add_paper(session, seller_id: int, doc_type_id: int, status: str, days: int = 200) -> None:
    session.add(Document(seller_id=seller_id, doc_type_id=doc_type_id, issuer="UBND", issue_date=clock.today() - timedelta(days=400),
                         expiry_date=clock.today() + timedelta(days=days), file_url="x.pdf", check_status=status, uploaded_at=clock.now()))
    session.commit()


def detail(client, h, seller_id: int) -> dict:
    return ok(client.get(f"/staff/sellers/{seller_id}", headers=h))


def change(client, h, seller_id: int, action: str, reason: str = "Bán hàng không đúng giấy phép"):
    return client.post(f"/staff/sellers/{seller_id}/{action}", headers=h, json={"reason": reason})


# --- search ------------------------------------------------------------------------------------------------------------

def test_search_by_name_or_email_with_status_and_paging(client, session):
    ref = product_reference(session)
    s1, _ = active_seller(client, session, ref, email="an_lac@example.com", shop_name="Vườn Chay An Lạc")
    names = {s1: "Vườn Chay An Lạc"}
    for n, (email, name) in enumerate([("anxlac@example.com", "Bếp Xanh"), ("ba@example.com", "Đậu 100% Việt"), ("tu@example.com", "Đậu 100 Việt")]):
        names[ok(register_seller(client, ref, email=email, shop_name=name, tax_code=f"040000000{n}"), 201)["seller_id"]] = name
    ad, mo = staff_headers(client, ADMIN), staff_headers(client, MOD)

    def found(h=ad, **q):
        body = ok(client.get(SEARCH, headers=h, params=q))
        assert body["total"] >= len(body["items"])
        return sorted(i["shop_name"] for i in body["items"])

    assert found() == found(mo) == sorted(names.values())
    assert found(q="bếp") == ["Bếp Xanh"] and found(q="  Bếp Xanh ") == ["Bếp Xanh"]  # any case, spaces around do not count
    assert found(q="ba@example") == ["Đậu 100% Việt"]
    assert found(q="100%") == ["Đậu 100% Việt"] and found(q="%") == ["Đậu 100% Việt"]  # % and _ are plain characters
    assert found(q="an_lac") == ["Vườn Chay An Lạc"]
    assert found(q="không có đâu") == []
    assert found(status="ACTIVE") == ["Vườn Chay An Lạc"] and len(found(status="PENDING")) == 3
    assert found(status="PENDING", q="Đậu") == ["Đậu 100 Việt", "Đậu 100% Việt"] and found(status="SUSPENDED") == []

    [item] = ok(client.get(SEARCH, headers=ad, params={"q": "an lạc"}))["items"]
    assert item == {"seller_id": s1, "shop_name": "Vườn Chay An Lạc", "email": "an_lac@example.com", "business_type": "HOUSEHOLD", "selling_status": "ACTIVE",
                    "application_status": "APPROVED"}

    pages = [ok(client.get(SEARCH, headers=ad, params={"page": p, "page_size": 3})) for p in (1, 2, 3)]
    assert [(len(p["items"]), p["total"], p["page"], p["page_size"]) for p in pages] == [(3, 4, 1, 3), (1, 4, 2, 3), (0, 4, 3, 3)]
    assert sorted(i["seller_id"] for p in pages for i in p["items"]) == sorted(names)  # nobody twice, nobody lost
    assert ok(client.get(SEARCH, headers=ad))["page_size"] == 20


def test_search_refuses_bad_input_and_people_without_the_permission(client, session):
    product_reference(session)
    ad = staff_headers(client, ADMIN)
    for bad in ({"page": 0}, {"page": "hai"}, {"page_size": 0}, {"page_size": 51}, {"q": ""}, {"q": "   "}, {"q": "a" * 101}, {"status": "ĐANG BÁN"}):
        assert err(client.get(SEARCH, headers=ad, params=bad)) == (422, "VALIDATION_ERROR"), bad
    assert ok(client.get(SEARCH, headers=ad, params={"q": "a" * 100, "page_size": 50}))["items"] == []
    assert err(client.get(SEARCH, headers=staff_headers(client, SUP))) == (403, "PERMISSION_DENIED")
    assert err(client.get(SEARCH)) == (401, "NOT_AUTHENTICATED")


# --- the shop's page ------------------------------------------------------------------------------------------------------

def test_the_page_counts_products_on_sale_and_open_orders(demo_client, session, fake_ocr):
    """Shop 1: p1 and p5 on sale; one product hidden by the shop, one without stock, one waiting for approval.
    Orders: PLACED, ACCEPTED, SHIPPING and CANCEL_PENDING are open; DELIVERED, CANCELLED and REJECTED are not."""
    c, m = demo_client, market(demo_client, session, fake_ocr)
    h1, ref = m["h1"], m["ref"]
    on_sale(c, h1, ref, fake_ocr, product_name="Chà bông nấm")
    hidden = on_sale(c, h1, ref, fake_ocr, product_name="Mì căn")
    assert c.patch(f"/sellers/me/products/{hidden}", headers=h1, json={"seller_hidden": True}).status_code == 200
    on_sale(c, h1, ref, fake_ocr, product_name="Hết hàng", batches=())
    submitted_version(c, h1, ref, fake_ocr, product_name="Chờ duyệt")

    def order() -> int:
        ready_cart(c, m, q1=1, q2=0)
        return ok(place(c, m["hb"], m["address_id"]), 201)["shop_orders"][0]["shop_order_id"]

    order()  # PLACED
    assert accept(c, h1, order()).status_code == 200
    assert seller_event(c, h1, shipped(c, h1, order())).status_code == 200  # SHIPPING
    pending = order()
    shipped(c, h1, pending)
    assert cancel(c, m["hb"], pending).status_code == 200  # a waybill exists: CANCEL_PENDING
    done = shipped(c, h1, order())
    seller_event(c, h1, done)
    assert demo_event(c, h1, done, "DELIVERED").status_code == 200
    assert cancel(c, m["hb"], order()).status_code == 200
    assert reject(c, h1, order()).status_code == 200
    session.expire_all()
    assert sorted(session.scalars(select(ShopOrder.status))) == ["ACCEPTED", "CANCELLED", "CANCEL_PENDING", "DELIVERED", "PLACED", "REJECTED", "SHIPPING"]

    d = detail(c, staff_headers(c, MOD), m["s1"])
    assert (d["products_on_sale"], d["open_orders"]) == (2, 4)
    found = [i for i in ok(c.get("/products/search"))["items"] if i["shop"]["seller_id"] == m["s1"]]
    assert len(found) == 2  # the same number a buyer sees
    assert d["email"] == "shop@example.com" and d["registered_at"].endswith("+07:00")
    assert sorted(d["categories"]) == ["Bánh và đồ ăn vặt", "Gia vị và nước chấm"]
    assert [(x["decision_type"], x["staff_name"]) for x in d["decisions"]] == [("APPROVE", "mod")]
    other = detail(c, staff_headers(c, ADMIN), m["s2"])
    assert (other["products_on_sale"], other["open_orders"]) == (1, 0)  # nothing of shop 1 leaks into shop 2
    assert "Nguyễn An" not in str(d)


def test_only_granted_categories_are_listed(client, session):
    ref = product_reference(session)
    sid, _ = active_seller(client, session, ref, grant=("cat_sauce",))
    assert detail(client, staff_headers(client, MOD), sid)["categories"] == ["Gia vị và nước chấm"]


def test_the_newest_application_is_told_in_the_list_and_on_the_page(client, session):
    """Shop A: round 1 approved, then round 2 waits, is sent back, is refused. Shop B: first round waits. Shop C never applied."""
    ref = product_reference(session)
    a, _ = active_seller(client, session, ref, email="a@example.com", shop_name="Quán A")
    b = ok(register_seller(client, ref, email="b@example.com", shop_name="Quán B", tax_code="0400000001"), 201)
    never = Seller(shop_name="Quán C", email="c@example.com", password_hash="x", phone="0900000000", pickup_address="1 Lê Lợi",
                   selling_status="PENDING", registered_at=clock.now())
    session.add(never)
    session.commit()
    mo = staff_headers(client, MOD)

    def told() -> dict:
        rows = {i["seller_id"]: i["application_status"] for i in ok(client.get(SEARCH, headers=mo))["items"]}
        for seller_id, status in rows.items():
            assert detail(client, mo, seller_id)["application_status"] == status  # the list and the page say the same
        return rows

    assert told() == {a: "APPROVED", b["seller_id"]: "PENDING", never.seller_id: None}
    assert detail(client, mo, b["seller_id"])["application_id"] == b["application_id"]
    assert detail(client, mo, never.seller_id)["application_id"] is None

    first = session.scalars(select(SellerApplication).where(SellerApplication.seller_id == a)).one()
    assert detail(client, mo, a)["application_id"] == first.application_id
    copied = ("seller_id", "legal_name", "tax_code", "business_type", "business_address", "representative_name", "representative_id_no")
    second = SellerApplication(**{k: getattr(first, k) for k in copied}, round_no=2, status="PENDING", submitted_at=clock.now())
    session.add(second)
    session.commit()
    for status in ("PENDING", "NEED_MORE", "REJECTED"):
        second.status = status
        session.commit()
        assert told() == {a: status, b["seller_id"]: "PENDING", never.seller_id: None}
        d = detail(client, mo, a)
        assert (d["application_id"], d["selling_status"]) == (second.application_id, "ACTIVE")  # a new round takes no right away


def test_each_paper_says_whether_it_belongs_to_the_shop_or_to_a_product(client, session):
    ref = product_reference(session)
    sid, _ = active_seller(client, session, ref)
    add_paper(session, sid, ref["dt_product"], "VALID")
    papers = {d["type_name"]: (d["applies_to"], d["is_mandatory"]) for d in detail(client, staff_headers(client, MOD), sid)["documents"]}
    assert papers == {"Giấy ĐKKD hộ kinh doanh": ("SELLER", True), "Giấy chứng nhận ATTP": ("SELLER", True),
                      "Bản tự công bố": ("PRODUCT", False)}


def test_the_actions_follow_the_status_and_the_permission_not_the_papers(client, session):
    ref = product_reference(session)
    sid, _ = active_seller(client, session, ref)
    ad, mo = staff_headers(client, ADMIN), staff_headers(client, MOD)
    expected = {  # status: (Administrator, Moderator) as (suspend, restore)
        "ACTIVE": ((True, False), (False, False)), "TEMP_SUSPENDED": ((True, True), (False, True)),
        "SUSPENDED": ((False, True), (False, False)), "PENDING": ((False, False), (False, False)), "REJECTED": ((False, False), (False, False))}
    set_paper(session, sid, ref["dt_attp"], check_status="EXPIRED")  # missing papers are shown separately
    for status, rows in expected.items():
        set_status(session, sid, status)
        got = tuple((a["suspend"], a["restore"]) for a in (detail(client, h, sid)["actions"] for h in (ad, mo)))
        assert got == rows, status
        # The server agrees with the page: a closed action is refused.
        for h, (may_suspend, may_restore) in zip((ad, mo), rows, strict=True):
            if not may_suspend:
                assert change(client, h, sid, "suspend").status_code in (403, 409), status
            if not may_restore:
                assert change(client, h, sid, "restore").status_code in (403, 409), status


def test_each_missing_paper_says_what_is_wrong_with_it(client, session):
    ref = product_reference(session)
    sid, _ = active_seller(client, session, ref)
    mo, attp = staff_headers(client, MOD), ref["dt_attp"]
    states = lambda: {m["type_name"]: m["state"] for m in detail(client, mo, sid)["missing_documents"]}  # noqa: E731
    assert states() == {}
    new = create_doc_type(session, "Giấy mới", requirement="ALL")
    assert states() == {"Giấy mới": "NOT_SUBMITTED"}
    set_paper(session, sid, attp, check_status="EXPIRED", expiry_date=clock.today() - timedelta(days=3))
    assert states() == {"Giấy mới": "NOT_SUBMITTED", "Giấy chứng nhận ATTP": "EXPIRED"}
    set_paper(session, sid, attp, check_status="VALID", expiry_date=clock.today() - timedelta(days=1))  # the nightly job has not run yet
    assert states()["Giấy chứng nhận ATTP"] == "EXPIRED"
    set_paper(session, sid, attp, check_status="INVALID", expiry_date=clock.today() + timedelta(days=90))
    assert states()["Giấy chứng nhận ATTP"] == "INVALID"
    add_paper(session, sid, attp, "UNCHECKED")  # a new copy waits for the Moderator: that is what is left to do
    add_paper(session, sid, new, "UNCHECKED")
    assert states() == {"Giấy mới": "UNCHECKED", "Giấy chứng nhận ATTP": "UNCHECKED"}
    session.execute(update(Document).where(Document.check_status == "UNCHECKED").values(check_status="VALID"))
    session.commit()
    assert states() == {} and detail(client, mo, sid)["eligible_for_restore"] is True


# --- the shop reads why -----------------------------------------------------------------------------------------------------

def test_the_shop_reads_the_reason_of_its_suspension(client, session):
    ref = product_reference(session)
    sid, hs = active_seller(client, session, ref)
    ad = staff_headers(client, ADMIN)
    why = lambda: ok(client.get("/sellers/me", headers=hs))["suspension"]  # noqa: E731
    assert why() is None
    set_paper(session, sid, ref["dt_attp"], expiry_date=clock.today() - timedelta(days=1))
    assert jobs.expire_documents() == 1
    auto = why()
    assert auto["decision_type"] == "AUTO_SUSPEND" and "Giấy chứng nhận ATTP" in auto["reason"] and auto["decided_at"].endswith("+07:00")
    d = detail(client, ad, sid)
    assert (d["selling_status"], d["decisions"][-1]["decision_type"], d["decisions"][-1]["staff_name"]) == ("TEMP_SUSPENDED", "AUTO_SUSPEND", None)
    assert d["products_on_sale"] == 0

    # A later decision of another kind (a new round of papers was sent back) does not hide the reason.
    mod_id = session.scalar(select(Staff.staff_id).where(Staff.email == MOD))
    round_id = session.scalar(select(SellerApplication.application_id).where(SellerApplication.seller_id == sid))
    session.add(SellerDecision(seller_id=sid, application_id=round_id, staff_id=mod_id, decision_type="REQUEST_MORE", reason="Ảnh giấy bị mờ", decided_at=clock.now()))
    session.commit()
    assert why() == auto
    ok(change(client, ad, sid, "suspend", "<b>Bán hàng cấm</b>"))
    assert (why()["decision_type"], why()["reason"]) == ("SUSPEND", "<b>Bán hàng cấm</b>")  # as typed: the page shows it as plain text
    assert "staff" not in str(why())  # the shop is not told who decided
    add_paper(session, sid, ref["dt_attp"], "VALID")
    ok(change(client, ad, sid, "restore", "Đã nộp giấy mới"))
    assert why() is None


# --- effects ------------------------------------------------------------------------------------------------------------------

def test_a_suspended_shop_leaves_the_catalogue_but_still_handles_its_open_orders(demo_client, session, fake_ocr):
    c, m = demo_client, market(demo_client, session, fake_ocr)
    ad, h1 = staff_headers(c, ADMIN), m["h1"]
    kept = on_sale(c, h1, m["ref"], fake_ocr, product_name="Bị ẩn riêng")
    measure = ok(c.post("/staff/measures", headers=staff_headers(c, SUP), json={"action": "HIDE_PRODUCT", "product_id": kept, "reason": "Nhãn sai"}), 201)
    ok(c.post(f"/staff/measures/{measure['measure_id']}/apply", headers=ad))
    ready_cart(c, m)
    so = {s["seller_id"]: s["shop_order_id"] for s in ok(place(c, m["hb"], m["address_id"]), 201)["shop_orders"]}[m["s1"]]
    ready_cart(c, m)  # a second cart is ready to be ordered when the shop is suspended

    before = detail(c, ad, m["s1"])
    assert (before["products_on_sale"], before["open_orders"]) == (1, 1)
    ok(change(c, ad, m["s1"], "suspend"))
    after = detail(c, ad, m["s1"])
    assert (after["selling_status"], after["products_on_sale"], after["open_orders"]) == ("SUSPENDED", 0, 1)
    assert after["decisions"][-1]["staff_name"] == "admin"
    assert [i["product_id"] for i in ok(c.get("/products/search"))["items"]] == [m["p2"]]
    assert c.get(f"/products/{m['p1']}").status_code == 404
    lines = {ln["product_id"]: ln["purchasable"] for s in ok(c.get("/buyers/me/cart", headers=m["hb"]))["shops"] for ln in s["lines"]}
    assert lines == {m["p1"]: False, m["p2"]: True}
    assert err(place(c, m["hb"], m["address_id"])) == (409, "CART_HAS_UNAVAILABLE_ITEMS")
    assert err(put_item(c, m["hb"], m["p1"], 1))[0] in (404, 409)

    # The open order is not cancelled, and the shop takes it all the way to the buyer.
    session.expire_all()
    assert session.get(ShopOrder, so).status == "PLACED"
    assert accept(c, h1, so).status_code == 200
    shipment = ok(waybill(c, h1, so), 201)["shipment_id"]
    assert seller_event(c, h1, shipment).status_code == 200 and demo_event(c, h1, shipment, "DELIVERED").status_code == 200
    session.expire_all()
    assert session.get(ShopOrder, so).status == "DELIVERED" and detail(c, ad, m["s1"])["open_orders"] == 0

    # Restored: what was on sale comes back, what staff hid for its own reason does not.
    ok(change(c, ad, m["s1"], "restore", "Đã khắc phục"))
    assert sorted(i["product_id"] for i in ok(c.get("/products/search"))["items"]) == sorted([m["p1"], m["p2"]])
    assert detail(c, ad, m["s1"])["products_on_sale"] == 1
    assert place(c, m["hb"], m["address_id"]).status_code == 201


# --- a suspension and a checkout at the same moment ----------------------------------------------------------------------------

@pytest.fixture
def rush(client, session, fake_ocr):
    """Buyers with a cart of shop 1 and its delivery fee ready: `checkout(i)` is what the button "Đặt hàng" runs."""
    m = market(client, session, fake_ocr)
    people = []
    for i in range(4):
        h, address_id = buyer(client, email=f"b{i}@example.com")
        assert put_item(client, h, m["p1"], 1).status_code == 200
        assert quote(client, h, address_id).json()["ready"]
        people.append((session.scalar(select(Buyer.buyer_id).where(Buyer.email == f"b{i}@example.com")), address_id, h))
    admin_id = session.scalar(select(Staff.staff_id).where(Staff.email == ADMIN))
    session.commit()  # no old snapshot may stay open while others race

    def checkout(i: int):
        buyer_id, address_id, _ = people[i]
        return lambda s: orders.place_order(s, buyer_id, order_schemas.OrderIn(address_id=address_id, payment_method="COD", request_key=f"rush-order-{i}"))

    return {**m, "people": people, "checkout": checkout, "admin_id": admin_id, "suspend": lambda s: selling.suspend(s, admin_id, m["s1"], "Vi phạm")}


def count_orders(session) -> int:
    session.expire_all()
    return session.scalar(select(func.count()).select_from(Order)) or 0


def test_a_checkout_that_meets_a_suspension_on_its_way_is_refused(session, rush):
    r = in_order(rush["suspend"], rush["checkout"](0))
    assert r.waited, "the checkout did not wait for the suspension"
    assert refusal(r.second) == "CART_HAS_UNAVAILABLE_ITEMS"
    assert count_orders(session) == 0  # no order was placed after the suspension
    assert session.get(Seller, rush["s1"]).selling_status == "SUSPENDED"


def test_a_suspension_that_meets_a_checkout_on_its_way_waits_and_keeps_the_order(client, session, rush):
    r = in_order(rush["checkout"](0), rush["suspend"])
    assert r.waited, "the suspension did not wait for the checkout"
    assert refusal(r.second) is None
    assert count_orders(session) == 1 and session.get(Seller, rush["s1"]).selling_status == "SUSPENDED"
    assert session.scalars(select(ShopOrder.status)).all() == ["PLACED"]  # placed before, so it stays
    assert detail(client, staff_headers(client, ADMIN), rush["s1"])["open_orders"] == 1


def test_many_checkouts_a_suspension_and_the_shop_at_work_at_once_never_break(client, session, rush):
    ready_cart(client, rush, q1=1, q2=0)
    so = place(client, rush["hb"], rush["address_id"]).json()["shop_orders"][0]["shop_order_id"]
    from app.modules.orders import fulfilment
    session.commit()
    out = all_at_once(*[rush["checkout"](i) for i in range(4)], rush["suspend"],
                      lambda s: fulfilment.accept(s, rush["s1"], so))
    codes = [refusal(r) for r in out]  # refusal() fails on a deadlock or any other error
    assert set(codes[:4]) <= {None, "CART_HAS_UNAVAILABLE_ITEMS"} and codes[4:] == [None, None]
    assert count_orders(session) == 1 + codes[:4].count(None)
    for i, (_, address_id, h) in enumerate(rush["people"]):  # whoever comes afterwards is refused
        if codes[i] is not None:
            assert err(place(client, h, address_id)) == (409, "CART_HAS_UNAVAILABLE_ITEMS")
