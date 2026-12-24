"""The shop's financial report against figures worked out by hand (Decisions 2026-12-24)."""

from datetime import datetime, time, timedelta

import pytest

from tests.fulfilment_factories import accept, cancel, demo_event, reject, seller_event, waybill
from tests.order_factories import market, on_sale, place, put_item
from tests.product_factories import staff_headers
from tests.refund_factories import admin, callback, decide, open_refund, refund_result, support
from tests.support_factories import claim, complain

URL = "/sellers/me/finance"


def report(client, h, start, end) -> dict:
    r = client.get(URL, headers=h, params={"from": str(start), "to": str(end)})
    assert r.status_code == 200, r.text
    return r.json()


class Shop:
    """Two shops, two products of shop 1, one buyer; every step happens at the time given."""

    def __init__(self, client, session, ocr, clock):
        self.c, self.clock, self.session = client, clock, session
        self.m = market(client, session, ocr)
        self.p3 = on_sale(client, self.m["h1"], self.m["ref"], ocr, price=50000, product_name="Chà bông nấm", barcode="8930000000019")
        self.day = clock.value.date() + timedelta(days=10)

    def at(self, days: int, hour: int, minute: int = 0, second: int = 0):
        self.clock.value = datetime.combine(self.day + timedelta(days=days), time(hour, minute, second))

    def order(self, items: dict[int, int], method: str = "COD", **body) -> dict:
        for product_id, quantity in items.items():
            assert put_item(self.c, self.m["hb"], product_id, quantity).status_code == 200
        q = self.c.post("/buyers/me/quotes", headers=self.m["hb"], json={"address_id": self.m["address_id"], **body})
        assert q.status_code == 200 and q.json()["ready"], q.text
        if body:
            r = self.c.post("/buyers/me/orders", headers=self.m["hb"], json={
                "address_id": self.m["address_id"], "payment_method": method, "request_key": f"fin-{self.clock.value:%d%H%M%S}", **body})
        else:
            r = place(self.c, self.m["hb"], self.m["address_id"], method)
        assert r.status_code == 201, r.text
        return r.json()

    def so(self, order: dict) -> int:
        return next(s["shop_order_id"] for s in order["shop_orders"] if s["seller_id"] == self.m["s1"])

    def ship(self, shop_order_id: int) -> int:
        assert accept(self.c, self.m["h1"], shop_order_id).status_code == 200
        shipment_id = waybill(self.c, self.m["h1"], shop_order_id).json()["shipment_id"]
        assert seller_event(self.c, self.m["h1"], shipment_id).status_code == 200
        return shipment_id

    def deliver(self, shipment_id: int) -> None:
        assert demo_event(self.c, self.m["h1"], shipment_id, "DELIVERED").status_code == 200


@pytest.fixture
def shop(demo_client, session, fake_ocr, fixed_clock):
    return Shop(demo_client, session, fake_ocr, fixed_clock)


def test_totals_equal_the_figures_worked_out_by_hand(shop, session):
    """
    order | placed     | delivered           | goods                    |
    A     | day 0      | day 0, 23:59:59     | 2 x 30.000 = 60.000      | 15.000 refunded on day 2
    B     | day 0      | day 1, 00:00:00     | 30.000 + 50.000 = 80.000 |
    C     | day 1      | never (cancelled)   | 30.000                   |
    D     | day 1      | not yet (accepted)  | 3 x 30.000 = 90.000      |
    """
    c, m, p1, p3 = shop.c, shop.m, shop.m["p1"], shop.p3
    shop.at(0, 9)
    a = shop.ship(shop.so(shop.order({p1: 2})))
    b = shop.ship(shop.so(shop.order({p1: 1, p3: 1})))
    shop.at(0, 23, 59, 59)
    shop.deliver(a)
    shop.at(1, 0)
    shop.deliver(b)
    shop.at(1, 10)
    assert cancel(c, m["hb"], shop.so(shop.order({p1: 1}))).status_code == 200
    assert accept(c, m["h1"], shop.so(shop.order({p1: 3}))).status_code == 200
    so_a = c.get("/buyers/me/orders", headers=m["hb"]).json()[-1]["shop_orders"][0]["shop_order_id"]
    cid = complain(c, m["hb"], so_a).json()["complaint_id"]
    sp = support(c, session)
    claim(c, sp, cid)
    refund = open_refund(c, sp, cid, 15000).json()["refund_id"]
    txn = decide(c, sp, refund, "approve").json()["payments"][0]["txn_id"]
    assert report(c, m["h1"], shop.day, shop.day + timedelta(days=2))["current"]["refunds"] == 0  # approved is not paid back yet
    shop.at(2, 8)
    assert refund_result(c, admin(c, session), txn).status_code == 200

    body = report(c, m["h1"], shop.day, shop.day + timedelta(days=2))
    assert body["current"] == {
        "gross_sales": 140000, "refunds": 15000, "net_revenue": 125000, "orders_delivered": 2, "items_sold": 4,
        "average_order_value": 70000, "orders_placed": 4, "orders_cancelled": 1, "cancellation_rate": 0.25, "refunds_of_cancelled_orders": 0}
    assert [(d["gross_sales"], d["refunds"], d["net_revenue"], d["orders_delivered"]) for d in body["daily"]] == [
        (60000, 0, 60000, 1), (80000, 0, 80000, 1), (0, 15000, -15000, 0)]
    assert body["in_progress"] == {"orders": 1, "value": 90000}
    assert [(p["product_id"], p["quantity"], p["revenue"]) for p in body["top_by_quantity"]] == [(p1, 3, 90000), (p3, 1, 50000)]
    assert [p["product_id"] for p in body["top_by_revenue"]] == [p1, p3]
    assert {s["status"]: s["orders"] for s in body["orders_by_status"]} == {"DELIVERED": 2, "CANCELLED": 1, "ACCEPTED": 1}
    assert body["previous"]["gross_sales"] == 0 and body["previous"]["average_order_value"] is None and body["previous"]["cancellation_rate"] is None
    assert body["previous_period"] == {"from": str(shop.day - timedelta(days=3)), "to": str(shop.day - timedelta(days=1))}
    assert body["simulated"] is True

    # The order delivered at midnight belongs to the new day; the previous period of a one-day period is the day before.
    one = report(c, m["h1"], shop.day + timedelta(days=1), shop.day + timedelta(days=1))
    assert (one["current"]["gross_sales"], one["previous"]["gross_sales"]) == (80000, 60000)
    last = report(c, m["h1"], shop.day + timedelta(days=2), shop.day + timedelta(days=2))
    assert last["current"]["net_revenue"] == -15000 and last["previous"]["net_revenue"] == 80000
    # The other shop sees none of it.
    other = report(c, m["h2"], shop.day, shop.day + timedelta(days=2))
    assert other["current"]["gross_sales"] == 0 and other["in_progress"]["orders"] == 0 and other["top_by_revenue"] == []


def test_a_refund_for_an_order_cancelled_before_delivery_is_not_taken_off_the_sales(shop, session):
    c, m = shop.c, shop.m
    shop.at(0, 9)
    order = shop.order({m["p1"]: 1}, "ONLINE")
    charge = c.post(f"/buyers/me/orders/{order['order_id']}/payments", headers=m["hb"]).json()
    assert report(c, m["h1"], shop.day, shop.day)["in_progress"] == {"orders": 0, "value": 0}  # not paid yet
    callback(c, charge["request_ref"], charge["amount"])
    assert report(c, m["h1"], shop.day, shop.day)["in_progress"] == {"orders": 1, "value": 30000}
    assert reject(c, m["h1"], shop.so(order)).status_code == 200
    sp = support(c, session)
    [refund] = c.get("/staff/refunds", headers=sp).json()
    paid = decide(c, sp, refund["refund_id"], "approve").json()["payments"][0]
    refund_result(c, admin(c, session), paid["txn_id"])
    now = report(c, m["h1"], shop.day, shop.day)["current"]
    assert (now["gross_sales"], now["refunds"], now["net_revenue"]) == (0, 0, 0)
    assert now["refunds_of_cancelled_orders"] == refund["amount"] and now["cancellation_rate"] == 1


def test_a_pickup_counts_on_the_day_it_was_collected(shop):
    c, m = shop.c, shop.m
    shop.at(0, 9)
    order = shop.order({m["p1"]: 2}, fulfillment_type="PICKUP")
    so = shop.so(order)
    assert accept(c, m["h1"], so).status_code == 200
    shop.at(1, 9)
    code = c.get(f"/buyers/me/orders/{order['order_id']}", headers=m["hb"]).json()["shop_orders"][0]["pickup_code"]
    assert c.post(f"/sellers/me/shop-orders/{so}/pickup-confirm", headers=m["h1"], json={"code": code}).status_code == 200
    shop.at(2, 9)
    assert c.post(f"/buyers/me/shop-orders/{so}/confirm-receipt", headers=m["hb"]).status_code == 200  # changes status_updated_at
    daily = report(c, m["h1"], shop.day, shop.day + timedelta(days=2))["daily"]
    assert [d["gross_sales"] for d in daily] == [0, 60000, 0]


def test_who_may_read_it_and_which_periods(shop):
    c, m, d = shop.c, shop.m, shop.day
    params = {"from": str(d), "to": str(d)}
    assert c.get(URL, params=params).status_code == 401
    for h in (m["hb"], staff_headers(c)):
        assert c.get(URL, headers=h, params=params).status_code == 403
    for end in (d - timedelta(days=1), d + timedelta(days=366)):
        r = c.get(URL, headers=m["h1"], params={"from": str(d), "to": str(end)})
        assert (r.status_code, r.json()["error"]["code"]) == (422, "INVALID_PERIOD")
    assert c.get(URL, headers=m["h1"], params={"from": str(d), "to": str(d + timedelta(days=365))}).status_code == 200
    assert c.get(URL, headers=m["h1"], params={"from": "hom-qua", "to": str(d)}).status_code == 422
