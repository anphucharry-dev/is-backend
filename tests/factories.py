"""Small builders for test data. Reference rows are inserted here, not taken from db/seed/,
so tests do not depend on the seed draft that is still under review."""

import json
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core import clock
from app.core.security import hash_password
from app.models import (
    Category,
    DocumentType,
    Permission,
    Role,
    RolePermission,
    Staff,
    StaffRole,
)

PASSWORD = "Matkhau-123"

# Mirror of the grants that M1 code relies on (subset of db/seed/01_roles_permissions.sql).
ROLE_GRANTS: dict[str, dict[str, Decimal | None]] = {
    "Moderator": {"SELLER_REVIEW": None, "DOCUMENT_CHECK": None, "PRODUCT_REVIEW": None, "SELLER_RESTORE": None, "WORKQUEUE_VIEW": None,
                  "BLOG_MANAGE": None, "COMPLAINT_HANDLE": None, "REFUND_APPROVE": Decimal(500000)},
    "Support": {"COMPLAINT_HANDLE": None, "REFUND_APPROVE": Decimal(500000), "MEASURE_PROPOSE": None, "MEASURE_DECIDE": None, "WORKQUEUE_VIEW": None,
                "PAYMENT_RECONCILE": None},
    "Administrator": {"REFUND_APPROVE": None, "MEASURE_DECIDE": None, "SELLER_RESTORE": None, "SELLER_SUSPEND": None,
                      "PERMISSION_MANAGE": None, "CRITERIA_MANAGE": None, "REPORT_VIEW": None, "AUDIT_VIEW": None, "WORKQUEUE_VIEW": None,
                      "PAYMENT_RECONCILE": None, "MEASURE_ESCALATED": None, "BLOG_MANAGE": None},
}


def seed_roles(session: Session) -> dict[str, int]:
    codes = sorted({c for grants in ROLE_GRANTS.values() for c in grants})
    perms = {}
    for code in codes:
        p = Permission(permission_code=code)
        session.add(p)
        session.flush()
        perms[code] = p.permission_id
    roles = {}
    for name, grants in ROLE_GRANTS.items():
        r = Role(role_name=name)
        session.add(r)
        session.flush()
        roles[name] = r.role_id
        for code, max_amount in grants.items():
            session.add(RolePermission(role_id=r.role_id, permission_id=perms[code], max_amount=max_amount, updated_at=clock.now()))
    session.commit()
    return roles


def create_staff(session: Session, email: str, roles: list[str], is_active: bool = True) -> int:
    role_ids = {r.role_name: r.role_id for r in session.query(Role).all()}
    s = Staff(full_name=email.split("@")[0], email=email, password_hash=hash_password(PASSWORD), is_active=is_active)
    session.add(s)
    session.flush()
    for name in roles:
        session.add(StaffRole(staff_id=s.staff_id, role_id=role_ids[name], assigned_at=clock.now()))
    session.commit()
    return s.staff_id


def create_category(session: Session, name: str) -> int:
    c = Category(category_name=name)
    session.add(c)
    session.commit()
    return c.category_id


def create_doc_type(session: Session, name: str, applies_to: str = "SELLER", requirement: str = "ALL", has_expiry: bool = False) -> int:
    d = DocumentType(type_name=name, applies_to=applies_to, seller_requirement=requirement, has_expiry=has_expiry, updated_at=clock.now())
    session.add(d)
    session.commit()
    return d.doc_type_id


def seller_reference_data(session: Session) -> dict[str, int]:
    """Two categories and the seller document types used in UC01 tests."""
    return {
        "cat_sauce": create_category(session, "Gia vị và nước chấm"),
        "cat_snack": create_category(session, "Bánh và đồ ăn vặt"),
        "dt_household": create_doc_type(session, "Giấy ĐKKD hộ kinh doanh", requirement="HOUSEHOLD"),
        "dt_enterprise": create_doc_type(session, "Giấy ĐKDN", requirement="ENTERPRISE"),
        "dt_attp": create_doc_type(session, "Giấy chứng nhận ATTP", requirement="ALL", has_expiry=True),
        "dt_optional": create_doc_type(session, "Giấy tùy chọn", requirement="NONE"),
        "dt_product": create_doc_type(session, "Bản tự công bố", applies_to="PRODUCT", requirement="NONE"),
    }


def login(client, kind: str, email: str, password: str = PASSWORD) -> dict[str, str]:
    r = client.post(f"/auth/{kind}/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def register_buyer(client, email: str = "an@example.com", password: str = PASSWORD) -> dict:
    r = client.post("/buyers", json={"full_name": "Nguyễn An", "email": email, "phone": "0901234567", "password": password})
    assert r.status_code == 201, r.text
    return r.json()


def application_payload(ref: dict[str, int], business_type: str = "HOUSEHOLD", tax_code: str = "0312345678",
                        categories: list[int] | None = None) -> dict:
    return {
        "legal_name": "Hộ kinh doanh Chay An",
        "tax_code": tax_code,
        "business_type": business_type,
        "business_address": "12 Lê Lợi, Bến Nghé, TP.HCM",
        "representative_name": "Trần Bình",
        "representative_id_no": "079090001234",
        "attp_exempt_basis": None,
        "category_ids": categories if categories is not None else [ref["cat_sauce"], ref["cat_snack"]],
    }


def doc(doc_type_id: int, file_index: int = 0, expiry: date | None = None, **extra) -> dict:
    d = {"doc_type_id": doc_type_id, "document_no": "SO-001", "issuer": "UBND Quận 1", "issue_date": "2024-01-10",
         "expiry_date": expiry.isoformat() if expiry else None, "review_due_date": None, "file_index": file_index}
    d.update(extra)
    return d


def files(n: int) -> list[tuple[str, tuple[str, bytes, str]]]:
    return [("files", (f"giay-{i}.pdf", b"%PDF-1.4 test " + bytes([i]), "application/pdf")) for i in range(n)]


def register_seller(client, ref: dict[str, int], email: str = "shop@example.com", shop_name: str = "Chay An",
                    documents: list[dict] | None = None, n_files: int | None = None, **app_kwargs):
    """Seller sign-up = account + application round 1 + documents (UC01 step 1). Returns the response."""
    expiry = date.today() + timedelta(days=365)
    if documents is None:
        documents = [doc(ref["dt_household"], 0), doc(ref["dt_attp"], 1, expiry=expiry)]
    data = {
        "account": {"shop_name": shop_name, "email": email, "password": PASSWORD, "phone": "0281234567",
                    "pickup_address": "12 Lê Lợi, Bến Nghé, TP.HCM"},
        "application": application_payload(ref, **app_kwargs),
        "documents": documents,
    }
    count = n_files if n_files is not None else max([d["file_index"] for d in documents], default=-1) + 1
    return client.post("/sellers/register", data={"data": json.dumps(data)}, files=files(count) or None)


def submit_round(client, headers, ref: dict[str, int], documents: list[dict] | None = None, **app_kwargs):
    documents = documents or []
    data = {"application": application_payload(ref, **app_kwargs), "documents": documents}
    count = max([d["file_index"] for d in documents], default=-1) + 1
    return client.post("/sellers/me/applications", headers=headers, data={"data": json.dumps(data)}, files=files(count) or None)
