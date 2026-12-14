"""M1 additions for the frontend hand-off:
- GET /categories, GET /document-types: public reference data read from the DB;
- GET /documents/{document_id}/file: the owner seller or staff with DOCUMENT_CHECK download a document;
- GET /sellers/me returns missing_document_types computed by rules.missing_at_submission."""

import json
from datetime import date

from sqlalchemy import select

from app.core.config import get_settings
from app.models import AuditLog, Document, DocumentType
from app.modules.sellers import rules
from tests.factories import (
    create_staff,
    doc,
    login,
    register_buyer,
    register_seller,
    seed_roles,
    seller_reference_data,
    submit_round,
)

PNG = b"\x89PNG\r\n\x1a\n fake png body"


# --- reference data -------------------------------------------------------------------------------

def test_categories_are_public_and_ordered(client, session):
    ref = seller_reference_data(session)
    r = client.get("/categories")
    assert r.status_code == 200
    assert r.json() == [{"category_id": ref["cat_sauce"], "category_name": "Gia vị và nước chấm"},
                        {"category_id": ref["cat_snack"], "category_name": "Bánh và đồ ăn vặt"}]


def test_document_types_say_who_must_hold_them_from_the_db(client, session):
    ref = seller_reference_data(session)
    by_id = {t["doc_type_id"]: t for t in client.get("/document-types").json()}
    assert by_id[ref["dt_household"]]["required_for"] == ["HOUSEHOLD"]
    assert by_id[ref["dt_enterprise"]]["required_for"] == ["ENTERPRISE"]
    assert by_id[ref["dt_attp"]] == {"doc_type_id": ref["dt_attp"], "type_name": "Giấy chứng nhận ATTP",
                                     "applies_to": "SELLER", "has_expiry": True, "required_for": ["HOUSEHOLD", "ENTERPRISE"]}
    assert by_id[ref["dt_optional"]]["required_for"] == []
    assert by_id[ref["dt_product"]]["applies_to"] == "PRODUCT" and by_id[ref["dt_product"]]["required_for"] == []


def test_document_types_filter_and_follow_db_changes(client, session):
    ref = seller_reference_data(session)
    seller_only = client.get("/document-types", params={"applies_to": "SELLER"}).json()
    assert ref["dt_product"] not in {t["doc_type_id"] for t in seller_only}
    # Change the requirement in the DB: the answer follows, nothing is hard-coded.
    session.get(DocumentType, ref["dt_optional"]).seller_requirement = "HOUSEHOLD"
    session.commit()
    by_id = {t["doc_type_id"]: t for t in client.get("/document-types").json()}
    assert by_id[ref["dt_optional"]]["required_for"] == ["HOUSEHOLD"]


def test_document_types_reject_an_unknown_filter(client, session):
    r = client.get("/document-types", params={"applies_to": "BUYER"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"


# --- document file download -----------------------------------------------------------------------

def _seller_with_png(client, session, ref, email="shop@example.com", shop="Chay An"):
    data = {"account": {"shop_name": shop, "email": email, "password": "Matkhau-123", "phone": "0281234567",
                        "pickup_address": "12 Lê Lợi"},
            "application": {"legal_name": "HKD", "tax_code": "0312345678", "business_type": "HOUSEHOLD",
                            "business_address": "12 Lê Lợi", "representative_name": "An",
                            "representative_id_no": "079090001234", "attp_exempt_basis": None,
                            "category_ids": [ref["cat_sauce"]]},
            "documents": [doc(ref["dt_household"], 0)]}
    r = client.post("/sellers/register", data={"data": json.dumps(data)},
                    files=[("files", ("giay.png", PNG, "image/png"))])
    assert r.status_code == 201, r.text
    document_id = session.scalars(select(Document.document_id).where(Document.seller_id == r.json()["seller_id"])).one()
    return document_id, login(client, "seller", email, "Matkhau-123")


def test_owner_seller_downloads_with_the_right_content_type(client, session):
    ref = seller_reference_data(session)
    document_id, seller = _seller_with_png(client, session, ref)
    r = client.get(f"/documents/{document_id}/file", headers=seller)
    assert r.status_code == 200
    assert r.content == PNG
    assert r.headers["content-type"] == "image/png"
    assert r.headers["x-content-type-options"] == "nosniff"
    assert "no-store" in r.headers["cache-control"]
    assert f"document-{document_id}.png" in r.headers["content-disposition"]
    # the seller reading their own paper is not audited
    assert session.scalars(select(AuditLog).where(AuditLog.action == "DOWNLOAD_FILE")).all() == []


def test_pdf_is_served_as_pdf(client, session):
    ref = seller_reference_data(session)
    register_seller(client, ref)
    seller = login(client, "seller", "shop@example.com")
    document_id = session.scalars(select(Document.document_id).order_by(Document.document_id)).first()
    r = client.get(f"/documents/{document_id}/file", headers=seller)
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF")


def test_another_seller_gets_404(client, session):
    ref = seller_reference_data(session)
    document_id, _ = _seller_with_png(client, session, ref)
    register_seller(client, ref, email="other@example.com", shop_name="Shop khác", tax_code="0399999999")
    other = login(client, "seller", "other@example.com")
    r = client.get(f"/documents/{document_id}/file", headers=other)
    assert r.status_code == 404 and r.json()["error"]["code"] == "DOCUMENT_NOT_FOUND"


def test_buyer_and_anonymous_are_refused(client, session):
    ref = seller_reference_data(session)
    document_id, _ = _seller_with_png(client, session, ref)
    register_buyer(client)
    buyer = login(client, "buyer", "an@example.com")
    r = client.get(f"/documents/{document_id}/file", headers=buyer)
    assert r.status_code == 403 and r.json()["error"]["code"] == "WRONG_ACCOUNT_KIND"
    r = client.get(f"/documents/{document_id}/file")
    assert r.status_code == 401 and r.json()["error"]["code"] == "NOT_AUTHENTICATED"


def test_moderator_downloads_and_it_is_audited(client, session):
    ref = seller_reference_data(session)
    seed_roles(session)
    mod_id = create_staff(session, "mod@san.vn", ["Moderator"])
    document_id, _ = _seller_with_png(client, session, ref)
    r = client.get(f"/documents/{document_id}/file", headers=login(client, "staff", "mod@san.vn"))
    assert r.status_code == 200 and r.content == PNG
    session.expire_all()
    rows = session.scalars(select(AuditLog).where(AuditLog.action == "DOWNLOAD_FILE")).all()
    assert [(a.entity_name, a.entity_id, a.actor_type, a.staff_id) for a in rows] == [
        ("DOCUMENT", str(document_id), "STAFF", mod_id)]


def test_staff_without_document_check_is_refused(client, session):
    ref = seller_reference_data(session)
    seed_roles(session)
    create_staff(session, "support@san.vn", ["Support"])
    document_id, _ = _seller_with_png(client, session, ref)
    r = client.get(f"/documents/{document_id}/file", headers=login(client, "staff", "support@san.vn"))
    assert r.status_code == 403 and r.json()["error"]["code"] == "PERMISSION_DENIED"


def test_unknown_document_is_404_for_staff(client, session):
    seed_roles(session)
    create_staff(session, "mod@san.vn", ["Moderator"])
    r = client.get("/documents/999/file", headers=login(client, "staff", "mod@san.vn"))
    assert r.status_code == 404 and r.json()["error"]["code"] == "DOCUMENT_NOT_FOUND"


def test_file_url_outside_the_upload_folder_is_never_served(client, session):
    ref = seller_reference_data(session)
    document_id, seller = _seller_with_png(client, session, ref)
    # A file that exists right next to the upload folder: a traversal would reach it.
    secret = get_settings().upload_dir.parent / "secret.png"
    secret.write_bytes(PNG)
    try:
        for url in ("/files/../secret.png", "/files/documents/../../secret.png", "/files/%2e%2e/secret.png",
                    str(secret), "/files/" + str(secret), "secret.png", "/files/"):
            session.get(Document, document_id).file_url = url
            session.commit()
            r = client.get(f"/documents/{document_id}/file", headers=seller)
            assert r.status_code == 404 and r.json()["error"]["code"] == "FILE_NOT_FOUND", url
    finally:
        secret.unlink()


def test_missing_file_on_disk_is_404(client, session):
    ref = seller_reference_data(session)
    document_id, seller = _seller_with_png(client, session, ref)
    url = session.get(Document, document_id).file_url
    (get_settings().upload_dir / url.removeprefix("/files/")).unlink()
    r = client.get(f"/documents/{document_id}/file", headers=seller)
    assert r.status_code == 404 and r.json()["error"]["code"] == "FILE_NOT_FOUND"


# --- missing documents on the seller's profile -----------------------------------------------------

def test_seller_me_lists_missing_documents_and_updates_after_resubmission(client, session):
    ref = seller_reference_data(session)
    register_seller(client, ref, documents=[])
    seller = login(client, "seller", "shop@example.com")
    missing = client.get("/sellers/me", headers=seller).json()["missing_document_types"]
    assert [m["doc_type_id"] for m in missing] == [ref["dt_household"], ref["dt_attp"]]

    r = submit_round(client, seller, ref, documents=[
        doc(ref["dt_household"], 0), doc(ref["dt_attp"], 1, expiry=date(date.today().year + 1, 12, 31))])
    assert r.status_code == 201
    assert client.get("/sellers/me", headers=seller).json()["missing_document_types"] == []


def test_seller_me_uses_the_latest_round_business_type(client, session):
    ref = seller_reference_data(session)
    register_seller(client, ref, documents=[])  # HOUSEHOLD
    seller = login(client, "seller", "shop@example.com")
    submit_round(client, seller, ref, business_type="ENTERPRISE")
    missing = client.get("/sellers/me", headers=seller).json()["missing_document_types"]
    assert [m["doc_type_id"] for m in missing] == [ref["dt_enterprise"], ref["dt_attp"]]


def test_seller_me_delegates_to_rules_missing_at_submission(client, session, monkeypatch):
    ref = seller_reference_data(session)
    register_seller(client, ref)
    seller = login(client, "seller", "shop@example.com")
    calls = []

    def fake(session_, seller_id, business_type, today):
        calls.append((seller_id, business_type, today))
        return [session_.get(DocumentType, ref["dt_optional"])]

    monkeypatch.setattr(rules, "missing_at_submission", fake)
    body = client.get("/sellers/me", headers=seller).json()
    assert [m["doc_type_id"] for m in body["missing_document_types"]] == [ref["dt_optional"]]
    assert calls and calls[0][1] == "HOUSEHOLD"
