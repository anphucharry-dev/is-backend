"""UC08 · Track an order (Decisions 2026-12-15 M5b #55) and buyer confirmation of receipt (#54)."""

from datetime import timedelta

from app.core import clock
from tests.fulfilment_factories import demo_event, placed, seller_event, shipped


def _detail(client, h, order_id):
    r = client.get(f"/buyers/me/orders/{order_id}", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def test_buyer_sees_waybill_and_milestones_with_sources(demo_client, session, fake_ocr):
    p = placed(demo_client, session, fake_ocr)
    shipment_id = shipped(demo_client, p["h1"], p["so1"])
    picked = clock.now_vn() - timedelta(hours=3)
    seller_event(demo_client, p["h1"], shipment_id, event_time=picked.isoformat())
    demo_event(demo_client, p["h1"], shipment_id, "IN_TRANSIT", event_time=(picked + timedelta(hours=1)).isoformat())
    order = _detail(demo_client, p["hb"], p["order"]["order_id"])
    so1 = next(s for s in order["shop_orders"] if s["shop_order_id"] == p["so1"])
    so2 = next(s for s in order["shop_orders"] if s["shop_order_id"] == p["so2"])
    [shipment] = so1["shipments"]
    assert shipment["shipment_id"] == shipment_id and shipment["waybill_code"] and shipment["status"] == "IN_TRANSIT"
    assert shipment["promised_at"].endswith("+07:00")
    assert [(e["milestone"], e["source"]) for e in shipment["events"]] == [("PICKED_UP", "SELLER"), ("IN_TRANSIT", "SIMULATED")]
    assert shipment["events"][0]["event_time"] == picked.replace(microsecond=0).isoformat()
    assert so1["latest_milestone"]["milestone"] == "IN_TRANSIT" and so1["status"] == "SHIPPING"
    assert so2["shipments"] == [] and so2["latest_milestone"] is None


def test_other_buyers_cannot_track_the_order(client, session, fake_ocr):
    from tests.order_factories import buyer
    p = placed(client, session, fake_ocr)
    other, _ = buyer(client, email="binh@example.com")
    r = client.get(f"/buyers/me/orders/{p['order']['order_id']}", headers=other)
    assert r.status_code == 404 and r.json()["error"]["code"] == "ORDER_NOT_FOUND"


def test_buyer_confirms_receipt_only_when_delivered(demo_client, session, fake_ocr):
    p = placed(demo_client, session, fake_ocr, q2=0)
    shipment_id = shipped(demo_client, p["h1"], p["so1"])
    url = f"/buyers/me/shop-orders/{p['so1']}/confirm-receipt"
    r = demo_client.post(url, headers=p["hb"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "SHOP_ORDER_STATUS_CONFLICT"
    for milestone in ("PICKED_UP", "DELIVERED"):
        demo_event(demo_client, p["h1"], shipment_id, milestone)
    r = demo_client.post(url, headers=p["hb"])
    assert r.status_code == 200 and r.json()["status"] == "COMPLETED"
    assert demo_client.post(url, headers=p["hb"]).status_code == 409
    assert demo_client.post(url, headers=p["h1"]).status_code in (401, 403)  # sellers cannot confirm for the buyer
