"""Numbers on the seller and staff tabs: only what needs that person's action now."""

from datetime import timedelta

import pytest
from sqlalchemy import update

from app.core import clock
from app.models import Document, SellerApplication
from tests.fulfilment_factories import accept, demo_event, placed, reject, seller_event, waybill
from tests.product_factories import decide, product_reference, staff_headers, submitted_version
from tests.refund_factories import admin, callback, moderator, nobody, open_refund, set_support_limit
from tests.refund_factories import decide as refund_decide
from tests.support_factories import act, claim, complain, delivered, support

SELLER, STAFF = "/sellers/me/badges", "/staff/badges"


def seller(client, h) -> dict:
    r = client.get(SELLER, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def test_orders_count_until_the_parcel_is_handed_over(demo_client, session, fake_ocr):
    p = placed(demo_client, session, fake_ocr)
    assert seller(demo_client, p["h1"])["orders"] == 1 and seller(demo_client, p["h2"])["orders"] == 1
    accept(demo_client, p["h1"], p["so1"])
    shipment = waybill(demo_client, p["h1"], p["so1"]).json()["shipment_id"]
    assert seller(demo_client, p["h1"])["orders"] == 1  # accepted, still to hand over
    seller_event(demo_client, p["h1"], shipment)
    assert seller(demo_client, p["h1"])["orders"] == 0
    demo_event(demo_client, p["h1"], shipment, "DELIVERED")
    reject(demo_client, p["h2"], p["so2"])
    assert seller(demo_client, p["h1"])["orders"] == 0 and seller(demo_client, p["h2"])["orders"] == 0


def test_an_online_order_counts_once_it_is_paid(demo_client, session, fake_ocr):
    p = placed(demo_client, session, fake_ocr, method="ONLINE")
    assert seller(demo_client, p["h1"])["orders"] == 0  # the shop cannot accept it yet
    txn = demo_client.post(f"/buyers/me/orders/{p['order']['order_id']}/payments", headers=p["hb"]).json()
    callback(demo_client, txn["request_ref"], txn["amount"])
    assert seller(demo_client, p["h1"])["orders"] == 1


@pytest.mark.parametrize("decision", ["REQUEST_MORE", "REJECT"])
def test_products_that_need_a_new_version(demo_client, session, fake_ocr, decision):
    p = placed(demo_client, session, fake_ocr)
    product_id, version_id = submitted_version(demo_client, p["h1"], p["ref"], fake_ocr, product_name="Chà bông nấm")
    assert seller(demo_client, p["h1"])["products"] == 0
    assert decide(demo_client, version_id, decision).status_code == 200
    assert seller(demo_client, p["h1"])["products"] == 1 and seller(demo_client, p["h2"])["products"] == 0
    assert demo_client.post(f"/sellers/me/products/{product_id}/versions", headers=p["h1"]).status_code == 201
    assert seller(demo_client, p["h1"])["products"] == 0


def test_complaints_waiting_for_the_shop(demo_client, session, fake_ocr):
    p = delivered(demo_client, session, fake_ocr)
    cid = complain(demo_client, p["hb"], p["so1"]).json()["complaint_id"]
    sp = support(demo_client, session)
    assert seller(demo_client, p["h1"])["complaints"] == 1  # it may answer before anybody asks
    claim(demo_client, sp, cid)
    act(demo_client, sp, cid, "ask-seller")
    assert seller(demo_client, p["h1"])["complaints"] == 1 and seller(demo_client, p["h2"])["complaints"] == 0
    r = demo_client.post(f"/sellers/me/complaints/{cid}/explanation", headers=p["h1"],
                         data={"explanation": "Hàng được đóng gói đúng quy cách", "agrees": "false"})
    assert r.status_code == 200, r.text
    assert seller(demo_client, p["h1"])["complaints"] == 0


def test_overview_counts_the_application_and_the_papers(demo_client, session, fake_ocr):
    p = placed(demo_client, session, fake_ocr)
    papers = lambda: seller(demo_client, p["h1"])  # noqa: E731
    assert papers()["overview"] == 0
    attp = (Document.seller_id == p["s1"]) & (Document.doc_type_id == p["ref"]["dt_attp"])

    def expires_in(days: int) -> None:
        session.execute(update(Document).where(attp).values(expiry_date=clock.today() + timedelta(days=days)))
        session.commit()
    expires_in(31)
    assert papers()["overview"] == 0
    expires_in(30)
    body = papers()
    assert body["overview"] == 1 and body["papers"][0]["type_name"] == "Giấy chứng nhận ATTP" and body["papers"][0]["expired"] is False
    expires_in(-1)
    assert papers()["papers"][0]["expired"] is True
    session.execute(update(SellerApplication).where(SellerApplication.seller_id == p["s1"]).values(status="NEED_MORE"))
    session.commit()
    assert papers()["overview"] == 2
    # A newer copy that lasts longer (even while it waits to be checked) settles the paper.
    old = session.query(Document).filter(attp).one()
    session.add(Document(seller_id=p["s1"], doc_type_id=old.doc_type_id, application_id=old.application_id, issuer="UBND", issue_date=clock.today(),
                         expiry_date=clock.today() + timedelta(days=300), file_url="x", check_status="UNCHECKED", uploaded_at=clock.now()))
    session.commit()
    assert papers()["overview"] == 1 and papers()["papers"] == []


def test_staff_badges_follow_the_permissions(client, session, fake_ocr):
    from tests.product_factories import active_seller
    ref = product_reference(session)
    _, h = active_seller(client, session, ref)
    submitted_version(client, h, ref, fake_ocr)
    mod = client.get(STAFF, headers=staff_headers(client)).json()
    assert (mod["applications"], mod["product_versions"]) == (0, 1)
    ad = client.get(STAFF, headers=admin(client, session)).json()
    assert (ad["applications"], ad["product_versions"]) == (None, None)  # no permission: no number
    assert (mod["complaints"], ad["complaints"]) == (0, 0)
    assert client.get(STAFF, headers=nobody(client, session)).json() == dict.fromkeys(
        ("applications", "product_versions", "complaints", "sellers", "measures", "refunds", "payments"))


def test_the_staff_complaint_number_is_what_that_person_can_do_now(demo_client, session, fake_ocr):
    p = delivered(demo_client, session, fake_ocr)
    cid = complain(demo_client, p["hb"], p["so1"]).json()["complaint_id"]
    sp, other, ad = support(demo_client, session), moderator(demo_client, session), admin(demo_client, session)
    n = lambda h: demo_client.get(STAFF, headers=h).json()["complaints"]  # noqa: E731
    todo = lambda h: [x["complaint_id"] for x in demo_client.get("/staff/complaints", headers=h, params={"todo": True}).json()]  # noqa: E731
    assert (n(sp), n(other), n(ad)) == (1, 1, 0)
    claim(demo_client, sp, cid)
    assert (n(sp), n(other), n(ad)) == (1, 0, 0)
    act(demo_client, sp, cid, "ask-seller")
    assert n(sp) == 0  # it is the shop's turn
    set_support_limit(session, 1000)
    act(demo_client, sp, cid, "resume")
    rid = open_refund(demo_client, sp, cid, 20000).json()["refund_id"]
    assert (n(sp), n(other), n(ad)) == (1, 1, 1)  # a refund waits for anybody who may decide it
    refund_decide(demo_client, sp, rid, "approve")  # above the limit
    assert (n(sp), n(other), n(ad)) == (1, 0, 1) and todo(ad) == [cid] and todo(other) == []


def test_badges_are_for_their_own_kind_of_account(demo_client, session, fake_ocr):
    p = placed(demo_client, session, fake_ocr)
    assert demo_client.get(SELLER, headers=p["hb"]).status_code == 403
    assert demo_client.get(SELLER, headers=staff_headers(demo_client)).status_code == 403
    assert demo_client.get(STAFF, headers=p["h1"]).status_code == 403
    assert demo_client.get(SELLER).status_code == 401 and demo_client.get(STAFF).status_code == 401
