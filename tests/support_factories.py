"""Builders for M6a tests: delivered or completed shop orders, reviews and complaints."""

from datetime import timedelta

from sqlalchemy import select, update

from app.core import clock
from app.models import OrderLine, Shipment
from tests.factories import create_staff, files, login
from tests.fulfilment_factories import demo_event, placed, seller_event, shipped

PDF = ("files", ("anh.pdf", b"%PDF-1.4 evidence", "application/pdf"))


def delivered(client, session, ocr, q2: int = 0) -> dict:
    """COD order, shop 1 shipped and DELIVERED; returns placed() dict + shipment_id + line1 (line_id of shop 1)."""
    p = placed(client, session, ocr, q2=q2)
    shipment_id = shipped(client, p["h1"], p["so1"])
    assert seller_event(client, p["h1"], shipment_id).status_code == 200
    assert demo_event(client, p["h1"], shipment_id, "DELIVERED").status_code == 200
    return {**p, "shipment_id": shipment_id, "line1": line_ids(session, p["so1"])[0]}


def completed(client, session, ocr, q2: int = 0) -> dict:
    p = delivered(client, session, ocr, q2=q2)
    r = client.post(f"/buyers/me/shop-orders/{p['so1']}/confirm-receipt", headers=p["hb"])
    assert r.status_code == 200 and r.json()["status"] == "COMPLETED", r.text
    return p


def shipping(client, session, ocr, q2: int = 0) -> dict:
    """Shop 1 is SHIPPING (picked up, not delivered)."""
    p = placed(client, session, ocr, q2=q2)
    shipment_id = shipped(client, p["h1"], p["so1"])
    assert seller_event(client, p["h1"], shipment_id).status_code == 200
    return {**p, "shipment_id": shipment_id, "line1": line_ids(session, p["so1"])[0]}


def line_ids(session, shop_order_id: int) -> list[int]:
    session.expire_all()
    return list(session.scalars(select(OrderLine.line_id).where(OrderLine.shop_order_id == shop_order_id).order_by(OrderLine.line_id)))


def promise_passed(session, shipment_id: int, hours: int = 1) -> None:
    session.execute(update(Shipment).where(Shipment.shipment_id == shipment_id)
                    .values(promised_at=clock.now() - timedelta(hours=hours)))
    session.commit()


def review(client, h, line_id: int, rating: int = 5, comment: str | None = "Ngon, đóng gói kỹ"):
    body = {"rating": rating} | ({"comment": comment} if comment is not None else {})
    return client.post(f"/buyers/me/order-lines/{line_id}/review", headers=h, json=body)


def complain(client, h, shop_order_id: int, issue_type: str = "DAMAGED", n_files: int = 1, line_id: int | None = None,
             description: str = "Hộp bị móp, nước tương rỉ ra ngoài"):
    data = {"shop_order_id": str(shop_order_id), "issue_type": issue_type, "description": description}
    if line_id is not None:
        data["line_id"] = str(line_id)
    return client.post("/buyers/me/complaints", headers=h, data=data, files=files(n_files))


def support(client, session, email: str = "sp@san.vn") -> dict[str, str]:
    """Login of a Support staff member (created by product_reference when it is sp@san.vn)."""
    from app.models import Staff
    if session.scalar(select(Staff.staff_id).where(Staff.email == email)) is None:
        create_staff(session, email, ["Support"])
    return login(client, "staff", email)


_DEFAULT_BODY = {
    "request-evidence": {"note": "Vui lòng chụp rõ hộp và tem nhãn"},
    "ask-seller": {"note": "Nhờ shop giải trình lô hàng này"},
    "escalate": {"note": "Vượt thẩm quyền, chuyển quản trị viên"},
    "resume": {"note": "Không nhận được phản hồi, tiếp tục xử lý"},
    "resolve": {"verification": "CONFIRMED", "resolution": "Đã xác minh, hoàn tiền một phần"},
    "close": {"reason": "Trùng khiếu nại khác"},
}


def act(client, h, complaint_id: int, action: str, **body):
    """A staff action; the body defaults to a valid one for that action."""
    return client.post(f"/staff/complaints/{complaint_id}/{action}", headers=h, json=body or _DEFAULT_BODY[action])


def claim(client, h, complaint_id: int):
    return client.post(f"/staff/complaints/{complaint_id}/claim", headers=h)
