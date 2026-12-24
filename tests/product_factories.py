"""Builders for M2 tests: reference rows, an ACTIVE seller approved through the UC01 API,
and a product draft ready to submit."""

import json
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock
from app.models import AvoidItem, Document, RequiredDocument
from tests.factories import create_doc_type, create_staff, login, register_seller, seed_roles, seller_reference_data

FRONT_TEXT = "CHAY AN\nNước tương nấm\n500 ml\nTHUẦN CHAY"
INGREDIENTS_TEXT = "Thành phần: nước, đậu nành, muối, đường. Chứa đậu nành.\nBảo quản: nơi khô ráo"


def product_reference(session: Session) -> dict[str, int]:
    """seller_reference_data + product document types, REQUIRED_DOCUMENT and AVOID_ITEMs.
    cat_snack needs a VALID test report (mandatory); cat_sauce only recommends a self-declaration."""
    seed_roles(session)
    create_staff(session, "mod@san.vn", ["Moderator"])
    create_staff(session, "sp@san.vn", ["Support"])
    create_staff(session, "admin@san.vn", ["Administrator"])
    ref = seller_reference_data(session)
    ref["dt_test_report"] = create_doc_type(session, "Phiếu kết quả kiểm nghiệm", applies_to="PRODUCT", requirement="NONE",
                                            has_expiry=True)
    now = clock.now()
    session.add_all([
        RequiredDocument(category_id=ref["cat_snack"], doc_type_id=ref["dt_test_report"], is_mandatory=True, updated_at=now),
        RequiredDocument(category_id=ref["cat_sauce"], doc_type_id=ref["dt_product"], is_mandatory=False, updated_at=now),
    ])
    for key, name, animal, mandatory, active in [
        ("egg", "Trứng", True, True, True), ("milk", "Sữa", True, True, True), ("honey", "Mật ong", True, True, True),
        ("onion", "Hành", False, True, True), ("peanut", "Đậu phộng", False, False, True),
        ("retired", "Mục cũ", False, True, False),
    ]:
        item = AvoidItem(item_name=name, is_animal_product=animal, is_mandatory=mandatory, is_active=active)
        session.add(item)
        session.flush()
        ref[f"ai_{key}"] = item.avoid_item_id
    session.commit()
    return ref


def mandatory_statuses(ref: dict[str, int], status: str = "ABSENT", **overrides: str) -> list[dict]:
    keys = ["egg", "milk", "honey", "onion"]
    return [{"avoid_item_id": ref[f"ai_{k}"], "status": overrides.get(k, status)} for k in keys]


def staff_headers(client, email: str = "mod@san.vn") -> dict[str, str]:
    return login(client, "staff", email)


def active_seller(client, session: Session, ref: dict[str, int], email: str = "shop@example.com", shop_name: str = "Chay An",
                  tax_code: str = "0312345678", grant: tuple[str, ...] = ("cat_sauce", "cat_snack")) -> tuple[int, dict[str, str]]:
    """Sign up, documents VALID, round APPROVED with the given categories GRANTED (UC01 API)."""
    r = register_seller(client, ref, email=email, shop_name=shop_name, tax_code=tax_code)
    assert r.status_code == 201, r.text
    body = r.json()
    mod = staff_headers(client)
    for d in session.scalars(select(Document).where(Document.seller_id == body["seller_id"], Document.check_status == "UNCHECKED")):
        rr = client.post(f"/staff/documents/{d.document_id}/check", headers=mod,
                         json={"result": "VALID", "verify_source": "Cổng ATTP Bộ Y tế"})
        assert rr.status_code == 200, rr.text
    scopes = [{"category_id": ref[c], "status": "GRANTED" if c in grant else "REFUSED",
               "reason": None if c in grant else "Chưa đủ điều kiện"} for c in ("cat_sauce", "cat_snack")]
    rr = client.post(f"/staff/seller-applications/{body['application_id']}/decision", headers=mod,
                     json={"decision": "APPROVE", "reason": "Đủ hồ sơ", "scopes": scopes})
    assert rr.status_code == 200, rr.text
    session.expire_all()
    return body["seller_id"], login(client, "seller", email)


def content(ref: dict[str, int], **overrides) -> dict:
    c = {"product_name": "Nước tương nấm", "brand": "Chay An", "manufacturer": "Cơ sở Chay An (mô phỏng)", "origin": "Việt Nam",
         "barcode": None, "pack_size": "500 ml", "ingredients_text": "Nước, đậu nành, muối, đường", "warnings_text": "Chứa đậu nành",
         "storage_instructions": "Nơi khô ráo", "diet_type": "VEGAN", "avoid_statuses": mandatory_statuses(ref)}
    c.update(overrides)
    return c


def create_product(client, headers, ref, category: str = "cat_sauce", price: int = 32000, **overrides) -> dict:
    r = client.post("/sellers/me/products", headers=headers,
                    json={"category_id": ref[category], "current_price": price, "version": content(ref, **overrides)})
    assert r.status_code == 201, r.text
    return r.json()


def upload_image(client, headers, version_id: int, face: str, data: bytes, content_type: str = "image/png"):
    return client.post(f"/sellers/me/versions/{version_id}/images", headers=headers, data={"face": face},
                       files={"file": (f"{face.lower()}.png", data, content_type)})


def add_label_photos(client, headers, version_id: int, ocr, front: str = FRONT_TEXT, ingredients: str = INGREDIENTS_TEXT) -> dict:
    r = upload_image(client, headers, version_id, "FRONT", ocr.image(front))
    assert r.status_code == 201, r.text
    r = upload_image(client, headers, version_id, "INGREDIENTS", ocr.image(ingredients))
    assert r.status_code == 201, r.text
    return r.json()


def upload_product_doc(client, headers, doc_type_id: int, expiry: date | None = None):
    data = {"doc_type_id": doc_type_id, "document_no": "KN-001", "issuer": "Trung tâm kiểm nghiệm (mô phỏng)",
            "issue_date": "2026-01-10", "expiry_date": expiry.isoformat() if expiry else None, "review_due_date": None}
    return client.post("/sellers/me/product-documents", headers=headers, data={"data": json.dumps(data)},
                       files={"file": ("kiem-nghiem.pdf", b"%PDF-1.4 report", "application/pdf")})


def valid_product_doc(client, headers, doc_type_id: int, expiry: date | None = None) -> int:
    r = upload_product_doc(client, headers, doc_type_id, expiry or date.today() + timedelta(days=200))
    assert r.status_code == 201, r.text
    document_id = r.json()["document_id"]
    rr = client.post(f"/staff/documents/{document_id}/check", headers=staff_headers(client),
                     json={"result": "VALID", "verify_source": "Cổng công bố sản phẩm"})
    assert rr.status_code == 200, rr.text
    return document_id


def submitted_version(client, headers, ref, ocr, category: str = "cat_sauce", **overrides) -> tuple[int, int]:
    """(product_id, version_id) of a version 1 that is PENDING."""
    product = create_product(client, headers, ref, category=category, **overrides)
    version_id = product["latest_version"]["version_id"]
    add_label_photos(client, headers, version_id, ocr)
    r = client.post(f"/sellers/me/versions/{version_id}/submit", headers=headers)
    assert r.status_code == 200, r.text
    return product["product_id"], version_id


def decide(client, version_id: int, decision: str, reason: str = "Lý do", headers=None):
    return client.post(f"/staff/product-versions/{version_id}/decision", headers=headers or staff_headers(client),
                       json={"decision": decision, "reason": reason})
