"""Builders for M5b tests: a placed order, seller accept, waybill and milestones."""

import itertools

from tests.order_factories import market, place, ready_cart

_refs = itertools.count(1)


def placed(client, session, ocr, method: str = "COD", q2: int = 1) -> dict:
    """Two shops (unless q2=0), one order; returns market dict + order + shop order ids per shop."""
    m = market(client, session, ocr)
    ready_cart(client, m, q2=q2)
    order = place(client, m["hb"], m["address_id"], payment_method=method).json()
    by_seller = {s["seller_id"]: s["shop_order_id"] for s in order["shop_orders"]}
    return {**m, "order": order, "so1": by_seller[m["s1"]], "so2": by_seller.get(m["s2"])}


def accept(client, h, shop_order_id: int):
    return client.post(f"/sellers/me/shop-orders/{shop_order_id}/accept", headers=h)


def reject(client, h, shop_order_id: int, reason: str = "Hết hàng tại kho"):
    return client.post(f"/sellers/me/shop-orders/{shop_order_id}/reject", headers=h, json={"reason": reason})


def waybill(client, h, shop_order_id: int, request_ref: str | None = None):
    return client.post(f"/sellers/me/shop-orders/{shop_order_id}/shipments", headers=h,
                       json={"request_ref": request_ref or f"ship-{next(_refs):06d}"})


def seller_event(client, h, shipment_id: int, milestone: str = "PICKED_UP", event_time: str | None = None):
    body = {"milestone": milestone} | ({"event_time": event_time} if event_time else {})
    return client.post(f"/sellers/me/shipments/{shipment_id}/events", headers=h, json=body)


def demo_event(client, h, shipment_id: int, milestone: str, event_time: str | None = None):
    body = {"milestone": milestone} | ({"event_time": event_time} if event_time else {})
    return client.post(f"/demo/shipments/{shipment_id}/events", headers=h, json=body)


def cancel(client, h, shop_order_id: int, reason: str = "Đổi ý"):
    return client.post(f"/buyers/me/shop-orders/{shop_order_id}/cancel", headers=h, json={"reason": reason})


def shipped(client, h, shop_order_id: int) -> int:
    """ACCEPTED + waybill (CREATED); returns shipment_id."""
    assert accept(client, h, shop_order_id).status_code == 200
    r = waybill(client, h, shop_order_id)
    assert r.status_code == 201, r.text
    return r.json()["shipment_id"]
