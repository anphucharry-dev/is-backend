"""UC10 · work queues, operational reports and the audit log view (Decisions 2026-12-15 M7: #80).
Definitions: period = placed_at as Vietnam dates, both ends inclusive; pending-payment ONLINE orders are reported
separately and never counted as goods sold; on-time = DELIVERED at or before promised_at over shipments that have both
(the denominator is returned, the rate is null without data)."""

from datetime import timedelta

from sqlalchemy import select, update

from app.core import clock
from app.models import Document, Seller, Shipment, ShipmentEvent
from tests.factories import create_staff, login, register_seller
from tests.fulfilment_factories import cancel, placed, reject
from tests.order_factories import market
from tests.product_factories import product_reference, staff_headers
from tests.refund_factories import approved, callback, case
from tests.support_factories import act

ADMIN, MOD, SUP = "admin@san.vn", "mod@san.vn", "sp@san.vn"


def err(r) -> tuple[int, str]:
    return r.status_code, r.json()["error"]["code"]


def today_period() -> dict:
    d = clock.today().isoformat()
    return {"from": d, "to": d}


def overview(client, h, **params):
    return client.get("/staff/reports/overview", headers=h, params=params or today_period())


def sellers_report(client, h, **params):
    return client.get("/staff/reports/sellers", headers=h, params=params or today_period())


def queue(client, h, code: str) -> dict | None:
    r = client.get("/staff/work-queues", headers=h)
    assert r.status_code == 200, r.text
    return next((q for q in r.json()["queues"] if q["queue"] == code), None)


# --- work queues -----------------------------------------------------------------------------------------------------

def test_each_role_sees_only_the_queues_it_can_act_on(client, session):
    ref = product_reference(session)
    h = {k: staff_headers(client, e) for k, e in (("ad", ADMIN), ("mo", MOD), ("sp", SUP))}
    codes = {k: {q["queue"] for q in client.get("/staff/work-queues", headers=v).json()["queues"]} for k, v in h.items()}
    assert codes["mo"] == {"applications_pending", "documents_unchecked", "documents_expiring", "product_versions_pending", "sellers_temp_suspended",
                           "complaints_open", "refunds_to_decide"}
    assert codes["sp"] == {"complaints_open", "complaints_without_measure", "refunds_to_decide", "measures_to_decide", "payments_needs_check"}
    assert codes["ad"] == {"refunds_to_decide", "measures_to_decide", "payments_needs_check", "sellers_temp_suspended"}
    assert {q["permission"] for q in client.get("/staff/work-queues", headers=h["mo"]).json()["queues"]} >= {"SELLER_REVIEW", "DOCUMENT_CHECK"}
    create_staff(session, "none@san.vn", [])
    assert err(client.get("/staff/work-queues", headers=login(client, "staff", "none@san.vn"))) == (403, "PERMISSION_DENIED")
    assert ref


def test_the_moderator_queues_count_pending_rounds_unchecked_and_soon_expiring_documents(client, session):
    ref = product_reference(session)
    mo = staff_headers(client, MOD)
    assert queue(client, mo, "applications_pending") == {
        "queue": "applications_pending", "permission": "SELLER_REVIEW", "count": 0, "oldest_ids": [], "todo_count": 0, "items": []}
    sid = register_seller(client, ref).json()["seller_id"]
    assert (queue(client, mo, "applications_pending")["count"], queue(client, mo, "documents_unchecked")["count"]) == (1, 2)
    assert queue(client, mo, "documents_expiring")["count"] == 0  # nothing VALID yet
    session.execute(update(Document).where(Document.seller_id == sid).values(check_status="VALID"))
    session.commit()
    assert queue(client, mo, "documents_expiring")["count"] == 0  # the ATTP copy lasts a year
    attp = session.scalars(select(Document).where(Document.seller_id == sid, Document.doc_type_id == ref["dt_attp"])).one()
    attp.expiry_date = clock.today() + timedelta(days=29)
    session.commit()
    q = queue(client, mo, "documents_expiring")
    assert (q["count"], q["oldest_ids"]) == (1, [attp.document_id])
    attp.expiry_date = clock.today() + timedelta(days=31)
    session.commit()
    assert queue(client, mo, "documents_expiring")["count"] == 0


def test_the_support_and_administrator_queues_count_measures_and_temporarily_suspended_shops(client, session, fake_ocr):
    m = market(client, session, fake_ocr)
    sp, ad = staff_headers(client, SUP), staff_headers(client, ADMIN)
    assert queue(client, sp, "measures_to_decide")["count"] == 0
    mid = client.post("/staff/measures", headers=sp, json={"action": "HIDE_PRODUCT", "product_id": m["p1"], "reason": "Nghi ngờ"}).json()["measure_id"]
    q = queue(client, sp, "measures_to_decide")
    assert [i["target"] for i in q.pop("items")] == [{"kind": "measure", "id": mid}]
    assert q == {"queue": "measures_to_decide", "permission": "MEASURE_DECIDE", "count": 1, "oldest_ids": [mid], "todo_count": 1}
    assert queue(client, ad, "measures_to_decide")["count"] == 1
    assert queue(client, ad, "sellers_temp_suspended")["count"] == 0
    session.execute(update(Seller).where(Seller.seller_id == m["s1"]).values(selling_status="TEMP_SUSPENDED"))
    session.commit()
    q = queue(client, ad, "sellers_temp_suspended")
    assert [i["target"] for i in q.pop("items")] == [{"kind": "seller", "id": m["s1"]}]
    assert q == {"queue": "sellers_temp_suspended", "permission": "SELLER_RESTORE", "count": 1, "oldest_ids": [m["s1"]], "todo_count": 1}


# --- overview report ---------------------------------------------------------------------------------------------------

def test_reports_need_report_view(client, session):
    product_reference(session)
    for who in (MOD, SUP):
        h = staff_headers(client, who)
        assert [err(overview(client, h)), err(sellers_report(client, h)), err(client.get("/staff/audit-log", headers=h))] == [(403, "PERMISSION_DENIED")] * 3


def test_the_overview_counts_orders_and_goods_sold_in_the_period(client, session, fake_ocr):
    p = placed(client, session, fake_ocr)  # COD: shop 1 2 x 30000, shop 2 1 x 45000
    ad = staff_headers(client, ADMIN)
    body = overview(client, ad).json()
    assert body["period"] == today_period()
    assert body["orders"] == {"placed": 1, "goods_value": 105000, "cancelled_shop_orders": 0}
    assert body["pending_payment"] == {"orders": 0, "value": 0}
    assert reject(client, p["h2"], p["so2"]).status_code == 200  # shop 2 refuses its part
    body = overview(client, ad).json()
    assert body["orders"] == {"placed": 1, "goods_value": 60000, "cancelled_shop_orders": 1}


def test_an_unpaid_online_order_is_pending_payment_not_goods_sold_until_it_is_paid(client, session, fake_ocr):
    p = placed(client, session, fake_ocr, method="ONLINE")
    ad = staff_headers(client, ADMIN)
    body = overview(client, ad).json()
    assert body["orders"]["placed"] == 1 and body["orders"]["goods_value"] == 0
    assert body["pending_payment"] == {"orders": 1, "value": 105000}
    txn = client.post(f"/buyers/me/orders/{p['order']['order_id']}/payments", headers=p["hb"]).json()
    assert callback(client, txn["request_ref"], txn["amount"]).status_code == 200
    body = overview(client, ad).json()
    assert body["orders"]["goods_value"] == 105000 and body["pending_payment"] == {"orders": 0, "value": 0}


def test_the_period_limits_what_is_counted_and_must_be_valid(client, session, fake_ocr):
    placed(client, session, fake_ocr)
    ad = staff_headers(client, ADMIN)
    tomorrow = (clock.today() + timedelta(days=1)).isoformat()
    yesterday = (clock.today() - timedelta(days=1)).isoformat()
    assert overview(client, ad, **{"from": tomorrow, "to": tomorrow}).json()["orders"]["placed"] == 0
    assert overview(client, ad, **{"from": yesterday, "to": tomorrow}).json()["orders"]["placed"] == 1  # both ends inclusive
    assert err(overview(client, ad, **{"from": tomorrow, "to": yesterday})) == (422, "INVALID_PERIOD")
    assert err(overview(client, ad, **{"from": "2026-01-01"})) == (422, "VALIDATION_ERROR")
    assert err(overview(client, ad, **{"from": "2020-01-01", "to": "2026-12-31"})) == (422, "INVALID_PERIOD")  # more than a year


def test_refunds_are_summed_by_status(demo_client, session, fake_ocr):
    c = approved(demo_client, session, fake_ocr, amount=40000)
    rows = overview(demo_client, staff_headers(demo_client, ADMIN)).json()["refunds"]
    assert [r["status"] for r in rows] == ["UNDER_REVIEW", "ESCALATED", "APPROVED", "REJECTED", "COMPLETED", "FAILED"]
    assert {r["status"]: (r["count"], r["amount"]) for r in rows}["APPROVED"] == (1, 40000)
    assert sum(r["count"] for r in rows) == 1 and c["refund_id"]


# --- per-shop report ---------------------------------------------------------------------------------------------------

def shop_row(client, h, seller_id: int, **params) -> dict:
    r = sellers_report(client, h, **params)
    assert r.status_code == 200, r.text
    return next(x for x in r.json() if x["seller_id"] == seller_id)


def test_on_time_delivery_and_verified_complaints_per_shop_with_the_denominator(demo_client, session, fake_ocr):
    c = case(demo_client, session, fake_ocr, q2=1)  # shop 1 DELIVERED with a promised_at; shop 2 still PLACED, no shipment
    assert act(demo_client, c["sp"], c["cid"], "resolve").status_code == 200  # CONFIRMED
    ad = staff_headers(demo_client, ADMIN)
    one, two = shop_row(demo_client, ad, c["s1"]), shop_row(demo_client, ad, c["s2"])
    assert (one["shop_orders"], one["delivered_with_promise"], one["delivered_on_time"], one["on_time_rate"]) == (1, 1, 1, 1.0)
    assert one["verified_complaints"] == 1 and one["shop_name"] == "Chay An"
    assert (two["shop_orders"], two["delivered_with_promise"], two["delivered_on_time"], two["on_time_rate"]) == (1, 0, 0, None)
    assert two["verified_complaints"] == 0


def test_a_late_delivery_counts_against_the_shop_and_a_complaint_not_confirmed_does_not_count(demo_client, session, fake_ocr):
    c = case(demo_client, session, fake_ocr, q2=1)
    assert act(demo_client, c["sp"], c["cid"], "resolve", verification="NOT_CONFIRMED", resolution="Không đủ căn cứ").status_code == 200
    delivered_at = session.scalar(select(ShipmentEvent.event_time).where(ShipmentEvent.shipment_id == c["shipment_id"],
                                                                         ShipmentEvent.milestone == "DELIVERED"))
    session.execute(update(Shipment).where(Shipment.shipment_id == c["shipment_id"]).values(promised_at=delivered_at - timedelta(hours=1)))
    session.commit()
    row = shop_row(demo_client, staff_headers(demo_client, ADMIN), c["s1"])
    assert (row["delivered_with_promise"], row["delivered_on_time"], row["on_time_rate"]) == (1, 0, 0.0)
    assert row["verified_complaints"] == 0


def test_seller_caused_cancellations_count_rejections_but_not_buyer_cancellations(client, session, fake_ocr):
    p = placed(client, session, fake_ocr)
    assert reject(client, p["h2"], p["so2"]).status_code == 200
    assert cancel(client, p["hb"], p["so1"]).status_code == 200  # the buyer cancels shop 1's part: not the seller's fault
    ad = staff_headers(client, ADMIN)
    one, two = shop_row(client, ad, p["s1"]), shop_row(client, ad, p["s2"])
    assert (one["seller_cancellations"], one["seller_cancellation_rate"]) == (0, 0.0)
    assert (two["seller_cancellations"], two["seller_cancellation_rate"]) == (1, 1.0)
    outside = sellers_report(client, ad, **{"from": (clock.today() + timedelta(days=1)).isoformat(),
                                            "to": (clock.today() + timedelta(days=2)).isoformat()}).json()
    assert {(x["shop_orders"], x["seller_cancellation_rate"]) for x in outside} == {(0, None)}


# --- audit log ---------------------------------------------------------------------------------------------------------

def audit(client, h, **params):
    return client.get("/staff/audit-log", headers=h, params=params)


def test_the_audit_log_is_a_read_only_filtered_view_newest_first(client, session, fake_ocr):
    m = market(client, session, fake_ocr)
    ad, sp = staff_headers(client, ADMIN), staff_headers(client, SUP)
    mid = client.post("/staff/measures", headers=sp, json={"action": "HIDE_PRODUCT", "product_id": m["p1"], "reason": "Nghi ngờ"}).json()["measure_id"]
    page = audit(client, ad, entity_name="MEASURE", entity_id=str(mid)).json()
    assert page["total"] == 1 and (page["page"], page["page_size"]) == (1, 50)
    row = page["items"][0]
    assert (row["action"], row["actor_type"]) == ("PROPOSE", "STAFF")
    assert row["logged_at"].endswith("+07:00") and row["staff_id"] is not None
    assert client.post(f"/staff/measures/{mid}/reject", headers=ad, json={"reason": "Chưa đủ căn cứ"}).status_code == 200
    items = audit(client, ad, entity_name="MEASURE").json()["items"]
    assert [i["action"] for i in items] == ["REJECT", "PROPOSE"]  # newest first
    assert audit(client, ad, entity_name="MEASURE", action="REJECT").json()["total"] == 1
    assert audit(client, ad, staff_id=row["staff_id"]).json()["total"] >= 1
    paged = audit(client, ad, page=2, page_size=1).json()
    assert paged["page"] == 2 and len(paged["items"]) == 1 and paged["total"] >= 2
    future = (clock.today() + timedelta(days=1)).isoformat()
    assert audit(client, ad, **{"from": future}).json()["total"] == 0
    assert err(audit(client, ad, page_size=1000)) == (422, "VALIDATION_ERROR")
    paths = client.get("/openapi.json").json()["paths"]["/staff/audit-log"]
    assert list(paths) == ["get"]  # nothing can write it through the API
