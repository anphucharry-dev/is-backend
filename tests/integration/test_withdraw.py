"""Owner's rules of 2026-12-24: "Rút lại để sửa" (PENDING -> SUPERSEDED by the seller), changing the category before the
first approval, and correcting a batch that no order has touched."""

import json
from datetime import date, timedelta

import pytest
from sqlalchemy import select, text

from app.core import clock
from app.models import AuditLog, Document, OcrField, Product, ProductVersion, Seller, StockReservation, VersionImage
from tests.product_factories import (
    active_seller,
    add_label_photos,
    create_product,
    decide,
    product_reference,
    staff_headers,
    submitted_version,
    valid_product_doc,
)

FUTURE = (date.today() + timedelta(days=120)).isoformat()


@pytest.fixture
def ref(session):
    return product_reference(session)


@pytest.fixture
def shop(client, session, ref):
    return active_seller(client, session, ref)


def withdraw(client, h, version_id):
    return client.post(f"/sellers/me/versions/{version_id}/withdraw", headers=h)


def code(r, status):
    assert r.status_code == status, r.text
    return r.json()["error"]["code"]


def statuses(client, h, product_id):
    return [(v["version_no"], v["review_status"]) for v in client.get(f"/sellers/me/products/{product_id}", headers=h).json()["versions"]]


def test_withdraw_edit_resubmit_approve(client, session, ref, shop, fake_ocr):
    seller_id, h = shop
    pid, v1 = submitted_version(client, h, ref, fake_ocr)
    r = withdraw(client, h, v1)
    assert r.status_code == 201, r.text
    draft = r.json()
    assert (draft["review_status"], draft["version_no"], draft["product_id"]) == ("DRAFT", 2, pid)
    old = client.get(f"/sellers/me/versions/{v1}", headers=h).json()
    assert old["review_status"] == "SUPERSEDED" and old["submitted_at"]
    for f in ("product_name", "ingredients_text", "warnings_text", "avoid_statuses", "barcode"):
        assert draft[f] == old[f]
    assert [i["face"] for i in draft["images"]] == ["FRONT", "INGREDIENTS"] and all(i["ocr_fields"] for i in draft["images"])
    row = session.scalars(select(AuditLog).where(AuditLog.entity_name == "PRODUCT_VERSION", AuditLog.action == "WITHDRAW")).one()
    assert (row.entity_id, row.seller_id) == (str(v1), seller_id)
    assert json.loads(row.old_value) == {"review_status": "PENDING"} and json.loads(row.new_value)["review_status"] == "SUPERSEDED"

    v2 = draft["version_id"]
    assert client.patch(f"/sellers/me/versions/{v2}", headers=h, json={"origin": "Lâm Đồng"}).status_code == 200
    assert client.get(f"/sellers/me/versions/{v1}", headers=h).json()["origin"] == "Việt Nam"  # what was submitted stays as it was
    assert client.post(f"/sellers/me/versions/{v2}/submit", headers=h).json()["review_status"] == "PENDING"
    assert decide(client, v2, "APPROVE").status_code == 200
    assert statuses(client, h, pid) == [(2, "APPROVED"), (1, "SUPERSEDED")]


def test_moderator_with_the_old_page_open(client, ref, shop, fake_ocr):
    _, h = shop
    _, v1 = submitted_version(client, h, ref, fake_ocr)
    mod = staff_headers(client)
    assert client.get(f"/staff/product-versions/{v1}", headers=mod).json()["withdrawn_at"] is None
    v2 = withdraw(client, h, v1).json()["version_id"]
    for decision in ("APPROVE", "REQUEST_MORE", "REJECT"):
        assert code(decide(client, v1, decision), 409) == "VERSION_WITHDRAWN"
    assert client.get("/staff/product-versions", headers=mod).json() == []
    seen = client.get(f"/staff/product-versions/{v1}", headers=mod).json()
    assert seen["withdrawn_at"] and seen["review_status"] == "SUPERSEDED" and seen["approval_blocks"] == []
    client.post(f"/sellers/me/versions/{v2}/submit", headers=h)
    assert [v["version_id"] for v in client.get("/staff/product-versions", headers=mod).json()] == [v2]
    r = decide(client, v1, "APPROVE")
    assert code(r, 409) == "VERSION_WITHDRAWN" and r.json()["error"]["details"]["current_pending_version_id"] == v2


@pytest.mark.parametrize("decision,status", [("APPROVE", "APPROVED"), ("REQUEST_MORE", "NEED_MORE"), ("REJECT", "REJECTED")])
def test_withdraw_after_the_decision_is_refused(client, ref, shop, fake_ocr, decision, status):
    _, h = shop
    pid, v1 = submitted_version(client, h, ref, fake_ocr)
    assert decide(client, v1, decision).status_code == 200
    r = withdraw(client, h, v1)
    assert code(r, 409) == "VERSION_NOT_WITHDRAWABLE" and r.json()["error"]["details"] == {"review_status": status}
    assert statuses(client, h, pid) == [(1, status)]


def test_withdraw_twice_or_a_draft_is_refused(client, ref, shop, fake_ocr):
    _, h = shop
    pid, v1 = submitted_version(client, h, ref, fake_ocr)
    v2 = withdraw(client, h, v1).json()["version_id"]
    assert code(withdraw(client, h, v1), 409) == code(withdraw(client, h, v2), 409) == "VERSION_NOT_WITHDRAWABLE"
    assert statuses(client, h, pid) == [(2, "DRAFT"), (1, "SUPERSEDED")]


def test_withdraw_with_a_draft_already_open_changes_nothing(client, session, ref, shop, fake_ocr):
    _, h = shop
    pid, v1 = submitted_version(client, h, ref, fake_ocr)
    assert client.post(f"/sellers/me/products/{pid}/versions", headers=h).status_code == 201
    assert code(withdraw(client, h, v1), 409) == "DRAFT_EXISTS"
    assert statuses(client, h, pid) == [(2, "DRAFT"), (1, "PENDING")]
    assert session.scalar(select(AuditLog.log_id).where(AuditLog.action == "WITHDRAW")) is None


def test_other_shop_and_suspended_shop(client, session, ref, shop, fake_ocr):
    seller_id, h = shop
    pid, v1 = submitted_version(client, h, ref, fake_ocr)
    _, other = active_seller(client, session, ref, email="other@example.com", shop_name="Shop Khác", tax_code="0399999999")
    assert code(withdraw(client, other, v1), 404) == "VERSION_NOT_FOUND"
    assert code(client.patch(f"/sellers/me/products/{pid}", headers=other, json={"category_id": ref["cat_snack"]}), 404) == "PRODUCT_NOT_FOUND"
    seller = session.get(Seller, seller_id)
    seller.selling_status = "SUSPENDED"
    session.commit()
    assert code(withdraw(client, h, v1), 403) == "SELLER_SUSPENDED"
    seller.selling_status = "TEMP_SUSPENDED"  # may prepare, may not submit (as for every draft)
    session.commit()
    v2 = withdraw(client, h, v1)
    assert v2.status_code == 201
    assert code(client.post(f"/sellers/me/versions/{v2.json()['version_id']}/submit", headers=h), 409) == "SELLER_NOT_ACTIVE"


def test_notes_and_photos_of_earlier_versions_follow(client, session, ref, shop, fake_ocr):
    _, h = shop
    pid, v1 = submitted_version(client, h, ref, fake_ocr)
    client.post(f"/staff/product-versions/{v1}/decision", headers=staff_headers(client), json={
        "decision": "REQUEST_MORE", "reason": "Xem ghi chú", "field_notes": [{"field": "origin", "note": "Ghi rõ tỉnh"}, {"field": "category", "note": "Sai ngành"}]})
    v2 = client.post(f"/sellers/me/products/{pid}/versions", headers=h).json()["version_id"]
    client.patch(f"/sellers/me/versions/{v2}", headers=h, json={"origin": "Lâm Đồng"})
    client.post(f"/sellers/me/versions/{v2}/submit", headers=h)
    draft = withdraw(client, h, v2).json()
    changed = {n["field"]: n["changed"] for n in draft["last_review"]["notes"]}
    assert changed == {"origin": True, "category": False}
    assert client.patch(f"/sellers/me/products/{pid}", headers=h, json={"category_id": ref["cat_snack"]}).status_code == 200
    body = client.get(f"/sellers/me/versions/{draft['version_id']}", headers=h).json()
    assert {n["field"]: n["changed"] for n in body["last_review"]["notes"]} == {"origin": True, "category": True}
    assert session.scalar(select(VersionImage.image_id).where(VersionImage.version_id == v2)) is not None
    assert session.scalar(select(OcrField.field_id).join(VersionImage, VersionImage.image_id == OcrField.image_id)
                          .where(VersionImage.version_id == draft["version_id"]).limit(1)) is not None


# --- category ---------------------------------------------------------------------------------------------------------

def move(client, h, pid, category_id):
    return client.patch(f"/sellers/me/products/{pid}", headers=h, json={"category_id": category_id})


def test_category_changes_before_the_first_approval_and_the_papers_follow(client, session, ref, shop, fake_ocr):
    _, h = shop
    p = create_product(client, h, ref)  # cat_sauce asks for no paper, cat_snack for a test report
    pid, v = p["product_id"], p["latest_version"]["version_id"]
    assert p["category_lock"] is None
    add_label_photos(client, h, v, fake_ocr)
    assert client.get(f"/sellers/me/versions/{v}", headers=h).json()["missing_document_types"] == []
    r = move(client, h, pid, ref["cat_snack"])
    assert r.status_code == 200 and r.json()["category"]["category_id"] == ref["cat_snack"]
    body = client.get(f"/sellers/me/versions/{v}", headers=h).json()
    assert [d["doc_type_id"] for d in body["missing_document_types"]] == [ref["dt_test_report"]]
    assert [(i["field"], i["severity"]) for i in body["field_issues"] if i["severity"] == "NEEDED"] == [(f"doc:{ref['dt_test_report']}", "NEEDED")]
    row = session.scalars(select(AuditLog).where(AuditLog.action == "CATEGORY_CHANGE")).one()
    assert json.loads(row.old_value) == {"category_id": ref["cat_sauce"]} and json.loads(row.new_value) == {"category_id": ref["cat_snack"]}
    client.post(f"/sellers/me/versions/{v}/submit", headers=h)
    assert code(decide(client, v, "APPROVE"), 409) == "MISSING_MANDATORY_DOCUMENTS"  # the new category's paper is asked for


def test_category_is_closed_while_pending_and_after_any_approval(client, session, ref, shop, fake_ocr):
    _, h = shop
    pid, v1 = submitted_version(client, h, ref, fake_ocr)
    assert client.get(f"/sellers/me/products/{pid}", headers=h).json()["category_lock"] == "PENDING"
    r = move(client, h, pid, ref["cat_snack"])
    assert code(r, 409) == "CATEGORY_LOCKED_PENDING"  # the moderator must decide on what they opened
    assert decide(client, v1, "APPROVE").status_code == 200
    v2 = client.post(f"/sellers/me/products/{pid}/versions", headers=h).json()["version_id"]
    assert code(move(client, h, pid, ref["cat_snack"]), 409) == "CATEGORY_LOCKED_APPROVED"
    client.post(f"/sellers/me/versions/{v2}/submit", headers=h)
    assert decide(client, v2, "APPROVE").status_code == 200  # v1 is SUPERSEDED now, the product was still approved once
    client.post(f"/sellers/me/products/{pid}/versions", headers=h)
    assert client.get(f"/sellers/me/products/{pid}", headers=h).json()["category_lock"] == "APPROVED"
    session.expire_all()
    assert session.get(Product, pid).category_id == ref["cat_sauce"]
    assert move(client, h, pid, ref["cat_sauce"]).status_code == 200  # the same category is no change


def test_category_must_be_granted(client, session, ref):
    _, h = active_seller(client, session, ref, grant=("cat_sauce",))
    pid = create_product(client, h, ref)["product_id"]
    assert code(move(client, h, pid, ref["cat_snack"]), 409) == "CATEGORY_NOT_GRANTED"
    assert code(move(client, h, pid, 999), 422) == "UNKNOWN_CATEGORY"


def test_refused_category_change_leaves_the_price_alone(client, ref, shop, fake_ocr):
    _, h = shop
    pid, _ = submitted_version(client, h, ref, fake_ocr)
    r = client.patch(f"/sellers/me/products/{pid}", headers=h, json={"category_id": ref["cat_snack"], "current_price": 99_000})
    assert r.status_code == 409 and client.get(f"/sellers/me/products/{pid}", headers=h).json()["current_price"] == 32_000


def test_price_guide(client, session, ref, shop):
    _, h = shop
    url = f"/sellers/me/price-guide?category_id={ref['cat_sauce']}"
    assert client.get(url, headers=h).json() == {"usual_price": None, "warn_above": 2_000_000}
    ids = [create_product(client, h, ref, price=30_000 + n * 1000)["product_id"] for n in range(6)]
    for v in session.scalars(select(ProductVersion)):
        v.review_status, v.submitted_at = "APPROVED", clock.now()
    session.commit()
    assert client.get(url, headers=h).json() == {"usual_price": 32_500, "warn_above": 162_500}
    assert client.get(f"{url}&product_id={ids[0]}", headers=h).json() == {"usual_price": 33_000, "warn_above": 165_000}
    assert client.get(url).status_code == 401


# --- batches ----------------------------------------------------------------------------------------------------------------

def batch(client, h, pid, name="AL01", expiry=FUTURE, qty=10):
    r = client.post(f"/sellers/me/products/{pid}/batches", headers=h, json={"batch_code": name, "expiry_date": expiry, "quantity_on_hand": qty})
    assert r.status_code == 201, r.text
    return r.json()


def reservation(session, batch_id, status):
    session.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
    session.add(StockReservation(line_id=7, batch_id=batch_id, quantity=2, status=status, reserved_at=clock.now()))
    session.commit()
    session.execute(text("SET FOREIGN_KEY_CHECKS = 1"))


def fix(client, h, batch_id, **body):
    return client.patch(f"/sellers/me/batches/{batch_id}", headers=h, json=body)


def test_untouched_batch_can_be_corrected(client, session, ref, shop):
    _, h = shop
    pid = create_product(client, h, ref)["product_id"]
    b = batch(client, h, pid)
    batch(client, h, pid, "AL02")
    assert b["correction_block"] is None
    r = fix(client, h, b["batch_id"], batch_code="AL01-2612", expiry_date="2027-06-30")
    assert r.status_code == 200 and (r.json()["batch_code"], r.json()["expiry_date"]) == ("AL01-2612", "2027-06-30")
    row = session.scalars(select(AuditLog).where(AuditLog.entity_name == "BATCH", AuditLog.action == "UPDATE")).one()
    assert json.loads(row.old_value) == {"batch_code": "AL01", "expiry_date": FUTURE}
    assert code(fix(client, h, b["batch_id"], batch_code="AL02"), 409) == "BATCH_CODE_TAKEN"
    assert code(fix(client, h, b["batch_id"], batch_code=" "), 422) == "VALIDATION_ERROR"


@pytest.mark.parametrize("status,block", [("RESERVED", "RESERVED"), ("FULFILLED", "ORDERED"), ("RELEASED", "ORDERED")])
def test_batch_in_an_order_keeps_its_code_and_date(client, session, ref, shop, status, block):
    _, h = shop
    pid = create_product(client, h, ref)["product_id"]
    b = batch(client, h, pid)
    reservation(session, b["batch_id"], status)
    for body in ({"batch_code": "X"}, {"expiry_date": "2027-06-30"}):
        r = fix(client, h, b["batch_id"], **body)
        assert code(r, 409) == "BATCH_IN_USE" and r.json()["error"]["details"] == {"correction_block": block}
    same = fix(client, h, b["batch_id"], quantity_on_hand=50, batch_code="AL01", expiry_date=FUTURE)  # nothing but the quantity changes
    assert same.status_code == 200 and same.json()["quantity_on_hand"] == 50 and same.json()["correction_block"] == block
    assert client.get(f"/sellers/me/products/{pid}", headers=h).json()["batches"][0]["correction_block"] == block


def test_expired_or_locked_batch_sells_nothing(client, session, ref, shop):
    from app.models import Batch
    _, h = shop
    pid = create_product(client, h, ref)["product_id"]
    old = batch(client, h, pid, expiry=(date.today() - timedelta(days=3)).isoformat())
    good = batch(client, h, pid, "AL02")
    assert (old["available_quantity"], old["sellable_quantity"], good["sellable_quantity"]) == (10, 0, 10)
    session.get(Batch, good["batch_id"]).is_locked = True
    session.commit()
    assert [b["sellable_quantity"] for b in client.get(f"/sellers/me/products/{pid}", headers=h).json()["batches"]] == [0, 0]


# --- non-vegetarian words, moderator's table ----------------------------------------------------------------------------------

def test_non_vegetarian_words_warn_both_sides_and_block_nothing(client, ref, shop, fake_ocr):
    _, h = shop
    _, v = submitted_version(client, h, ref, fake_ocr, ingredients_text="Nước, nước mắm, đậu nành")
    mod = staff_headers(client)
    seller_side = client.get(f"/sellers/me/versions/{v}", headers=h).json()["field_issues"]
    detail = client.get(f"/staff/product-versions/{v}", headers=mod).json()
    for issues in (seller_side, detail["field_issues"]):
        assert [(i["field"], i["severity"]) for i in issues if i["severity"] == "SERIOUS"] == [("ingredients_text", "SERIOUS")]
    assert client.get("/staff/product-versions", headers=mod).json()[0]["non_vegetarian_words"] == ["nước mắm"]
    assert detail["approval_blocks"] == [] and decide(client, v, "APPROVE").status_code == 200


def test_moderator_table_and_stale_flag(client, session, ref, shop, fake_ocr):
    _, h = shop
    p = create_product(client, h, ref, diet_type="VEGETARIAN")
    v = p["latest_version"]["version_id"]
    add_label_photos(client, h, v, fake_ocr, front="CÔ BA\nMứt gừng\n200 g\nCHAY (CÓ TRỨNG/SỮA/MẬT ONG)", ingredients="Thành phần: gừng, đường, mật ong")
    client.post(f"/sellers/me/versions/{v}/submit", headers=h)
    session.get(ProductVersion, v).conflict_flag = False  # as an older reading may have left it
    session.commit()
    mod = staff_headers(client)
    seen = {a["item_name"]: (a["label_reading"], a["label_words"], a["label_conflict"])
            for a in client.get(f"/staff/product-versions/{v}", headers=mod).json()["avoid_statuses"]}
    assert seen == {"Trứng": ("NOT_SEEN", [], False), "Sữa": ("NOT_SEEN", [], False), "Mật ong": ("SEEN", ["mật ong"], True), "Hành": ("NOT_SEEN", [], False)}
    assert client.get("/staff/product-versions", headers=mod).json()[0]["conflict_flag"] is True


def test_papers_stay_linked_through_a_withdrawal(client, session, ref, shop, fake_ocr):

    _, h = shop
    p = create_product(client, h, ref, category="cat_snack")
    v = p["latest_version"]["version_id"]
    doc = valid_product_doc(client, h, ref["dt_test_report"])
    client.put(f"/sellers/me/versions/{v}/documents", headers=h, json={"document_ids": [doc]})
    add_label_photos(client, h, v, fake_ocr)
    client.post(f"/sellers/me/versions/{v}/submit", headers=h)
    assert [d["document_id"] for d in withdraw(client, h, v).json()["documents"]] == [doc]
    assert session.get(Document, doc).check_status == "VALID"
