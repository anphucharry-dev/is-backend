"""Packages 0 and 1 of the staff area (docs/qa/ADMIN_PLAN.md): who am I, badges, work to do, and the report per day.

Written from UC10 and the frozen contract, not from the code."""

from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import update

from app.models import Document, Seller
from tests.factories import create_staff, login, register_seller
from tests.fulfilment_factories import cancel, placed, reject
from tests.integration.test_finance import Shop
from tests.order_factories import market
from tests.product_factories import product_reference, staff_headers, submitted_version, upload_product_doc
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
)
from tests.support_factories import claim, complain, support

ME, BADGES, QUEUES = "/staff/me", "/staff/badges", "/staff/work-queues"
OVERVIEW, DAILY = "/staff/reports/overview", "/staff/reports/daily"
NEW_BADGES = ("sellers", "measures", "refunds", "payments")
STATUSES = ["UNDER_REVIEW", "ESCALATED", "APPROVED", "REJECTED", "COMPLETED", "FAILED"]


def err(r) -> tuple[int, str]:
    return r.status_code, r.json()["error"]["code"]


def ok(r):
    assert r.status_code == 200, r.text
    return r.json()


def queues(client, h) -> dict[str, dict]:
    return {q["queue"]: q for q in ok(client.get(QUEUES, headers=h))["queues"]}


def badges(client, h) -> dict:
    return ok(client.get(BADGES, headers=h))


# --- /staff/me ---------------------------------------------------------------------------------------------------------

def test_me_tells_the_refund_limit_and_demo_mode(client, session):
    product_reference(session)
    create_staff(session, "two@san.vn", ["Moderator", "Support"])
    create_staff(session, "boss@san.vn", ["Support", "Administrator"])
    set_support_limit(session, 1000)
    me = lambda h: ok(client.get(ME, headers=h))  # noqa: E731
    limits = {e: me(staff_headers(client, e))["refund_limit"] for e in ("mod@san.vn", "sp@san.vn", "admin@san.vn", "two@san.vn", "boss@san.vn")}
    # The highest limit of the person's roles counts, and a role without a limit wins over any amount.
    assert limits == {"mod@san.vn": 500000, "sp@san.vn": 1000, "admin@san.vn": None, "two@san.vn": 500000, "boss@san.vn": None}
    plain = me(nobody(client, session))
    assert (plain["refund_limit"], plain["permissions"], plain["demo_mode"]) == (None, [], False)
    body = me(staff_headers(client, "mod@san.vn"))
    assert {"staff_id", "full_name", "email", "roles", "permissions"} <= set(body) and body["roles"] == ["Moderator"]
    assert err(client.get(ME)) == (401, "NOT_AUTHENTICATED")


def test_me_says_when_the_site_runs_in_demo_mode(demo_client, session):
    product_reference(session)
    assert ok(demo_client.get(ME, headers=staff_headers(demo_client)))["demo_mode"] is True


# --- badges and work queues: what this person can act on now -------------------------------------------------------------

def test_an_escalated_refund_and_an_escalated_measure_wait_only_for_the_administrator(demo_client, session, fake_ocr):
    c = case(demo_client, session, fake_ocr, q2=1)
    people = {"sp": c["sp"], "mo": moderator(demo_client, session), "ad": admin(demo_client, session)}
    b = lambda name: {k: badges(demo_client, h)[name] for k, h in people.items()}  # noqa: E731

    def q(name):
        found = {k: queues(demo_client, h).get(name) for k, h in people.items()}
        return {k: None if v is None else (v["count"], v["todo_count"], len(v["items"])) for k, v in found.items()}

    assert b("refunds") == {"sp": 0, "mo": 0, "ad": 0} and b("measures") == {"sp": 0, "mo": None, "ad": 0}
    set_support_limit(session, 1000)
    rid = open_refund(demo_client, c["sp"], c["cid"], 20000).json()["refund_id"]
    assert b("refunds") == {"sp": 1, "mo": 1, "ad": 1}  # everybody may take it up, Support's approval sends it on
    assert q("refunds_to_decide") == {"sp": (1, 1, 1), "mo": (1, 1, 1), "ad": (1, 1, 1)}
    assert decide(demo_client, c["sp"], rid, "approve").json()["status"] == "ESCALATED"
    assert b("refunds") == {"sp": 0, "mo": 0, "ad": 1}
    assert q("refunds_to_decide") == {"sp": (1, 0, 0), "mo": (1, 0, 0), "ad": (1, 1, 1)}  # count keeps its old meaning
    assert queues(demo_client, people["mo"])["refunds_to_decide"]["oldest_ids"] == [rid]
    [item] = queues(demo_client, people["ad"])["refunds_to_decide"]["items"]
    assert item["status"] == "ESCALATED"
    assert item["id"] == rid and (item["target"]["kind"], item["target"]["id"]) in (("refund", rid), ("complaint", c["cid"]))

    mid = demo_client.post("/staff/measures", headers=c["sp"],
                           json={"action": "HIDE_PRODUCT", "product_id": c["p1"], "reason": "Nghi ngờ nhãn sai"}).json()["measure_id"]
    assert b("measures") == {"sp": 1, "mo": None, "ad": 1}
    assert demo_client.post(f"/staff/measures/{mid}/apply", headers=c["sp"]).json()["status"] == "ESCALATED"
    assert b("measures") == {"sp": 0, "mo": None, "ad": 1}
    assert q("measures_to_decide") == {"sp": (1, 0, 0), "mo": None, "ad": (1, 1, 1)}
    [item] = queues(demo_client, people["ad"])["measures_to_decide"]["items"]
    assert item["status"] == "ESCALATED"
    assert item["id"] == mid and item["target"] == {"kind": "measure", "id": mid}
    assert "Nước tương" in item["title"] + (item["detail"] or "")  # the card names the product, not a number
    # The buyer is never named on a card.
    for h in people.values():
        text = demo_client.get(QUEUES, headers=h).text
        assert "Nguyễn An" not in text and "an@example.com" not in text and "0901234567" not in text


def test_a_failed_payout_counts_for_those_who_may_send_it_again(demo_client, session, fake_ocr):
    a = approved(demo_client, session, fake_ocr, amount=20000)
    ad, mo = admin(demo_client, session), moderator(demo_client, session)
    assert [badges(demo_client, h)["refunds"] for h in (a["sp"], mo, ad)] == [0, 0, 0]  # the money is moving, nobody acts
    assert refund_result(demo_client, a["sp"], a["txn"]["txn_id"], "FAILED").status_code == 200
    assert [badges(demo_client, h)["refunds"] for h in (a["sp"], mo, ad)] == [1, 1, 1]
    set_support_limit(session, 1000)
    assert [badges(demo_client, h)["refunds"] for h in (a["sp"], mo, ad)] == [0, 1, 1]  # above Support's limit now
    # A failed payout is in todo_count only: `count` still means UNDER_REVIEW and ESCALATED.
    q = [queues(demo_client, h)["refunds_to_decide"] for h in (a["sp"], mo, ad)]
    assert [(x["count"], x["todo_count"], [i["id"] for i in x["items"]]) for x in q] == [
        (0, 0, []), (0, 1, [a["refund_id"]]), (0, 1, [a["refund_id"]])]
    # The card says which tab of Hoàn tiền & đối soát holds it: "Chuyển lỗi", not "Cần quyết định".
    assert [x["items"][0]["status"] for x in q[1:]] == ["FAILED", "FAILED"]


def test_a_payment_that_needs_a_check(demo_client, session, fake_ocr):
    p = placed(demo_client, session, fake_ocr, method="ONLINE")
    sp, ad, mo = support(demo_client, session), admin(demo_client, session), moderator(demo_client, session)
    assert (badges(demo_client, sp)["payments"], badges(demo_client, ad)["payments"], badges(demo_client, mo)["payments"]) == (0, 0, None)
    txn = demo_client.post(f"/buyers/me/orders/{p['order']['order_id']}/payments", headers=p["hb"]).json()
    callback(demo_client, txn["request_ref"], txn["amount"] - 1)
    assert (badges(demo_client, sp)["payments"], badges(demo_client, ad)["payments"], badges(demo_client, mo)["payments"]) == (1, 1, None)
    q = queues(demo_client, sp)["payments_needs_check"]
    assert (q["count"], q["todo_count"], q["oldest_ids"]) == (1, 1, [txn["txn_id"]])
    assert q["items"][0]["status"] == "NEEDS_CHECK"
    assert q["items"][0]["id"] == txn["txn_id"] and q["items"][0]["target"] == {"kind": "payment", "id": txn["txn_id"]}


def test_a_suspended_shop_counts_once_its_papers_are_complete(client, session, fake_ocr):
    m = market(client, session, fake_ocr)
    mo, ad, sp = staff_headers(client), staff_headers(client, "admin@san.vn"), staff_headers(client, "sp@san.vn")
    session.execute(update(Seller).where(Seller.seller_id == m["s2"]).values(selling_status="TEMP_SUSPENDED"))
    attp = (Document.seller_id == m["s2"]) & (Document.doc_type_id == m["ref"]["dt_attp"])
    session.execute(update(Document).where(attp).values(check_status="EXPIRED"))
    session.commit()
    assert [badges(client, h)["sellers"] for h in (mo, ad, sp)] == [0, 0, None]
    q = queues(client, mo)["sellers_temp_suspended"]
    assert (q["count"], q["todo_count"], q["items"], q["oldest_ids"]) == (1, 0, [], [m["s2"]])  # nothing to do before the paper comes
    session.execute(update(Document).where(attp).values(check_status="VALID"))
    session.commit()
    assert [badges(client, h)["sellers"] for h in (mo, ad, sp)] == [1, 1, None]
    q = queues(client, mo)["sellers_temp_suspended"]
    assert q["todo_count"] == 1 and q["items"][0]["target"] == {"kind": "seller", "id": m["s2"]} and "Bếp Xanh" in q["items"][0]["title"]
    # A permanent suspension is the Administrator's own decision, not a task that waits.
    session.execute(update(Seller).where(Seller.seller_id == m["s2"]).values(selling_status="SUSPENDED"))
    session.commit()
    assert [badges(client, h)["sellers"] for h in (mo, ad, sp)] == [0, 0, None]


def test_the_cards_open_the_exact_case_oldest_first_and_at_most_ten(client, session, fake_ocr):
    m = market(client, session, fake_ocr)
    ref, mo = m["ref"], staff_headers(client)
    product_id, version_id = submitted_version(client, m["h1"], ref, fake_ocr, product_name="Chà bông nấm")
    q = queues(client, mo)["product_versions_pending"]
    assert (q["count"], q["todo_count"]) == (1, 1) and product_id
    [item] = q["items"]
    assert set(item) >= {"id", "title", "detail", "since", "target"}
    assert item["id"] == version_id and item["target"] == {"kind": "version", "id": version_id} and "Chà bông nấm" in item["title"]
    assert "Chay An" in item["title"] + (item["detail"] or "")

    # A shop's paper opens the shop's newest application; a paper nobody attached yet opens the shop's page or application too.
    first = register_seller(client, ref, email="s00@example.com", shop_name="Quán Số 00", tax_code="0400000000").json()
    q = queues(client, mo)
    papers = [i for i in q["documents_unchecked"]["items"] if "Quán Số 00" in i["title"] + (i["detail"] or "")]
    assert len(papers) == 2 and {(i["target"]["kind"], i["target"]["id"]) for i in papers} == {("application", first["application_id"])}
    r = upload_product_doc(client, m["h1"], ref["dt_test_report"], date.today() + timedelta(days=90))
    assert r.status_code == 201, r.text
    loose = next(i for i in queues(client, mo)["documents_unchecked"]["items"] if i["id"] == r.json()["document_id"])
    assert loose["target"]["kind"] in ("version", "application")

    for n in range(1, 11):
        assert register_seller(client, ref, email=f"s{n:02}@example.com", shop_name=f"Quán Số {n:02}", tax_code=f"04000000{n:02}").status_code == 201
    q = queues(client, mo)["applications_pending"]
    assert (q["count"], q["todo_count"], len(q["items"])) == (11, 11, 10) == (badges(client, mo)["applications"], 11, 10)
    assert "Quán Số 00" in q["items"][0]["title"] and [i["id"] for i in q["items"]] == q["oldest_ids"]
    assert q["items"][0]["target"] == {"kind": "application", "id": first["application_id"]} and q["items"][0]["status"] == "PENDING"
    since = [datetime.fromisoformat(i["since"]) for i in q["items"]]
    assert since == sorted(since)


def test_an_unclaimed_complaint_is_work_until_it_is_the_shops_turn(demo_client, session, fake_ocr):
    c = case(demo_client, session, fake_ocr)  # claimed by Support
    mo = moderator(demo_client, session)
    q = {k: queues(demo_client, h)["complaints_open"] for k, h in (("sp", c["sp"]), ("mo", mo))}
    assert {k: (v["count"], v["todo_count"]) for k, v in q.items()} == {"sp": (1, 1), "mo": (1, 0)}
    assert q["mo"]["items"] == [] and q["sp"]["items"][0]["target"] == {"kind": "complaint", "id": c["cid"]}
    assert demo_client.post(f"/staff/complaints/{c['cid']}/ask-seller", headers=c["sp"], json={"note": "Nhờ shop giải trình"}).status_code == 200
    waiting = queues(demo_client, c["sp"])["complaints_open"]
    assert (waiting["count"], waiting["todo_count"], waiting["items"]) == (1, 0, [])


def test_badges_and_queues_without_a_permission_or_a_login(client, session):
    product_reference(session)
    h = nobody(client, session)
    assert [badges(client, h)[k] for k in NEW_BADGES] == [None] * 4
    assert err(client.get(QUEUES, headers=h)) == (403, "PERMISSION_DENIED")
    assert err(client.get(BADGES)) == err(client.get(QUEUES)) == (401, "NOT_AUTHENTICATED")
    empty = queues(client, staff_headers(client))
    assert empty and all((q["count"], q["todo_count"], q["items"], q["oldest_ids"]) == (0, 0, [], []) for q in empty.values())


# --- the report per day --------------------------------------------------------------------------------------------------

def period(a, b) -> dict:
    return {"from": str(a), "to": str(b)}


def both(client, h, a, b) -> tuple[list[dict], dict]:
    """The days and the overview of one period, after checking that every column adds up."""
    daily, total = ok(client.get(DAILY, headers=h, params=period(a, b))), ok(client.get(OVERVIEW, headers=h, params=period(a, b)))
    days = daily["days"]
    assert daily["period"] == total["period"] == period(a, b)
    assert [d["date"] for d in days] == [str(a + timedelta(days=i)) for i in range((b - a).days + 1)]
    column = lambda k: sum(d[k] for d in days)  # noqa: E731
    assert {"placed": column("placed"), "goods_value": column("goods_value"), "cancelled_shop_orders": column("cancelled_shop_orders")} == total["orders"]
    assert {"orders": column("pending_orders"), "value": column("pending_value")} == total["pending_payment"]
    for s in total["refunds"]:
        rows = [r for d in days for r in d["refunds"] if r["status"] == s["status"]]
        assert (sum(r["count"] for r in rows), sum(r["amount"] for r in rows)) == (s["count"], s["amount"]), s["status"]
    return days, total


@pytest.fixture
def shop(demo_client, session, fake_ocr, fixed_clock):
    return Shop(demo_client, session, fake_ocr, fixed_clock)


def test_the_days_add_up_to_the_overview(shop, session):
    """
    order | placed             | goods                                   | counted as
    0     | day -1, 23:59:59   | 30.000                                  | outside
    A     | day 0, 00:00:00    | 60.000, delivered, 15.000 refunded      | goods on day 0; the refund on day 2, when it was opened
    B     | day 0, 23:59:59    | shop 1 30.000, shop 2 45.000 refused    | goods 30.000, one cancelled shop order
    C     | day 1, 00:00:00    | ONLINE, unpaid, 30.000 + 45.000         | one pending order, 75.000
    D     | day 1, 12:00       | ONLINE, paid, 50.000                    | goods
    E     | day 1, 12:30       | ONLINE, unpaid, cancelled by the buyer  | cancelled, neither goods nor pending
    F     | day 2, 12:00       | ONLINE, paid, refused on day 4, 00:00   | cancelled on day 2, refund on day 4
          | day 3              | nothing                                 | a row of zeros
    G     | day 5, 00:00:00    | 30.000                                  | outside
    """
    c, m, p1, p2, p3 = shop.c, shop.m, shop.m["p1"], shop.m["p2"], shop.p3
    hb = m["hb"]

    def pay(order):
        txn = c.post(f"/buyers/me/orders/{order['order_id']}/payments", headers=hb).json()
        assert callback(c, txn["request_ref"], txn["amount"]).status_code == 200

    shop.at(-1, 23, 59, 59)
    shop.order({p1: 1})
    shop.at(0, 0)
    a = shop.order({p1: 2})
    shop.deliver(shop.ship(shop.so(a)))
    shop.at(0, 23, 59, 59)
    b = shop.order({p1: 1, p2: 1})
    assert reject(c, m["h2"], next(s["shop_order_id"] for s in b["shop_orders"] if s["seller_id"] == m["s2"])).status_code == 200
    shop.at(1, 0)
    shop.order({p1: 1, p2: 1}, "ONLINE")
    shop.at(1, 12)
    pay(shop.order({p3: 1}, "ONLINE"))
    shop.at(1, 12, 30)
    assert cancel(c, hb, shop.so(shop.order({p1: 1}, "ONLINE"))).status_code == 200
    shop.at(2, 10)
    cid = complain(c, hb, shop.so(a)).json()["complaint_id"]
    sp = support(c, session)
    assert claim(c, sp, cid).status_code == 200
    refund = open_refund(c, sp, cid, 15000).json()["refund_id"]
    txn = decide(c, sp, refund, "approve").json()["payments"][0]["txn_id"]
    shop.at(2, 12)
    f = shop.order({p3: 1}, "ONLINE")
    pay(f)
    shop.at(4, 0)
    assert refund_result(c, sp, txn).status_code == 200
    assert reject(c, m["h1"], shop.so(f)).status_code == 200
    shop.at(5, 0)
    shop.order({p1: 1})

    ad = admin(c, session)
    days, total = both(c, ad, shop.day, shop.day + timedelta(days=4))
    assert [(d["placed"], d["goods_value"], d["cancelled_shop_orders"], d["pending_orders"], d["pending_value"]) for d in days] == [
        (2, 90000, 1, 0, 0), (3, 50000, 1, 1, 75000), (1, 0, 1, 0, 0), (0, 0, 0, 0, 0), (0, 0, 0, 0, 0)]
    money = [{r["status"]: (r["count"], r["amount"]) for r in d["refunds"] if r["count"]} for d in days]
    paid_f = f["grand_total"]  # everything the buyer paid for F: 50.000 and the delivery fee
    assert paid_f > 50000
    assert money == [{}, {}, {"COMPLETED": (1, 15000)}, {}, {"UNDER_REVIEW": (1, paid_f)}]
    # The overview against the same figures worked out by hand: equal to the days is not enough, both could be wrong alike.
    assert total["orders"] == {"placed": 6, "goods_value": 140000, "cancelled_shop_orders": 3}
    assert total["pending_payment"] == {"orders": 1, "value": 75000}
    assert {r["status"]: (r["count"], r["amount"]) for r in total["refunds"]} == {
        **dict.fromkeys(STATUSES, (0, 0)), "COMPLETED": (1, 15000), "UNDER_REVIEW": (1, paid_f)}

    # Each side of midnight on its own: one day equals the same day inside the longer period.
    for i, day in enumerate(days):
        assert both(c, ad, shop.day + timedelta(days=i), shop.day + timedelta(days=i))[0] == [day]
    wide, wide_total = both(c, ad, shop.day - timedelta(days=1), shop.day + timedelta(days=5))
    assert wide_total["orders"] == {"placed": 8, "goods_value": 200000, "cancelled_shop_orders": 3}
    second = ok(c.get(OVERVIEW, headers=ad, params=period(shop.day + timedelta(days=1), shop.day + timedelta(days=1))))
    assert second["orders"] == {"placed": 3, "goods_value": 50000, "cancelled_shop_orders": 1}
    assert second["pending_payment"] == {"orders": 1, "value": 75000} and not any(r["count"] for r in second["refunds"])
    assert [d["placed"] for d in wide] == [1, 2, 3, 1, 0, 0, 1] and wide[1:6] == days


def test_an_empty_period_has_one_row_of_zeros_per_day(client, session):
    product_reference(session)
    ad = staff_headers(client, "admin@san.vn")
    days, _ = both(client, ad, date(2025, 2, 27), date(2025, 3, 2))
    for d in days:
        assert [d[k] for k in ("placed", "goods_value", "cancelled_shop_orders", "pending_orders", "pending_value")] == [0] * 5
        assert all((r["count"], r["amount"]) == (0, 0) for r in d["refunds"]) and {r["status"] for r in d["refunds"]} <= set(STATUSES)
    assert len(both(client, ad, date(2024, 1, 1), date(2024, 12, 31))[0]) == 366  # a leap year is the longest period


def test_who_may_read_the_days_and_which_periods(client, session):
    ref = product_reference(session)
    good = period("2026-12-01", "2026-12-07")
    assert err(client.get(DAILY, params=good)) == (401, "NOT_AUTHENTICATED")
    for who in ("mod@san.vn", "sp@san.vn"):
        assert err(client.get(DAILY, headers=staff_headers(client, who), params=good)) == (403, "PERMISSION_DENIED")
    ad = staff_headers(client, "admin@san.vn")
    for a, b in (("2026-12-07", "2026-12-01"), ("2024-01-01", "2025-01-01")):  # backwards; 367 days
        assert err(client.get(DAILY, headers=ad, params=period(a, b))) == (422, "INVALID_PERIOD")
    for bad in ({}, {"from": "2026-12-01"}, {"to": "2026-12-01"}, {"from": "hom-qua", "to": "2026-12-01"}, {"from": "2026-02-30", "to": "2026-03-01"}):
        assert err(client.get(DAILY, headers=ad, params=bad)) == (422, "VALIDATION_ERROR")
    assert register_seller(client, ref).status_code == 201
    assert err(client.get(DAILY, headers=login(client, "seller", "shop@example.com"), params=good)) == (403, "WRONG_ACCOUNT_KIND")


def test_the_ends_of_the_calendar_are_a_refusal_and_not_a_crash(client, session):
    """Half a typed year (0002) or a slip of the finger (9999) reaches the server as a date."""
    ref = product_reference(session)
    ad = staff_headers(client, "admin@san.vn")
    assert register_seller(client, ref).status_code == 201
    shop = login(client, "seller", "shop@example.com")
    pages = [(OVERVIEW, ad), (DAILY, ad), ("/staff/reports/sellers", ad), ("/sellers/me/finance", shop)]
    for period in (("9999-12-01", "9999-12-31"), ("9999-12-31", "9999-12-31"), ("0001-01-01", "0001-01-07"), ("0002-12-01", "0002-12-24"), ("0002-12-24", "2026-12-24")):
        for url, h in pages:
            assert err(client.get(url, headers=h, params={"from": period[0], "to": period[1]})) == (422, "INVALID_PERIOD"), (url, period)
        for url in ("/staff/audit-log/view", "/staff/audit-log"):  # a list has no such limits
            r = client.get(url, headers=ad, params={"from": period[0], "to": period[1]})
            assert r.status_code == 200, (url, period, r.text)
    total = ok(client.get("/staff/audit-log/view", headers=ad))["total"]
    assert total > 0
    assert ok(client.get("/staff/audit-log/view", headers=ad, params={"from": "0001-01-01", "to": "9999-12-31"}))["total"] == total
    assert ok(client.get("/staff/audit-log/view", headers=ad, params={"to": "0001-01-01"}))["total"] == 0
