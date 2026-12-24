"""UC02 seller side: drafts, label photos with OCR, product documents, submission (§8, B1,
Decisions 2026-12-15 #21, #22, #26–#28), and UC04 price / hide (audit)."""

from datetime import date, timedelta

import pytest
from sqlalchemy import select, update

from app.models import AuditLog, OcrField, ProductVersion, Seller, VersionAvoidStatus, VersionImage
from tests.factories import PASSWORD, login, register_seller
from tests.product_factories import (
    INGREDIENTS_TEXT,
    active_seller,
    add_label_photos,
    content,
    create_product,
    mandatory_statuses,
    product_reference,
    submitted_version,
    upload_image,
    upload_product_doc,
)


@pytest.fixture
def ref(session):
    return product_reference(session)


@pytest.fixture
def shop(client, session, ref):
    return active_seller(client, session, ref)


def _submit(client, h, version_id):
    return client.post(f"/sellers/me/versions/{version_id}/submit", headers=h)


# --- reference ---------------------------------------------------------------------------------

def test_avoid_items_are_public_and_only_active(client, ref):
    r = client.get("/avoid-items")
    assert r.status_code == 200
    names = [i["item_name"] for i in r.json()]
    assert names == ["Trứng", "Sữa", "Mật ong", "Hành", "Đậu phộng"]
    assert r.json()[0] == {"avoid_item_id": ref["ai_egg"], "item_name": "Trứng", "is_animal_product": True, "is_mandatory": True}


# --- create and read ---------------------------------------------------------------------------

def test_create_product_makes_version_1_draft_with_declarations_and_audit(client, session, ref, shop):
    seller_id, h = shop
    body = create_product(client, h, ref, price=32000)
    assert body["current_price"] == 32000 and body["category"]["category_name"] == "Gia vị và nước chấm"
    assert body["latest_version"]["version_no"] == 1 and body["latest_version"]["review_status"] == "DRAFT"
    assert body["latest_version"]["submitted_at"] is None
    assert body["is_purchasable"] is False and "LATEST_VERSION_NOT_APPROVED" in body["purchase_blocks"]
    version = client.get(f"/sellers/me/versions/{body['latest_version']['version_id']}", headers=h).json()
    assert [(a["item_name"], a["status"]) for a in version["avoid_statuses"]] == [
        ("Trứng", "ABSENT"), ("Sữa", "ABSENT"), ("Mật ong", "ABSENT"), ("Hành", "ABSENT")]
    assert version["missing_avoid_items"] == []
    actions = {(a.entity_name, a.action) for a in session.scalars(select(AuditLog).where(AuditLog.seller_id == seller_id))}
    assert {("PRODUCT", "CREATE"), ("PRODUCT_VERSION", "CREATE_DRAFT")} <= actions


def test_pending_seller_may_create_drafts_but_not_submit(client, session, ref, fake_ocr):
    register_seller(client, ref)  # PENDING
    h = login(client, "seller", "shop@example.com")
    product = create_product(client, h, ref)
    version_id = product["latest_version"]["version_id"]
    add_label_photos(client, h, version_id, fake_ocr)
    r = _submit(client, h, version_id)
    assert r.status_code == 409 and r.json()["error"]["code"] == "SELLER_NOT_ACTIVE"


def test_category_must_be_granted_to_submit(client, session, ref, fake_ocr):
    _, h = active_seller(client, session, ref, grant=("cat_sauce",))
    product = create_product(client, h, ref, category="cat_snack")
    version_id = product["latest_version"]["version_id"]
    add_label_photos(client, h, version_id, fake_ocr)
    r = _submit(client, h, version_id)
    assert r.status_code == 409 and r.json()["error"]["code"] == "CATEGORY_NOT_GRANTED"


@pytest.mark.parametrize("payload,code", [
    ({"category_id": 999}, "UNKNOWN_CATEGORY"),
    ({"version": {"avoid_statuses": [{"avoid_item_id": 999, "status": "ABSENT"}]}}, "UNKNOWN_AVOID_ITEM"),
    ({"current_price": 0}, "VALIDATION_ERROR"),
    ({"version": {"diet_type": "KETO"}}, "VALIDATION_ERROR"),
    ({"version": {"barcode": "12AB"}}, "VALIDATION_ERROR"),
])
def test_create_product_rejects_bad_input(client, ref, shop, payload, code):
    _, h = shop
    body = {"category_id": ref["cat_sauce"], "current_price": 1000, "version": content(ref)}
    for k, v in payload.items():
        body[k] = {**body[k], **v} if isinstance(v, dict) else v
    r = client.post("/sellers/me/products", headers=h, json=body)
    assert r.status_code == 422 and r.json()["error"]["code"] == code


def test_inactive_avoid_item_cannot_be_declared(client, ref, shop):
    _, h = shop
    r = client.post("/sellers/me/products", headers=h, json={
        "category_id": ref["cat_sauce"], "current_price": 1000,
        "version": content(ref, avoid_statuses=[{"avoid_item_id": ref["ai_retired"], "status": "ABSENT"}])})
    assert r.status_code == 422 and r.json()["error"]["code"] == "UNKNOWN_AVOID_ITEM"


def test_other_sellers_products_look_missing(client, session, ref, shop, fake_ocr):
    _, h = shop
    product = create_product(client, h, ref)
    version_id = product["latest_version"]["version_id"]
    _, other = active_seller(client, session, ref, email="other@example.com", shop_name="Shop Khác", tax_code="0399999999")
    assert client.get(f"/sellers/me/products/{product['product_id']}", headers=other).json()["error"]["code"] == "PRODUCT_NOT_FOUND"
    assert client.get(f"/sellers/me/versions/{version_id}", headers=other).json()["error"]["code"] == "VERSION_NOT_FOUND"
    r = client.patch(f"/sellers/me/versions/{version_id}", headers=other, json={"product_name": "X"})
    assert r.status_code == 404
    r = upload_image(client, other, version_id, "FRONT", fake_ocr.image("x"))
    assert r.status_code == 404 and fake_ocr.calls == 0  # 404 before OCR runs
    assert client.get("/sellers/me/products", headers=other).json() == []


def test_buyer_or_staff_token_cannot_use_seller_product_endpoints(client, ref):
    client.post("/buyers", json={"full_name": "An", "email": "b@example.com", "phone": "0901234567", "password": PASSWORD})
    for h in (login(client, "buyer", "b@example.com"), login(client, "staff", "mod@san.vn")):
        r = client.get("/sellers/me/products", headers=h)
        assert r.status_code == 403 and r.json()["error"]["code"] == "WRONG_ACCOUNT_KIND"


# --- editing a draft ---------------------------------------------------------------------------

def test_draft_edit_changes_only_given_fields_and_upserts_declarations(client, ref, shop):
    _, h = shop
    version_id = create_product(client, h, ref)["latest_version"]["version_id"]
    r = client.patch(f"/sellers/me/versions/{version_id}", headers=h, json={
        "product_name": "Nước tương nấm hương", "avoid_statuses": [{"avoid_item_id": ref["ai_peanut"], "status": "MAY_CONTAIN"},
                                                                  {"avoid_item_id": ref["ai_onion"], "status": "UNKNOWN"}]})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["product_name"] == "Nước tương nấm hương" and body["pack_size"] == "500 ml"
    assert {a["item_name"]: a["status"] for a in body["avoid_statuses"]} == {
        "Trứng": "ABSENT", "Sữa": "ABSENT", "Mật ong": "ABSENT", "Hành": "UNKNOWN", "Đậu phộng": "MAY_CONTAIN"}


def test_required_fields_cannot_be_cleared(client, ref, shop):
    _, h = shop
    version_id = create_product(client, h, ref)["latest_version"]["version_id"]
    r = client.patch(f"/sellers/me/versions/{version_id}", headers=h, json={"manufacturer": None})
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"
    r = client.patch(f"/sellers/me/versions/{version_id}", headers=h, json={"brand": None})
    assert r.status_code == 200 and r.json()["brand"] is None


def test_unknown_fields_are_refused(client, ref, shop):
    _, h = shop
    product = create_product(client, h, ref)
    r = client.patch(f"/sellers/me/products/{product['product_id']}", headers=h, json={"created_at": "2026-01-01"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"


def test_submitted_version_cannot_be_edited(client, ref, shop, fake_ocr):
    _, h = shop
    _, version_id = submitted_version(client, h, ref, fake_ocr)
    r = client.patch(f"/sellers/me/versions/{version_id}", headers=h, json={"product_name": "Khác"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "VERSION_NOT_DRAFT"
    assert _submit(client, h, version_id).json()["error"]["code"] == "VERSION_NOT_DRAFT"


# --- photos and OCR ----------------------------------------------------------------------------

def test_image_upload_runs_ocr_and_stores_fields(client, session, ref, shop, fake_ocr):
    _, h = shop
    version_id = create_product(client, h, ref)["latest_version"]["version_id"]
    r = upload_image(client, h, version_id, "INGREDIENTS", fake_ocr.image(INGREDIENTS_TEXT))
    assert r.status_code == 201, r.text
    image = r.json()["images"][0]
    assert image["face"] == "INGREDIENTS" and image["file_url"].startswith("/files/labels/")
    assert "Thành phần" in image["ocr_text"]
    fields = {f["field_name"]: f for f in image["ocr_fields"]}
    assert fields["INGREDIENTS"]["read_status"] == "READ" and fields["INGREDIENTS"]["box_w"] > 0
    assert fields["WARNING"]["read_value"] == "Chứa đậu nành"
    assert session.scalar(select(VersionImage.image_vector)) is None  # Decision #13


def test_without_ocr_engine_fields_are_unreadable(client, ref, shop):
    _, h = shop
    version_id = create_product(client, h, ref)["latest_version"]["version_id"]
    r = upload_image(client, h, version_id, "FRONT", b"\x89PNG\r\n\x1a\nreal-looking")
    assert r.status_code == 201
    image = r.json()["images"][0]
    assert image["ocr_text"] is None
    assert {(f["field_name"], f["read_status"]) for f in image["ocr_fields"]} == {
        ("NAME", "UNREADABLE"), ("BRAND", "UNREADABLE"), ("PACK_SIZE", "UNREADABLE"), ("VEGAN_CLAIM", "UNREADABLE")}


def test_label_photo_must_be_an_image(client, ref, shop):
    _, h = shop
    version_id = create_product(client, h, ref)["latest_version"]["version_id"]
    r = upload_image(client, h, version_id, "FRONT", b"%PDF-1.4", content_type="application/pdf")
    assert r.status_code == 422 and r.json()["error"]["code"] == "BAD_FILE_TYPE"
    r = upload_image(client, h, version_id, "SIDE", b"\x89PNG")
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"


def test_remove_image_from_draft(client, session, ref, shop, fake_ocr):
    _, h = shop
    version_id = create_product(client, h, ref)["latest_version"]["version_id"]
    body = add_label_photos(client, h, version_id, fake_ocr)
    image_id = body["images"][0]["image_id"]
    r = client.delete(f"/sellers/me/versions/{version_id}/images/{image_id}", headers=h)
    assert r.status_code == 200 and [i["face"] for i in r.json()["images"]] == ["INGREDIENTS"]
    assert session.scalar(select(OcrField).where(OcrField.image_id == image_id)) is None
    r = client.delete(f"/sellers/me/versions/{version_id}/images/{image_id}", headers=h)
    assert r.status_code == 404 and r.json()["error"]["code"] == "IMAGE_NOT_FOUND"


def test_label_conflict_milk_on_label_declared_absent_p41(client, session, ref, shop, fake_ocr):
    """docs/demo-data p41: declared VEGAN, label says "bột sữa" → warning only, still submittable."""
    _, h = shop
    version_id = create_product(client, h, ref, category="cat_sauce")["latest_version"]["version_id"]
    body = add_label_photos(client, h, version_id, fake_ocr, front="CÔ BA\nBánh quy bơ đậu phộng thuần chay\n180 g\nTHUẦN CHAY",
                            ingredients="Thành phần: bột mì, đường, bơ, bột sữa, đậu phộng, bột nở. Chứa lúa mì, sữa, đậu phộng.")
    assert body["conflict_flag"] is True
    assert body["label_check"]["avoid_conflicts"] == [
        {"avoid_item_id": ref["ai_milk"], "item_name": "Sữa", "declared": "ABSENT", "keywords": ["sữa"]}]
    assert {a["item_name"]: a["label_conflict"] for a in body["avoid_statuses"]}["Sữa"] is True
    r = _submit(client, h, version_id)
    assert r.status_code == 200 and r.json()["review_status"] == "PENDING" and r.json()["conflict_flag"] is True


def test_conflict_clears_when_declaration_is_corrected(client, ref, shop, fake_ocr):
    _, h = shop
    version_id = create_product(client, h, ref)["latest_version"]["version_id"]
    add_label_photos(client, h, version_id, fake_ocr, ingredients="Thành phần: bột mì, trứng gà")
    r = client.patch(f"/sellers/me/versions/{version_id}", headers=h, json={
        "diet_type": "VEGETARIAN", "avoid_statuses": [{"avoid_item_id": ref["ai_egg"], "status": "PRESENT"}]})
    assert r.json()["conflict_flag"] is False and r.json()["label_check"]["avoid_conflicts"] == []


def test_vegetarian_claim_on_vegan_declaration_is_flagged(client, ref, shop, fake_ocr):
    _, h = shop
    version_id = create_product(client, h, ref)["latest_version"]["version_id"]
    body = add_label_photos(client, h, version_id, fake_ocr, front="CHAY AN\nMì chay\n75 g\nChay trứng sữa")
    assert body["conflict_flag"] is True and body["label_check"]["vegetarian_claims"] == ["chay trứng sữa"]


def test_plant_milk_is_not_a_conflict_p28(client, ref, shop, fake_ocr):
    _, h = shop
    version_id = create_product(client, h, ref, product_name="Sữa đậu nành")["latest_version"]["version_id"]
    body = add_label_photos(client, h, version_id, fake_ocr, front="Sữa đậu nành\n1 l",
                            ingredients="Thành phần: nước, sữa đậu nành, đường")
    assert body["conflict_flag"] is False


# --- submission ---------------------------------------------------------------------------------

def test_submission_needs_front_and_ingredients_photos(client, ref, shop, fake_ocr):
    _, h = shop
    version_id = create_product(client, h, ref)["latest_version"]["version_id"]
    r = _submit(client, h, version_id)
    assert r.status_code == 422 and r.json()["error"] == {
        "code": "MISSING_LABEL_PHOTOS", "message": r.json()["error"]["message"], "details": {"missing_faces": ["FRONT", "INGREDIENTS"]}}
    upload_image(client, h, version_id, "FRONT", fake_ocr.image("a"))
    assert _submit(client, h, version_id).json()["error"]["details"] == {"missing_faces": ["INGREDIENTS"]}


def test_submission_needs_every_active_mandatory_avoid_item(client, ref, shop, fake_ocr):
    _, h = shop
    statuses = [s for s in mandatory_statuses(ref) if s["avoid_item_id"] != ref["ai_onion"]]
    version_id = create_product(client, h, ref, avoid_statuses=statuses)["latest_version"]["version_id"]
    add_label_photos(client, h, version_id, fake_ocr)
    r = _submit(client, h, version_id)
    assert r.status_code == 422 and r.json()["error"]["code"] == "MISSING_AVOID_DECLARATIONS"
    assert r.json()["error"]["details"] == [{"avoid_item_id": ref["ai_onion"], "item_name": "Hành"}]  # not the inactive item


def test_submission_lists_missing_documents_but_is_not_blocked(client, session, ref, shop, fake_ocr):
    """Decision A: a version can be submitted without every mandatory document."""
    seller_id, h = shop
    product_id, version_id = submitted_version(client, h, ref, fake_ocr, category="cat_snack")
    body = client.get(f"/sellers/me/versions/{version_id}", headers=h).json()
    assert body["review_status"] == "PENDING" and body["submitted_at"].endswith("+07:00")
    assert body["missing_document_types"] == [{"doc_type_id": ref["dt_test_report"], "type_name": "Phiếu kết quả kiểm nghiệm"}]
    log = session.scalars(select(AuditLog).where(AuditLog.entity_name == "PRODUCT_VERSION", AuditLog.action == "SUBMIT")).one()
    assert log.seller_id == seller_id and str(ref["dt_test_report"]) in log.new_value


def test_new_draft_copies_latest_version_and_only_one_draft_at_a_time(client, session, ref, shop, fake_ocr):
    _, h = shop
    product_id, v1 = submitted_version(client, h, ref, fake_ocr)
    r = client.post(f"/sellers/me/products/{product_id}/versions", headers=h)
    assert r.status_code == 201, r.text
    v2 = r.json()
    assert v2["version_no"] == 2 and v2["review_status"] == "DRAFT" and v2["product_name"] == "Nước tương nấm"
    assert [i["face"] for i in v2["images"]] == ["FRONT", "INGREDIENTS"]
    assert all(i["ocr_fields"] for i in v2["images"])
    assert len(v2["avoid_statuses"]) == 4
    r = client.post(f"/sellers/me/products/{product_id}/versions", headers=h)
    assert r.status_code == 409 and r.json()["error"] == {
        "code": "DRAFT_EXISTS", "message": r.json()["error"]["message"], "details": {"version_id": v2["version_id"]}}


def test_resubmitting_while_pending_supersedes_the_older_version(client, session, ref, shop, fake_ocr):
    _, h = shop
    product_id, v1 = submitted_version(client, h, ref, fake_ocr)
    v2 = client.post(f"/sellers/me/products/{product_id}/versions", headers=h).json()["version_id"]
    assert _submit(client, h, v2).status_code == 200
    statuses = dict(session.execute(select(ProductVersion.version_no, ProductVersion.review_status)
                                    .where(ProductVersion.product_id == product_id)).all())
    assert statuses == {1: "SUPERSEDED", 2: "PENDING"}


# --- product documents ---------------------------------------------------------------------------

def test_product_document_upload_and_link(client, session, ref, shop):
    _, h = shop
    version_id = create_product(client, h, ref, category="cat_snack")["latest_version"]["version_id"]
    r = upload_product_doc(client, h, ref["dt_test_report"], expiry=date.today() + timedelta(days=100))
    assert r.status_code == 201, r.text
    document = r.json()
    assert document["application_id"] is None and document["check_status"] == "UNCHECKED"
    r = client.put(f"/sellers/me/versions/{version_id}/documents", headers=h, json={"document_ids": [document["document_id"]]})
    assert r.status_code == 200
    assert [d["document_id"] for d in r.json()["documents"]] == [document["document_id"]]
    assert r.json()["missing_document_types"] == []  # UNCHECKED counts at submission
    r = client.put(f"/sellers/me/versions/{version_id}/documents", headers=h, json={"document_ids": []})
    assert r.json()["documents"] == [] and len(r.json()["missing_document_types"]) == 1


@pytest.mark.parametrize("key,expiry,code", [
    ("dt_household", None, "WRONG_DOCUMENT_KIND"),  # a seller document type
    ("dt_test_report", None, "EXPIRY_REQUIRED"),
    ("missing", None, "UNKNOWN_DOCUMENT_TYPE"),
    ("dt_test_report", date(2020, 1, 1), "EXPIRY_BEFORE_ISSUE"),
])
def test_product_document_validation(client, ref, shop, key, expiry, code):
    _, h = shop
    r = upload_product_doc(client, h, ref.get(key, 999), expiry=expiry)
    assert r.status_code == 422 and r.json()["error"]["code"] == code


def test_only_own_product_documents_can_be_linked(client, session, ref, shop):
    seller_id, h = shop
    version_id = create_product(client, h, ref)["latest_version"]["version_id"]
    seller_doc = client.get("/sellers/me/documents", headers=h).json()[0]["document_id"]
    r = client.put(f"/sellers/me/versions/{version_id}/documents", headers=h, json={"document_ids": [seller_doc]})
    assert r.status_code == 422 and r.json()["error"]["code"] == "WRONG_DOCUMENT_KIND"
    r = client.put(f"/sellers/me/versions/{version_id}/documents", headers=h, json={"document_ids": [999]})
    assert r.status_code == 404 and r.json()["error"]["code"] == "DOCUMENT_NOT_FOUND"


def test_seller_can_download_own_label_photo_and_others_cannot(client, session, ref, shop, fake_ocr):
    _, h = shop
    version_id = create_product(client, h, ref)["latest_version"]["version_id"]
    image_id = add_label_photos(client, h, version_id, fake_ocr)["images"][0]["image_id"]
    r = client.get(f"/product-images/{image_id}/file", headers=h)
    assert r.status_code == 200 and r.headers["content-type"] == "image/png" and r.content.startswith(b"\x89PNG")
    _, other = active_seller(client, session, ref, email="other@example.com", shop_name="Shop Khác", tax_code="0399999999")
    assert client.get(f"/product-images/{image_id}/file", headers=other).json()["error"]["code"] == "IMAGE_NOT_FOUND"
    assert client.get(f"/product-images/{image_id}/file").status_code == 401
    assert client.get(f"/product-images/{image_id}/file", headers=login(client, "staff", "mod@san.vn")).status_code == 200
    r = client.get(f"/product-images/{image_id}/file", headers=login(client, "staff", "sp@san.vn"))
    assert r.status_code == 403 and r.json()["error"]["code"] == "PERMISSION_DENIED"


# --- price and hide (UC04) ------------------------------------------------------------------------

def test_price_change_is_audited_and_needs_no_review(client, session, ref, shop):
    seller_id, h = shop
    product = create_product(client, h, ref, price=32000)
    r = client.patch(f"/sellers/me/products/{product['product_id']}", headers=h, json={"current_price": 35000})
    assert r.status_code == 200 and r.json()["current_price"] == 35000
    assert r.json()["latest_version"]["version_no"] == 1  # no new version
    log = session.scalars(select(AuditLog).where(AuditLog.action == "PRICE_CHANGE")).one()
    assert (log.seller_id, log.old_value, log.new_value) == (seller_id, '{"current_price": 32000}', '{"current_price": 35000}')
    r = client.patch(f"/sellers/me/products/{product['product_id']}", headers=h, json={"current_price": -1})
    assert r.status_code == 422


def test_seller_hide_and_show(client, session, ref, shop):
    _, h = shop
    product_id = create_product(client, h, ref)["product_id"]
    r = client.patch(f"/sellers/me/products/{product_id}", headers=h, json={"seller_hidden": True})
    assert r.json()["seller_hidden"] is True and "SELLER_HIDDEN" in r.json()["purchase_blocks"]
    r = client.patch(f"/sellers/me/products/{product_id}", headers=h, json={"seller_hidden": False})
    assert r.json()["seller_hidden"] is False
    actions = [a.action for a in session.scalars(select(AuditLog).where(AuditLog.entity_name == "PRODUCT")
                                                 .order_by(AuditLog.log_id))]
    assert actions[-2:] == ["SELLER_HIDE", "SELLER_SHOW"]


# --- seller status (#28) ------------------------------------------------------------------------

def test_suspended_seller_can_only_read(client, session, ref, shop, fake_ocr):
    seller_id, h = shop
    product = create_product(client, h, ref)
    product_id, version_id = product["product_id"], product["latest_version"]["version_id"]
    batch = client.post(f"/sellers/me/products/{product_id}/batches", headers=h,
                        json={"batch_code": "L1", "expiry_date": "2027-12-31", "quantity_on_hand": 5}).json()
    session.execute(update(Seller).where(Seller.seller_id == seller_id).values(selling_status="SUSPENDED"))
    session.commit()
    writes = [
        client.post("/sellers/me/products", headers=h, json={"category_id": ref["cat_sauce"], "current_price": 1, "version": content(ref)}),
        client.patch(f"/sellers/me/products/{product_id}", headers=h, json={"current_price": 1}),
        client.patch(f"/sellers/me/versions/{version_id}", headers=h, json={"product_name": "X"}),
        upload_image(client, h, version_id, "FRONT", fake_ocr.image("x")),
        client.put(f"/sellers/me/versions/{version_id}/documents", headers=h, json={"document_ids": []}),
        upload_product_doc(client, h, ref["dt_product"]),
        _submit(client, h, version_id),
        client.post(f"/sellers/me/products/{product_id}/batches", headers=h,
                    json={"batch_code": "L2", "expiry_date": "2027-12-31", "quantity_on_hand": 5}),
        client.patch(f"/sellers/me/batches/{batch['batch_id']}", headers=h, json={"quantity_on_hand": 1}),
    ]
    assert [(r.status_code, r.json()["error"]["code"]) for r in writes] == [(403, "SELLER_SUSPENDED")] * len(writes)
    assert client.get(f"/sellers/me/products/{product_id}", headers=h).status_code == 200
    assert client.get(f"/sellers/me/versions/{version_id}", headers=h).status_code == 200


@pytest.mark.parametrize("status", ["TEMP_SUSPENDED", "REJECTED"])
def test_temp_suspended_or_rejected_seller_may_edit_but_not_submit(client, session, ref, shop, fake_ocr, status):
    seller_id, h = shop
    version_id = create_product(client, h, ref)["latest_version"]["version_id"]
    add_label_photos(client, h, version_id, fake_ocr)
    session.execute(update(Seller).where(Seller.seller_id == seller_id).values(selling_status=status))
    session.commit()
    assert client.patch(f"/sellers/me/versions/{version_id}", headers=h, json={"product_name": "Y"}).status_code == 200
    r = _submit(client, h, version_id)
    assert r.status_code == 409 and r.json()["error"]["code"] == "SELLER_NOT_ACTIVE"
    assert session.scalars(select(VersionAvoidStatus)).first() is not None


def test_the_list_names_the_photo_to_show(client, session, fake_ocr):
    """Product photo, else front label, else nothing (the page shows a neutral placeholder)."""
    from tests.product_factories import active_seller, create_product, product_reference, upload_image
    ref = product_reference(session)
    _, h = active_seller(client, session, ref)
    version_id = create_product(client, h, ref)["latest_version"]["version_id"]
    shown = lambda: client.get("/sellers/me/products", headers=h).json()[0]["thumbnail_image_id"]  # noqa: E731
    assert shown() is None
    front = upload_image(client, h, version_id, "FRONT", fake_ocr.image("Mặt trước")).json()["images"][0]["image_id"]
    assert shown() == front
    images = upload_image(client, h, version_id, "OTHER", fake_ocr.image("Ảnh sản phẩm")).json()["images"]
    assert shown() == next(i["image_id"] for i in images if i["face"] == "OTHER")
