"""The end-to-end demo of docs/frontend/FRONTEND_M1.md section 9, call for call, on the real seed
(so the category / document-type IDs printed in that document are checked too).
If this test changes, update the document."""

import json

from app.core import clock
from tests.factories import PASSWORD, create_staff
from tests.integration.test_seed import _load_seed


def _pdf(name: str):
    return ("files", (name, b"%PDF-1.4 demo", "application/pdf"))


def test_shop_signup_request_more_resubmit_check_approve(client, session):
    _load_seed()
    create_staff(session, "mod1@chaydemo.vn", ["Moderator"])

    # 0. Reference data for the form.
    cats = client.get("/categories").json()
    assert {(c["category_id"], c["category_name"]) for c in cats} >= {(1, "Gia vị và nước chấm"), (6, "Bánh và đồ ăn vặt")}
    types = {t["doc_type_id"]: t for t in client.get("/document-types", params={"applies_to": "SELLER"}).json()}
    assert types[1]["required_for"] == ["HOUSEHOLD"]
    assert types[2]["required_for"] == ["ENTERPRISE"]
    assert types[3] == {"doc_type_id": 3, "type_name": "Giấy chứng nhận cơ sở đủ điều kiện ATTP", "applies_to": "SELLER",
                        "has_expiry": True, "required_for": ["ENTERPRISE"]}

    # 1. Shop signs up (HOUSEHOLD, categories 1 and 6) without its business-registration paper.
    data = {
        "account": {"shop_name": "Chay An Nhiên", "email": "annhien@chaydemo.vn", "password": "Matkhau-123",
                    "phone": "0901234567", "pickup_address": "12 Lê Lợi, Bến Nghé, TP.HCM"},
        "application": {"legal_name": "Hộ kinh doanh An Nhiên", "tax_code": "0312345678", "business_type": "HOUSEHOLD",
                        "business_address": "12 Lê Lợi, Bến Nghé, TP.HCM", "representative_name": "Trần An Nhiên",
                        "representative_id_no": "079090001234", "attp_exempt_basis": None, "category_ids": [1, 6]},
        "documents": [],
    }
    r = client.post("/sellers/register", data={"data": json.dumps(data)})
    assert r.status_code == 201, r.text
    first = r.json()
    assert first["round_no"] == 1 and first["selling_status"] == "PENDING"
    assert first["missing_document_types"] == [{"doc_type_id": 1, "type_name": "Giấy chứng nhận đăng ký hộ kinh doanh"}]
    application_id = first["application_id"]

    # 2-3. Moderator logs in, opens the queue and the application.
    staff = {"Authorization": "Bearer " + client.post("/auth/staff/login", json={
        "email": "mod1@chaydemo.vn", "password": PASSWORD}).json()["access_token"]}
    me = client.get("/staff/me", headers=staff).json()
    assert me["roles"] == ["Moderator"]
    assert me["permissions"] == ["DOCUMENT_CHECK", "PRODUCT_REVIEW", "SELLER_RESTORE", "SELLER_REVIEW", "WORKQUEUE_VIEW"]
    queue = client.get("/staff/seller-applications", headers=staff).json()
    assert [q["application_id"] for q in queue] == [application_id]
    detail = client.get(f"/staff/seller-applications/{application_id}", headers=staff).json()
    assert [m["doc_type_id"] for m in detail["missing_document_types"]] == [1]

    # Error branches listed under the table: APPROVE without scopes, then with scopes but no paper.
    url = f"/staff/seller-applications/{application_id}/decision"
    r = client.post(url, headers=staff, json={"decision": "APPROVE", "reason": "Thử"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "SCOPE_DECISION_REQUIRED"
    r = client.post(url, headers=staff, json={"decision": "APPROVE", "reason": "Thử", "scopes": [
        {"category_id": 1, "status": "GRANTED"}, {"category_id": 6, "status": "REFUSED"}]})
    assert r.status_code == 409 and r.json()["error"]["code"] == "MISSING_MANDATORY_DOCUMENTS"
    assert [d["doc_type_id"] for d in r.json()["error"]["details"]] == [1]

    # 4. REQUEST_MORE.
    r = client.post(f"/staff/seller-applications/{application_id}/decision", headers=staff,
                    json={"decision": "REQUEST_MORE", "reason": "Thiếu giấy chứng nhận đăng ký hộ kinh doanh."})
    assert r.status_code == 200 and r.json()["status"] == "NEED_MORE"

    # 5. Shop logs in and sees why.
    shop = {"Authorization": "Bearer " + client.post("/auth/seller/login", json={
        "email": "annhien@chaydemo.vn", "password": "Matkhau-123"}).json()["access_token"]}
    assert [m["doc_type_id"] for m in client.get("/sellers/me", headers=shop).json()["missing_document_types"]] == [1]
    rounds = client.get("/sellers/me/applications", headers=shop).json()
    assert rounds[0]["status"] == "NEED_MORE"
    assert rounds[0]["decisions"][0]["decision_type"] == "REQUEST_MORE"

    # 6. Shop submits round 2 with the paper (file 0).
    round2 = {"application": data["application"], "documents": [{
        "doc_type_id": 1, "document_no": "41M8012345", "issuer": "UBND Quận 1", "issue_date": "2024-03-01",
        "expiry_date": None, "review_due_date": None, "file_index": 0}]}
    r = client.post("/sellers/me/applications", headers=shop, data={"data": json.dumps(round2)},
                    files=[_pdf("dkhkd.pdf")])
    assert r.status_code == 201, r.text
    assert r.json()["round_no"] == 2 and r.json()["missing_document_types"] == []
    application_id = r.json()["application_id"]

    # 7. Moderator checks the document, then approves category 1 and refuses category 6.
    detail = client.get(f"/staff/seller-applications/{application_id}", headers=staff).json()
    document_id = detail["documents"][0]["document_id"]
    f = client.get(f"/documents/{document_id}/file", headers=staff)
    assert f.status_code == 200 and f.headers["content-type"] == "application/pdf" and f.content == b"%PDF-1.4 demo"
    r = client.post(f"/staff/documents/{document_id}/check", headers=staff,
                    json={"result": "VALID", "verify_source": "dangkykinhdoanh.gov.vn"})
    assert r.status_code == 200 and r.json()["check_status"] == "VALID"
    r = client.post(f"/staff/seller-applications/{application_id}/decision", headers=staff, json={
        "decision": "APPROVE", "reason": "Hồ sơ đầy đủ.",
        "scopes": [{"category_id": 1, "status": "GRANTED"}, {"category_id": 6, "status": "REFUSED"}]})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "APPROVED"
    assert {s["category_id"]: s["scope_status"] for s in r.json()["scopes"]} == {1: "GRANTED", 6: "REFUSED"}
    again = client.post(f"/staff/seller-applications/{application_id}/decision", headers=staff,
                        json={"decision": "APPROVE", "reason": "Lần nữa", "scopes": [{"category_id": 1, "status": "GRANTED"},
                                                                                    {"category_id": 6, "status": "REFUSED"}]})
    assert again.status_code == 409 and again.json()["error"]["code"] == "APPLICATION_NOT_PENDING"

    # 8. Shop is ACTIVE and may sell in category 1.
    me = client.get("/sellers/me", headers=shop).json()
    assert me["selling_status"] == "ACTIVE"
    assert me["granted_categories"] == [{"category_id": 1, "category_name": "Gia vị và nước chấm"}]
    assert me["missing_document_types"] == []
    assert me["registered_at"].endswith("+07:00") and me["registered_at"][:10] == clock.today().isoformat()


def test_seed_ids_printed_in_the_frontend_doc(client, session):
    _load_seed()
    from sqlalchemy import text
    cats = session.execute(text("SELECT category_id, category_name FROM category ORDER BY 1")).all()
    assert [tuple(c) for c in cats] == [
        (1, "Gia vị và nước chấm"), (2, "Thực phẩm ăn liền"), (3, "Đồ hộp"),
        (4, "Đạm thực vật và thực phẩm khô"), (5, "Đồ uống"), (6, "Bánh và đồ ăn vặt")]
    types = session.execute(text("SELECT doc_type_id, type_name, applies_to, seller_requirement, has_expiry "
                                 "FROM document_type WHERE applies_to = 'SELLER' ORDER BY 1")).all()
    assert [tuple(t) for t in types] == [
        (1, "Giấy chứng nhận đăng ký hộ kinh doanh", "SELLER", "HOUSEHOLD", 0),
        (2, "Giấy chứng nhận đăng ký doanh nghiệp", "SELLER", "ENTERPRISE", 0),
        (3, "Giấy chứng nhận cơ sở đủ điều kiện ATTP", "SELLER", "ENTERPRISE", 1)]
