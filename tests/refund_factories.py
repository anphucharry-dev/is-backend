"""Builders for M6b tests: paid and delivered orders, claimed complaints, refunds, staff of each role."""

import json
import uuid

from sqlalchemy import select, update

from app.integrations import payment
from app.models import Batch, PaymentTxn, Refund, RolePermission, ShopOrder
from tests.factories import create_staff, login
from tests.fulfilment_factories import demo_event, placed, seller_event, shipped
from tests.support_factories import claim, complain, delivered, line_ids, support

__all__ = ["admin", "moderator", "support", "claim", "complain", "delivered", "line_ids"]


def staff_login(client, session, email: str, roles: list[str]) -> dict[str, str]:
    from app.models import Staff
    if session.scalar(select(Staff.staff_id).where(Staff.email == email)) is None:
        create_staff(session, email, roles)
    return login(client, "staff", email)


def admin(client, session):
    return staff_login(client, session, "ad@san.vn", ["Administrator"])


def moderator(client, session):
    return staff_login(client, session, "mo@san.vn", ["Moderator"])


def nobody(client, session):
    """A staff member without any role: every permission is missing."""
    return staff_login(client, session, "none@san.vn", [])


def set_support_limit(session, amount: int) -> None:
    """Lower the Support REFUND_APPROVE limit so that small amounts already need the administrator."""
    from app.models import Permission, Role
    session.execute(update(RolePermission).where(
        RolePermission.role_id == session.scalar(select(Role.role_id).where(Role.role_name == "Support")),
        RolePermission.permission_id == session.scalar(select(Permission.permission_id).where(
            Permission.permission_code == "REFUND_APPROVE"))).values(max_amount=amount))
    session.commit()


def callback(client, request_ref: str, amount: int, result: str = "SUCCESS", gateway_ref: str | None = None):
    raw = json.dumps({"request_ref": request_ref, "gateway_ref": gateway_ref or f"GW-{uuid.uuid4().hex[:16]}",
                      "amount": amount, "result": result}).encode()
    return client.post("/payments/gateway/callback", content=raw,
                       headers={"Content-Type": "application/json", "X-Gateway-Signature": payment.sign(raw)})


def online_delivered(client, session, ocr) -> dict:
    """ONLINE order paid in full, shop 1 DELIVERED; the other shop order stays PLACED (paid)."""
    p = placed(client, session, ocr, method="ONLINE")
    txn = client.post(f"/buyers/me/orders/{p['order']['order_id']}/payments", headers=p["hb"]).json()
    assert callback(client, txn["request_ref"], txn["amount"]).status_code == 200
    shipment_id = shipped(client, p["h1"], p["so1"])
    assert seller_event(client, p["h1"], shipment_id).status_code == 200
    assert demo_event(client, p["h1"], shipment_id, "DELIVERED").status_code == 200
    return {**p, "shipment_id": shipment_id, "line1": line_ids(session, p["so1"])[0], "charge": txn}


def collected(client, p: dict, shop_order_id: int | None = None) -> int:
    """goods + fee of one shop order, as the buyer sees it."""
    order = client.get(f"/buyers/me/orders/{p['order']['order_id']}", headers=p["hb"]).json()
    so = next(s for s in order["shop_orders"] if s["shop_order_id"] == (shop_order_id or p["so1"]))
    return so["goods_total"] + so["delivery_fee"]


def case(client, session, ocr, online: bool = False, q2: int = 0) -> dict:
    """A delivered shop order with a complaint claimed by Support; p + cid + sp (headers) + total."""
    p = online_delivered(client, session, ocr) if online else delivered(client, session, ocr, q2=q2)
    cid = complain(client, p["hb"], p["so1"]).json()["complaint_id"]
    sp = support(client, session)
    assert claim(client, sp, cid).status_code == 200
    return {**p, "cid": cid, "sp": sp, "total": collected(client, p)}


def open_refund(client, h, cid: int, amount: int, reason: str = "Hàng móp, hoàn một phần"):
    return client.post(f"/staff/complaints/{cid}/refunds", headers=h, json={"amount": amount, "reason": reason})


def decide(client, h, refund_id: int, action: str, **body):
    return client.post(f"/staff/refunds/{refund_id}/{action}", headers=h, json=body or None)


def reject(client, h, refund_id: int, reason: str = "Không đủ căn cứ"):
    return decide(client, h, refund_id, "reject", reason=reason)


def refund_result(client, h, txn_id: int, result: str = "SUCCESS"):
    return client.post(f"/demo/refund-transactions/{txn_id}/result", headers=h, json={"result": result})


def approved(client, session, ocr, amount: int | None = None, online: bool = False) -> dict:
    """case + a refund of `amount` (default: everything collected) approved by Support."""
    c = case(client, session, ocr, online=online)
    r = open_refund(client, c["sp"], c["cid"], amount or c["total"])
    assert r.status_code == 201, r.text
    a = decide(client, c["sp"], r.json()["refund_id"], "approve")
    assert a.status_code == 200 and a.json()["status"] == "APPROVED", a.text
    return {**c, "refund_id": r.json()["refund_id"], "refund": a.json(), "txn": a.json()["payments"][0]}


def refunds_in_db(session) -> list[Refund]:
    session.expire_all()
    return list(session.scalars(select(Refund).order_by(Refund.refund_id)))


def txns_in_db(session, txn_type: str | None = None) -> list[PaymentTxn]:
    session.expire_all()
    stmt = select(PaymentTxn).order_by(PaymentTxn.txn_id)
    if txn_type:
        stmt = stmt.where(PaymentTxn.txn_type == txn_type)
    return list(session.scalars(stmt))


def batch_of(session, product_id: int) -> Batch:
    session.expire_all()
    return session.scalars(select(Batch).where(Batch.product_id == product_id)).first()


def shop_order_status(session, shop_order_id: int) -> str:
    session.expire_all()
    return session.get(ShopOrder, shop_order_id).status
