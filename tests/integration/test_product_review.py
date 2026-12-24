"""UC02 moderator side (AD01, §8; Decisions A, #6, 2026-12-15 #29)."""

from datetime import date, timedelta

import pytest
from sqlalchemy import select, update

from app.core import clock
from app.models import AuditLog, Document, ProductVersion, Seller, SellerScope, VersionDecision, VersionDocument
from tests.factories import login
from tests.product_factories import (
    active_seller,
    add_label_photos,
    create_product,
    decide,
    mandatory_statuses,
    product_reference,
    staff_headers,
    submitted_version,
    upload_product_doc,
    valid_product_doc,
)


@pytest.fixture
def ref(session):
    return product_reference(session)


@pytest.fixture
def shop(client, session, ref):
    return active_seller(client, session, ref)


def _statuses(session, product_id):
    session.expire_all()
    return dict(session.execute(select(ProductVersion.version_no, ProductVersion.review_status)
                                .where(ProductVersion.product_id == product_id)).all())


def _new_version(client, h, product_id, **changes):
    v = client.post(f"/sellers/me/products/{product_id}/versions", headers=h).json()["version_id"]
    if changes:
        assert client.patch(f"/sellers/me/versions/{v}", headers=h, json=changes).status_code == 200
    r = client.post(f"/sellers/me/versions/{v}/submit", headers=h)
    assert r.status_code == 200, r.text
    return v


# --- permissions and queue ----------------------------------------------------------------------

def test_review_needs_product_review_permission(client, ref, shop, fake_ocr):
    _, h = shop
    _, version_id = submitted_version(client, h, ref, fake_ocr)
    for email in ("sp@san.vn", "admin@san.vn"):  # Administrator has no moderation right by default
        staff = login(client, "staff", email)
        assert client.get("/staff/product-versions", headers=staff).json()["error"]["code"] == "PERMISSION_DENIED"
        assert decide(client, version_id, "APPROVE", headers=staff).status_code == 403
    assert client.get("/staff/product-versions", headers=h).json()["error"]["code"] == "WRONG_ACCOUNT_KIND"


def test_queue_lists_pending_versions_oldest_first_with_warnings(client, session, ref, shop, fake_ocr):
    _, h = shop
    _, v1 = submitted_version(client, h, ref, fake_ocr, category="cat_snack", product_name="Bánh quy")
    _, v2 = submitted_version(client, h, ref, fake_ocr, product_name="Nước tương")
    draft = create_product(client, h, ref)["latest_version"]["version_id"]
    items = client.get("/staff/product-versions", headers=staff_headers(client)).json()
    assert [i["version_id"] for i in items] == [v1, v2]  # drafts are not visible
    assert items[0]["missing_document_count"] == 1 and items[1]["missing_document_count"] == 0
    assert items[0]["seller"]["shop_name"] == "Chay An" and items[0]["submitted_at"].endswith("+07:00")
    r = client.get(f"/staff/product-versions/{draft}", headers=staff_headers(client))
    assert r.status_code == 404 and r.json()["error"]["code"] == "VERSION_NOT_FOUND"
    assert client.get("/staff/product-versions?status=DRAFT", headers=staff_headers(client)).status_code == 422


def test_detail_shows_photos_ocr_documents_and_approval_blocks(client, ref, shop, fake_ocr):
    _, h = shop
    _, version_id = submitted_version(client, h, ref, fake_ocr, category="cat_snack")
    body = client.get(f"/staff/product-versions/{version_id}", headers=staff_headers(client)).json()
    assert [i["face"] for i in body["images"]] == ["FRONT", "INGREDIENTS"]
    assert body["approval_blocks"] == ["MISSING_MANDATORY_DOCUMENTS"]
    assert body["category"]["category_name"] == "Bánh và đồ ăn vặt" and body["current_price"] == 32000
    assert body["previous_approved_version_id"] is None


# --- decisions ----------------------------------------------------------------------------------

def test_approve_records_decision_audit_and_makes_version_approved(client, session, ref, shop, fake_ocr):
    _, h = shop
    product_id, version_id = submitted_version(client, h, ref, fake_ocr)
    r = decide(client, version_id, "APPROVE", "Nhãn rõ, khai báo khớp")
    assert r.status_code == 200, r.text
    assert r.json()["review_status"] == "APPROVED" and r.json()["decisions"][0]["reason"] == "Nhãn rõ, khai báo khớp"
    dec = session.scalars(select(VersionDecision)).one()
    assert dec.decision_type == "APPROVE" and dec.staff_id is not None
    log = session.scalars(select(AuditLog).where(AuditLog.entity_name == "PRODUCT_VERSION", AuditLog.action == "APPROVE")).one()
    assert log.staff_id == dec.staff_id and log.reason == "Nhãn rõ, khai báo khớp"


def test_reason_is_mandatory(client, ref, shop, fake_ocr):
    _, h = shop
    _, version_id = submitted_version(client, h, ref, fake_ocr)
    r = decide(client, version_id, "REJECT", reason="  ")
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"


def test_missing_mandatory_document_blocks_approve_then_need_more_then_version_2_p42(client, session, ref, shop, fake_ocr):
    """docs/demo-data p42 and Decisions A, #6."""
    _, h = shop
    product_id, v1 = submitted_version(client, h, ref, fake_ocr, category="cat_snack")
    r = decide(client, v1, "APPROVE")
    assert r.status_code == 409 and r.json()["error"]["code"] == "MISSING_MANDATORY_DOCUMENTS"
    assert r.json()["error"]["details"] == [{"doc_type_id": ref["dt_test_report"], "type_name": "Phiếu kết quả kiểm nghiệm"}]
    assert decide(client, v1, "REQUEST_MORE", "Thiếu phiếu kiểm nghiệm").json()["review_status"] == "NEED_MORE"

    # the NEED_MORE version is not edited (#6): a new version carries the document
    document_id = valid_product_doc(client, h, ref["dt_test_report"])
    v2 = client.post(f"/sellers/me/products/{product_id}/versions", headers=h).json()["version_id"]
    client.put(f"/sellers/me/versions/{v2}/documents", headers=h, json={"document_ids": [document_id]})
    assert client.post(f"/sellers/me/versions/{v2}/submit", headers=h).status_code == 200
    assert _statuses(session, product_id) == {1: "SUPERSEDED", 2: "PENDING"}
    assert decide(client, v2, "APPROVE").json()["review_status"] == "APPROVED"


def test_unchecked_or_expired_document_does_not_count_for_approval(client, session, ref, shop, fake_ocr):
    _, h = shop
    product = create_product(client, h, ref, category="cat_snack")
    version_id = product["latest_version"]["version_id"]
    unchecked = upload_product_doc(client, h, ref["dt_test_report"], expiry=date.today() + timedelta(days=30)).json()["document_id"]
    expired = valid_product_doc(client, h, ref["dt_test_report"], expiry=date.today() + timedelta(days=1))
    session.execute(update(Document).where(Document.document_id == expired).values(expiry_date=date.today() - timedelta(days=1)))
    session.commit()
    client.put(f"/sellers/me/versions/{version_id}/documents", headers=h, json={"document_ids": [unchecked, expired]})
    add_label_photos(client, h, version_id, fake_ocr)
    client.post(f"/sellers/me/versions/{version_id}/submit", headers=h)
    assert decide(client, version_id, "APPROVE").json()["error"]["code"] == "MISSING_MANDATORY_DOCUMENTS"


def test_vegan_with_animal_item_present_cannot_be_approved(client, ref, shop, fake_ocr):
    _, h = shop
    _, version_id = submitted_version(client, h, ref, fake_ocr, avoid_statuses=mandatory_statuses(ref, milk="PRESENT"))
    r = decide(client, version_id, "APPROVE")
    assert r.status_code == 409 and r.json()["error"]["code"] == "VEGAN_ANIMAL_PRESENT"
    assert r.json()["error"]["details"] == [{"avoid_item_id": ref["ai_milk"], "item_name": "Sữa"}]
    assert decide(client, version_id, "REJECT", "Khai thuần chay nhưng có sữa").json()["review_status"] == "REJECTED"


def test_vegetarian_with_milk_present_can_be_approved_p32(client, ref, shop, fake_ocr):
    _, h = shop
    _, version_id = submitted_version(client, h, ref, fake_ocr, diet_type="VEGETARIAN",
                                      avoid_statuses=mandatory_statuses(ref, milk="PRESENT"))
    assert decide(client, version_id, "APPROVE").json()["review_status"] == "APPROVED"


def test_label_conflict_only_warns_moderator_decides_p41(client, ref, shop, fake_ocr):
    _, h = shop
    product = create_product(client, h, ref)
    version_id = product["latest_version"]["version_id"]
    add_label_photos(client, h, version_id, fake_ocr, ingredients="Thành phần: bột mì, đường, bơ, bột sữa, đậu phộng")
    client.post(f"/sellers/me/versions/{version_id}/submit", headers=h)
    item = client.get("/staff/product-versions", headers=staff_headers(client)).json()[0]
    assert item["conflict_flag"] is True
    detail = client.get(f"/staff/product-versions/{version_id}", headers=staff_headers(client)).json()
    assert detail["label_check"]["avoid_conflicts"][0]["item_name"] == "Sữa"
    assert detail["approval_blocks"] == []  # a warning, not a block
    assert decide(client, version_id, "REJECT", "Nhãn ghi bột sữa").json()["review_status"] == "REJECTED"


def test_decision_only_on_the_current_pending_version(client, session, ref, shop, fake_ocr):
    _, h = shop
    product_id, v1 = submitted_version(client, h, ref, fake_ocr)
    v2 = _new_version(client, h, product_id)
    r = decide(client, v1, "APPROVE")
    assert r.status_code == 409 and r.json()["error"]["code"] == "VERSION_NOT_PENDING"
    assert r.json()["error"]["details"] == {"review_status": "SUPERSEDED", "current_pending_version_id": v2}
    assert decide(client, v2, "REJECT").status_code == 200
    assert decide(client, v2, "APPROVE").json()["error"]["code"] == "VERSION_NOT_PENDING"


def test_approving_a_new_version_supersedes_the_old_approved_one(client, session, ref, shop, fake_ocr):
    _, h = shop
    product_id, v1 = submitted_version(client, h, ref, fake_ocr)
    decide(client, v1, "APPROVE")
    v2 = _new_version(client, h, product_id, ingredients_text="Nước, đậu nành, muối, đường, nấm hương")
    assert _statuses(session, product_id) == {1: "APPROVED", 2: "PENDING"}
    detail = decide(client, v2, "APPROVE").json()
    assert _statuses(session, product_id) == {1: "SUPERSEDED", 2: "APPROVED"}
    assert detail["previous_approved_version_id"] is None
    actions = [a.action for a in session.scalars(select(AuditLog).where(AuditLog.entity_name == "PRODUCT_VERSION",
                                                                        AuditLog.entity_id == str(v1)))]
    assert "SUPERSEDE" in actions


def test_rejected_version_stays_and_seller_may_try_again(client, session, ref, shop, fake_ocr):
    _, h = shop
    product_id, v1 = submitted_version(client, h, ref, fake_ocr)
    decide(client, v1, "REJECT")
    v2 = _new_version(client, h, product_id)
    assert _statuses(session, product_id) == {1: "REJECTED", 2: "PENDING"}
    assert decide(client, v2, "APPROVE").status_code == 200


def test_approve_rechecks_seller_status_and_scope(client, session, ref, shop, fake_ocr):
    """#29: APPROVE is refused when the shop is no longer ACTIVE or the category no longer GRANTED;
    REQUEST_MORE and REJECT stay possible."""
    seller_id, h = shop
    _, v1 = submitted_version(client, h, ref, fake_ocr)
    _, v2 = submitted_version(client, h, ref, fake_ocr, product_name="Tương ớt")
    session.execute(update(Seller).where(Seller.seller_id == seller_id).values(selling_status="TEMP_SUSPENDED"))
    session.commit()
    assert decide(client, v1, "APPROVE").json()["error"]["code"] == "SELLER_NOT_ACTIVE"
    assert decide(client, v1, "REQUEST_MORE").status_code == 200
    session.execute(update(Seller).where(Seller.seller_id == seller_id).values(selling_status="ACTIVE"))
    session.execute(update(SellerScope).where(SellerScope.category_id == ref["cat_sauce"]).values(scope_status="REFUSED"))
    session.commit()
    assert decide(client, v2, "APPROVE").json()["error"]["code"] == "CATEGORY_NOT_GRANTED"
    assert decide(client, v2, "REJECT").status_code == 200


def test_the_detail_says_why_each_product_paper_blocks_approval(client, session, ref, shop, fake_ocr):
    """QA Q12: unchecked, invalid and absent papers all read "Còn thiếu"."""
    _, h = shop
    _, version_id = submitted_version(client, h, ref, fake_ocr, category="cat_snack", product_name="Bánh quy")
    mod = staff_headers(client)

    def states():
        return [n["state"] for n in client.get(f"/staff/product-versions/{version_id}", headers=mod).json()["document_needs"]]
    assert states() == ["NOT_SUBMITTED"]
    needed = client.get(f"/staff/product-versions/{version_id}", headers=mod).json()["document_needs"][0]["doc_type_id"]
    document_id = upload_product_doc(client, h, needed, date.today() + timedelta(days=90)).json()["document_id"]
    session.add(VersionDocument(version_id=version_id, document_id=document_id, linked_at=clock.now()))
    session.commit()
    assert states() == ["UNCHECKED"]
    client.post(f"/staff/documents/{document_id}/check", headers=mod, json={"result": "INVALID", "reason": "Khác thành phần trên nhãn"})
    assert states() == ["INVALID"]
    shown = client.get(f"/staff/product-versions/{version_id}", headers=mod).json()["documents"]
    assert [d["check_reason"] for d in shown] == ["Khác thành phần trên nhãn"]
