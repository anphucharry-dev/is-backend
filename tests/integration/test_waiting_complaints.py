"""Complaints found right for which nobody has proposed a measure yet (docs/qa/ADMIN_PLAN.md, last round; open issue 103).

Written from the contract and the owner's decision, not from the code."""

import pytest
from sqlalchemy import select

from app.models import AuditLog, Complaint, Staff
from app.modules.measures import service as measures
from tests.integration.test_admin_measures import BUYER_DATA, WHY, batches_of, err, ok, order_of, private, propose, step
from tests.order_factories import market, on_sale
from tests.queries import count_queries
from tests.race import in_order, refusal
from tests.refund_factories import admin, moderator, nobody
from tests.support_factories import act, claim, complain, line_ids, support

LIST = "/staff/measures/waiting-complaints"
REASON = "Lỗi chỉ xảy ra ở một đơn hàng"
FIELDS = {"complaint_id", "tracking_code", "issue_type", "product_names", "shop_name", "resolution", "resolved_at"}


def waiting(client, h, **q) -> dict:
    return private(client.get(LIST, headers=h, params=q))


def ids(client, h, **q) -> list[int]:
    return [i["complaint_id"] for i in waiting(client, h, **q)["items"]]


def no_measure(client, h, complaint_id: int, reason: str = REASON):
    return client.post(f"/staff/complaints/{complaint_id}/no-measure", headers=h, json={"reason": reason})


def card(client, h) -> dict | None:
    return next((q for q in ok(client.get("/staff/work-queues", headers=h))["queues"] if q["queue"] == "complaints_without_measure"), None)


def marks(session) -> list[AuditLog]:
    session.expire_all()
    return list(session.scalars(select(AuditLog).where(AuditLog.action == "NO_MEASURE")))


@pytest.fixture
def w(demo_client, session, fake_ocr, fixed_clock):
    """One delivered order of "Nước tương" and "Chà bông nấm" at Chay An. Three complaints found right: about the first
    product, about the second, about the whole order; concluded 20 minutes apart, the last one made first."""
    c, m = demo_client, market(demo_client, session, fake_ocr)
    p3 = on_sale(c, m["h1"], m["ref"], fake_ocr, product_name="Chà bông nấm")
    so = order_of(c, m, m["h1"], {m["p1"]: 1, p3: 1}, deliver=True)
    first, second = line_ids(session, so)
    k = {**m, "c": c, "p3": p3, "so": so, "sp": support(c, session), "clock": fixed_clock}
    made = {"soy": ok(complain(c, m["hb"], so, line_id=first), 201), "floss": ok(complain(c, m["hb"], so, "INGREDIENT", line_id=second), 201),
            "whole": ok(complain(c, m["hb"], so, "OTHER"), 201)}
    k |= {name: x["complaint_id"] for name, x in made.items()}
    for name in ("whole", "floss", "soy"):
        fixed_clock.advance(minutes=20)
        conclude(k, k[name], f"Khiếu nại đúng: {name}")
    return k


def conclude(w, complaint_id: int, resolution: str, verification: str = "CONFIRMED") -> None:
    assert claim(w["c"], w["sp"], complaint_id).status_code == 200
    ok(act(w["c"], w["sp"], complaint_id, "resolve", verification=verification, resolution=resolution))


def test_the_list_shows_the_oldest_conclusion_first_and_names_no_buyer(w):
    page = waiting(w["c"], w["sp"])
    assert (page["total"], page["page"], page["page_size"]) == (3, 1, 20)
    assert [i["complaint_id"] for i in page["items"]] == [w["whole"], w["floss"], w["soy"]]
    assert all(set(i) == FIELDS and i["shop_name"] == "Chay An" for i in page["items"])
    assert [i["product_names"] for i in page["items"]] == [["Nước tương", "Chà bông nấm"], ["Chà bông nấm"], ["Nước tương"]]  # the whole order: every product
    assert [(i["issue_type"], i["resolution"]) for i in page["items"]] == [("OTHER", "Khiếu nại đúng: whole"), ("INGREDIENT", "Khiếu nại đúng: floss"), ("DAMAGED", "Khiếu nại đúng: soy")]
    times = [i["resolved_at"] for i in page["items"]]
    assert times == sorted(times) and len(set(times)) == 3 and all(t.endswith("+07:00") for t in times)
    # Pages
    assert ids(w["c"], w["sp"], page_size=2) == [w["whole"], w["floss"]] and ids(w["c"], w["sp"], page=2, page_size=2) == [w["soy"]]
    past = waiting(w["c"], w["sp"], page=3, page_size=2)
    assert (past["items"], past["total"]) == ([], 3)
    for bad in ({"page": 0}, {"page_size": 0}, {"page_size": 51}):
        assert err(w["c"].get(LIST, headers=w["sp"], params=bad)) == (422, "VALIDATION_ERROR")


def test_a_longer_page_asks_the_database_no_more_often(w):
    one, three = (count_queries(lambda n=n: waiting(w["c"], w["sp"], page_size=n)) for n in (1, 3))
    assert one == three


def test_there_is_no_date_limit(w):
    w["clock"].advance(days=90)
    assert len(ids(w["c"], w["sp"])) == 3


def test_the_card_counts_them_and_opens_the_complaint(w, session):
    c, sp = w["c"], w["sp"]
    q = card(c, sp)
    assert (q["permission"], q["count"], q["todo_count"]) == ("MEASURE_PROPOSE", 3, 3)
    assert q["oldest_ids"] == [i["id"] for i in q["items"]] == [w["whole"], w["floss"], w["soy"]]
    assert [i["target"] for i in q["items"]] == [{"kind": "complaint", "id": w[k]} for k in ("whole", "floss", "soy")]
    assert [i["since"] for i in q["items"]] == [i["resolved_at"] for i in waiting(c, sp)["items"]]
    assert "Chà bông nấm" in q["items"][1]["title"] and "Nước tương" in q["items"][2]["title"]
    r = c.get("/staff/work-queues", headers=sp)
    assert not any(word in r.text for word in BUYER_DATA)
    order = [x["queue"] for x in r.json()["queues"]]
    assert order.index("complaints_without_measure") == order.index("complaints_open") + 1
    assert ok(c.get("/staff/badges", headers=sp))["measures"] == 0  # the badge still counts measures to decide
    # Only those who may propose a measure are shown the card and the list.
    for h in (moderator(c, session), admin(c, session)):
        assert card(c, h) is None and err(c.get(LIST, headers=h)) == err(no_measure(c, h, w["soy"])) == (403, "PERMISSION_DENIED")
    h = nobody(c, session)
    assert err(c.get(LIST, headers=h)) == err(no_measure(c, h, w["soy"])) == (403, "PERMISSION_DENIED")
    for h in (w["hb"], w["h1"]):
        assert err(c.get(LIST, headers=h)) == err(no_measure(c, h, w["soy"])) == (403, "WRONG_ACCOUNT_KIND")
    assert err(c.get(LIST)) == (401, "NOT_AUTHENTICATED") and marks(session) == []


def test_a_measure_takes_the_complaint_off_the_list_whatever_becomes_of_it(w, session):
    c, sp, ad = w["c"], w["sp"], admin(w["c"], session)
    # A measure on the product that names no complaint answers none of them.
    alone = propose(c, sp, product_id=w["p1"])
    assert len(ids(c, sp)) == 3
    ok(step(c, sp, alone, "reject", "Chưa đủ căn cứ"))

    hide = propose(c, sp, product_id=w["p3"], complaint_id=w["floss"])
    assert ids(c, sp) == [w["whole"], w["soy"]] and card(c, sp)["count"] == 2
    assert err(no_measure(c, sp, w["floss"])) == (409, "COMPLAINT_NOT_WAITING")
    ok(step(c, ad, hide, "reject", "Chưa đủ căn cứ"))
    assert ids(c, sp) == [w["whole"], w["soy"]]  # refused: somebody has decided, it does not come back

    lock = propose(c, sp, batch_id=batches_of(session, w["p1"])[0], complaint_id=w["soy"])
    assert ok(step(c, sp, lock, "apply"))["status"] == "APPLIED" and ids(c, sp) == [w["whole"]]
    ok(step(c, sp, lock, "lift", "Cửa hàng đã thu hồi lô lỗi"))
    assert ids(c, sp) == [w["whole"]]
    assert err(no_measure(c, sp, w["soy"])) == (409, "COMPLAINT_NOT_WAITING") and marks(session) == []


def test_no_measure_needed_is_written_down_and_changes_nothing_else(w, session):
    c, sp = w["c"], w["sp"]
    session.expire_all()
    row = lambda: {k.name: getattr(session.get(Complaint, w["soy"]), k.name) for k in Complaint.__table__.columns}  # noqa: E731
    before = row()
    for bad in ("", "   ", "x" * 501):
        assert err(no_measure(c, sp, w["soy"], bad)) == (422, "VALIDATION_ERROR")
    assert err(c.post(f"/staff/complaints/{w['soy']}/no-measure", headers=sp, json={})) == (422, "VALIDATION_ERROR")
    assert err(no_measure(c, sp, 999999)) == (404, "COMPLAINT_NOT_FOUND")
    assert marks(session) == [] and len(ids(c, sp)) == 3

    r = no_measure(c, sp, w["soy"])
    assert r.status_code == 204 and r.content == b""
    [mark] = marks(session)
    staff_id = session.scalar(select(Staff.staff_id).where(Staff.email == "sp@san.vn"))
    assert (mark.entity_name, mark.entity_id, mark.actor_type, mark.staff_id, mark.reason) == ("COMPLAINT", str(w["soy"]), "STAFF", staff_id, REASON)
    assert row() == before
    assert ids(c, sp) == [w["whole"], w["floss"]] and card(c, sp)["todo_count"] == 2
    assert err(no_measure(c, sp, w["soy"], "Một lần nữa")) == (409, "COMPLAINT_NOT_WAITING") and len(marks(session)) == 1
    # Neither the buyer nor the shop reads why.
    for h, path in ((w["hb"], f"/buyers/me/complaints/{w['soy']}"), (w["h1"], f"/sellers/me/complaints/{w['soy']}")):
        r = c.get(path, headers=h)
        assert r.status_code == 200 and REASON not in r.text
    # It is no ban: a measure can still be proposed, and the complaint stays off the list.
    assert propose(c, sp, product_id=w["p1"], complaint_id=w["soy"]) and ids(c, sp) == [w["whole"], w["floss"]]
    # The longest and the shortest reason the API takes.
    assert no_measure(c, sp, w["whole"], "x" * 500).status_code == no_measure(c, sp, w["floss"], "x").status_code == 204
    assert waiting(c, sp)["total"] == 0 and card(c, sp)["items"] == []


def test_only_complaints_found_right_are_listed(w, session):
    """The same order again: open, sent on, answered as wrong, closed. None of them waits for a measure."""
    c, sp = w["c"], w["sp"]
    for name in ("whole", "floss", "soy"):
        assert no_measure(c, sp, w[name]).status_code == 204

    def refused(complaint_id: int, status: str) -> None:
        session.expire_all()
        assert session.get(Complaint, complaint_id).status == status
        assert waiting(c, sp)["total"] == 0
        assert err(no_measure(c, sp, complaint_id)) == (409, "COMPLAINT_NOT_WAITING")

    again = lambda: ok(complain(c, w["hb"], w["so"]), 201)["complaint_id"]  # noqa: E731
    wrong = again()
    refused(wrong, "OPEN")
    conclude(w, wrong, "Ảnh không khớp với hàng", verification="NOT_CONFIRMED")
    refused(wrong, "RESOLVED")
    closed = again()
    assert claim(c, sp, closed).status_code == 200
    assert act(c, sp, closed, "escalate").status_code == 200  # the endpoint stays, though the page offers it no more
    refused(closed, "ESCALATED")
    ok(act(c, sp, closed, "close"))
    refused(closed, "CLOSED")
    escalated = again()
    assert claim(c, sp, escalated).status_code == 200 and act(c, sp, escalated, "escalate").status_code == 200
    ok(act(c, sp, escalated, "resolve", verification="CONFIRMED", resolution="Đúng sau khi xem lại"))
    assert ids(c, sp) == [escalated] and len(marks(session)) == 3


def test_two_people_answering_the_same_complaint_leave_one_answer(w, session):
    support(w["c"], session, "sp2@san.vn")
    a, b = (session.scalar(select(Staff.staff_id).where(Staff.email == e)) for e in ("sp@san.vn", "sp2@san.vn"))
    session.commit()
    r = in_order(lambda s: measures.no_measure(s, a, w["soy"], REASON), lambda s: measures.no_measure(s, b, w["soy"], "Cửa hàng đã khắc phục"))
    assert r.waited and refusal(r.first) is None and refusal(r.second) == "COMPLAINT_NOT_WAITING"
    [mark] = marks(session)
    assert (mark.staff_id, mark.reason) == (a, REASON)


def test_no_measure_waits_for_a_proposal_on_its_way(w, session):
    from app.modules.measures import schemas
    a = session.scalar(select(Staff.staff_id).where(Staff.email == "sp@san.vn"))
    session.commit()
    body = schemas.ProposeIn(action="HIDE_PRODUCT", product_id=w["p1"], complaint_id=w["soy"], reason=WHY)
    r = in_order(lambda s: measures.propose(s, a, body), lambda s: measures.no_measure(s, a, w["soy"], REASON))
    assert r.waited and refusal(r.second) == "COMPLAINT_NOT_WAITING" and marks(session) == []
