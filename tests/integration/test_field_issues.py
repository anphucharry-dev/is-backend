"""Field issues and moderator's field notes through the API (owner's request 2026-12-24)."""

import json
from datetime import date, timedelta

import pytest
from sqlalchemy import func, select

from app.models import AuditLog, ProductVersion
from tests.product_factories import (
    active_seller,
    add_label_photos,
    content,
    create_product,
    decide,
    mandatory_statuses,
    product_reference,
    staff_headers,
    submitted_version,
    upload_image,
    upload_product_doc,
    valid_product_doc,
)


@pytest.fixture
def ref(session):
    return product_reference(session)


@pytest.fixture
def shop(client, session, ref):
    return active_seller(client, session, ref)


def version(client, h, version_id):
    r = client.get(f"/sellers/me/versions/{version_id}", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def issues(body, field=None):
    return [(i["field"], i["severity"]) for i in body["field_issues"] if field in (None, i["field"])]


def refuse(client, version_id, notes, decision="REQUEST_MORE", reason="Xem ghi chú"):
    return client.post(f"/staff/product-versions/{version_id}/decision", headers=staff_headers(client),
                       json={"decision": decision, "reason": reason, "field_notes": [{"field": f, "note": n} for f, n in notes]})


def check(client, h, version_id, body):
    body = {k: v for k, v in body.items()}
    return client.post(f"/sellers/me/versions/{version_id}/field-checks", headers=h, json=body)


# --- issues ------------------------------------------------------------------------------------------------------------

def test_draft_errors_are_exactly_what_submit_refuses(client, ref, shop, fake_ocr):
    _, h = shop
    p = create_product(client, h, ref, avoid_statuses=mandatory_statuses(ref)[1:])
    v = p["latest_version"]["version_id"]
    errors = [f for f, s in issues(version(client, h, v)) if s == "ERROR"]
    assert errors == [f"avoid:{ref['ai_egg']}", "image:FRONT", "image:INGREDIENTS"]
    assert client.post(f"/sellers/me/versions/{v}/submit", headers=h).json()["error"]["code"] == "MISSING_LABEL_PHOTOS"
    add_label_photos(client, h, v, fake_ocr)
    assert client.post(f"/sellers/me/versions/{v}/submit", headers=h).json()["error"]["code"] == "MISSING_AVOID_DECLARATIONS"
    client.patch(f"/sellers/me/versions/{v}", headers=h, json={"avoid_statuses": mandatory_statuses(ref)})
    assert issues(version(client, h, v)) == []
    assert client.post(f"/sellers/me/versions/{v}/submit", headers=h).status_code == 200


def test_warnings_do_not_block_submitting(client, ref, shop, fake_ocr):
    _, h = shop
    _, v = submitted_version(client, h, ref, fake_ocr, ingredients_text="Nước, trứng gà, muối")
    assert issues(version(client, h, v)) == [(f"avoid:{ref['ai_egg']}", "WARNING")]


def test_required_paper_goes_from_missing_to_refused_to_settled(client, ref, shop, fake_ocr):
    _, h = shop
    p = create_product(client, h, ref, category="cat_snack")
    v, field = p["latest_version"]["version_id"], f"doc:{ref['dt_test_report']}"
    add_label_photos(client, h, v, fake_ocr)

    def paper():
        return next((i for i in version(client, h, v)["field_issues"] if i["field"] == field), None)
    assert paper()["severity"] == "NEEDED" and not paper()["waiting"]
    d = upload_product_doc(client, h, ref["dt_test_report"], date.today() + timedelta(days=90)).json()["document_id"]
    client.put(f"/sellers/me/versions/{v}/documents", headers=h, json={"document_ids": [d]})
    assert paper()["waiting"]
    client.post(f"/staff/documents/{d}/check", headers=staff_headers(client), json={"result": "INVALID", "reason": "Sai tên mẫu thử"})
    assert "Sai tên mẫu thử" in paper()["message"] and not paper()["waiting"]
    good = valid_product_doc(client, h, ref["dt_test_report"])
    client.put(f"/sellers/me/versions/{v}/documents", headers=h, json={"document_ids": [d, good]})
    assert paper() is None
    assert client.post(f"/sellers/me/versions/{v}/submit", headers=h).status_code == 200


def test_moderator_sees_the_same_issues(client, ref, shop, fake_ocr):
    _, h = shop
    _, v = submitted_version(client, h, ref, fake_ocr, barcode="2000000000016")
    r = client.get(f"/staff/product-versions/{v}", headers=staff_headers(client)).json()
    assert r["field_issues"] == version(client, h, v)["field_issues"] and issues(r) == [("barcode", "WARNING")]


def test_price_is_compared_with_the_category(client, session, ref, shop, fake_ocr):
    _, h = shop
    for n in range(5):
        _, v = submitted_version(client, h, ref, fake_ocr, product_name=f"Nước tương {n}")
        assert decide(client, v, "APPROVE").status_code == 200
    v = create_product(client, h, ref, price=320_000)["latest_version"]["version_id"]
    assert ("price", "WARNING") in issues(version(client, h, v))
    v = create_product(client, h, ref, price=100_000)["latest_version"]["version_id"]
    assert issues(version(client, h, v), "price") == []


def test_expired_batch_is_reported(client, ref, shop):
    _, h = shop
    p = create_product(client, h, ref)
    b = client.post(f"/sellers/me/products/{p['product_id']}/batches", headers=h,
                    json={"batch_code": "CU", "expiry_date": "2020-01-01", "quantity_on_hand": 3}).json()["batch_id"]
    assert issues(version(client, h, p["latest_version"]["version_id"]), f"batch:{b}") == [(f"batch:{b}", "WARNING")]


# --- while typing --------------------------------------------------------------------------------------------------------

def test_check_while_typing_saves_nothing(client, session, ref, shop, fake_ocr):
    _, h = shop
    v = create_product(client, h, ref)["latest_version"]["version_id"]
    add_label_photos(client, h, v, fake_ocr)
    before = session.scalar(select(func.count()).select_from(AuditLog))
    r = check(client, h, v, content(ref, product_name="", ingredients_text="Nước, đậu nành, trứng", barcode="123"))
    assert r.status_code == 200, r.text
    assert [(i["field"], i["severity"]) for i in r.json()] == [("product_name", "ERROR"), ("barcode", "ERROR"), (f"avoid:{ref['ai_egg']}", "WARNING")]
    session.expire_all()
    assert session.scalar(select(func.count()).select_from(AuditLog)) == before
    assert issues(version(client, h, v)) == []
    fixed = content(ref, ingredients_text="Nước, đậu nành, trứng", diet_type="VEGETARIAN", avoid_statuses=mandatory_statuses(ref, egg="PRESENT"))
    assert check(client, h, v, fixed).json() == []


def test_check_while_typing_is_for_the_owner(client, session, ref, shop):
    _, h = shop
    v = create_product(client, h, ref)["latest_version"]["version_id"]
    _, other = active_seller(client, session, ref, email="b@example.com", shop_name="Shop B", tax_code="0399999999")
    assert check(client, other, v, content(ref)).json()["error"]["code"] == "VERSION_NOT_FOUND"
    assert check(client, {}, v, content(ref)).status_code == 401
    assert check(client, staff_headers(client), v, content(ref)).status_code == 403


# --- moderator's notes --------------------------------------------------------------------------------------------------

def test_notes_follow_into_the_new_draft_and_are_marked_when_changed(client, session, ref, shop, fake_ocr):
    _, h = shop
    pid, v1 = submitted_version(client, h, ref, fake_ocr)
    egg, doc = f"avoid:{ref['ai_egg']}", f"doc:{ref['dt_test_report']}"
    fields = ["origin", egg, "image:FRONT", doc, "price", "category", "brand"]
    html = "<img src=x onerror=alert(1)> & \"nháy\""
    r = refuse(client, v1, [(f, html if f == "origin" else f"Sửa {f}") for f in fields])
    assert r.status_code == 200, r.text

    row = session.scalars(select(AuditLog).where(AuditLog.action == "REQUEST_MORE", AuditLog.entity_id == str(v1))).one()
    stored = json.loads(row.new_value)
    assert stored["review_status"] == "NEED_MORE" and [n["field"] for n in stored["field_notes"]] == fields

    review = version(client, h, v1)["last_review"]
    assert (review["version_id"], review["reason"], review["decision_type"]) == (v1, "Xem ghi chú", "REQUEST_MORE")
    assert review["notes"][0] == {"field": "origin", "label": "Xuất xứ", "note": html, "changed": False}  # plain text, untouched
    assert [n["label"] for n in review["notes"][1:4]] == ["Trứng", "Ảnh mặt trước", "Phiếu kết quả kiểm nghiệm"]

    v2 = client.post(f"/sellers/me/products/{pid}/versions", headers=h).json()["version_id"]

    def changed():
        return [n["field"] for n in version(client, h, v2)["last_review"]["notes"] if n["changed"]]
    assert changed() == []  # a copy is not a correction
    client.patch(f"/sellers/me/versions/{v2}", headers=h, json={"origin": "Thái Lan", "avoid_statuses": mandatory_statuses(ref, egg="UNKNOWN")})
    assert changed() == ["origin", egg]
    front = next(i["image_id"] for i in version(client, h, v2)["images"] if i["face"] == "FRONT")
    client.delete(f"/sellers/me/versions/{v2}/images/{front}", headers=h)
    upload_image(client, h, v2, "FRONT", fake_ocr.image("Nước tương nấm\n500 ml", "2"))
    d = valid_product_doc(client, h, ref["dt_test_report"])
    client.put(f"/sellers/me/versions/{v2}/documents", headers=h, json={"document_ids": [d]})
    client.patch(f"/sellers/me/products/{pid}", headers=h, json={"current_price": 30000})
    assert changed() == ["origin", egg, "image:FRONT", doc, "price"]
    client.patch(f"/sellers/me/versions/{v2}", headers=h, json={"origin": "Việt Nam"})  # changed back: not handled after all
    assert "origin" not in changed()

    client.post(f"/sellers/me/versions/{v2}/submit", headers=h)
    staff_view = client.get(f"/staff/product-versions/{v2}", headers=staff_headers(client)).json()
    assert staff_view["last_review"]["version_no"] == 1
    assert decide(client, v2, "APPROVE").status_code == 200
    assert version(client, h, v2)["last_review"] is None
    v3 = client.post(f"/sellers/me/products/{pid}/versions", headers=h).json()
    assert v3["last_review"] is None  # settled by the approval


def test_only_the_newest_refusal_counts(client, ref, shop, fake_ocr):
    _, h = shop
    pid, v1 = submitted_version(client, h, ref, fake_ocr)
    assert refuse(client, v1, [("origin", "Ghi rõ tỉnh")]).status_code == 200
    v2 = client.post(f"/sellers/me/products/{pid}/versions", headers=h).json()["version_id"]
    client.post(f"/sellers/me/versions/{v2}/submit", headers=h)
    assert refuse(client, v2, [("brand", "Sai thương hiệu")], decision="REJECT").status_code == 200
    v3 = client.post(f"/sellers/me/products/{pid}/versions", headers=h).json()
    assert [n["field"] for n in v3["last_review"]["notes"]] == ["brand"] and v3["last_review"]["decision_type"] == "REJECT"
    assert [n["field"] for n in version(client, h, v1)["last_review"]["notes"]] == ["origin"]  # history stays


def test_a_decision_without_notes_still_shows_its_reason(client, ref, shop, fake_ocr):
    _, h = shop
    pid, v1 = submitted_version(client, h, ref, fake_ocr)
    assert decide(client, v1, "REJECT", "Ảnh không phải của sản phẩm").status_code == 200
    draft = client.post(f"/sellers/me/products/{pid}/versions", headers=h).json()
    assert draft["last_review"]["reason"] == "Ảnh không phải của sản phẩm" and draft["last_review"]["notes"] == []


@pytest.mark.parametrize("notes,decision", [
    ([("origin", "x" * 301)], "REJECT"), ([("origin", "  ")], "REJECT"), ([("origin", "a"), ("origin", "b")], "REJECT"),
    ([("origin", "a")], "APPROVE"), ([(f"avoid:{n}", "a") for n in range(31)], "REJECT")])
def test_note_limits(client, session, ref, shop, fake_ocr, notes, decision):
    _, h = shop
    _, v = submitted_version(client, h, ref, fake_ocr)
    assert refuse(client, v, notes, decision).status_code == 422
    session.expire_all()
    assert session.get(ProductVersion, v).review_status == "PENDING"


@pytest.mark.parametrize("field", ["conflict_flag", "avoid:999", "avoid:abc", "image:BACK", "doc:999", "doc:seller", "batch:1", "avoid:²"])
def test_note_on_an_unknown_field_changes_nothing(client, session, ref, shop, fake_ocr, field):
    _, h = shop
    _, v = submitted_version(client, h, ref, fake_ocr)
    field = f"doc:{ref['dt_attp']}" if field == "doc:seller" and "dt_attp" in ref else field
    r = refuse(client, v, [(field, "Ghi chú")])
    assert (r.status_code, r.json()["error"]["code"]) == (422, "UNKNOWN_NOTE_FIELD")
    session.expire_all()
    assert session.get(ProductVersion, v).review_status == "PENDING"


def test_the_longest_notes_fit_the_audit_row(client, session, ref, shop, fake_ocr):
    _, h = shop
    _, v = submitted_version(client, h, ref, fake_ocr)
    fields = ["product_name", "brand", "manufacturer", "origin", "pack_size", "barcode", "diet_type", "ingredients_text", "warnings_text",
              "storage_instructions", "price", "category", "image:FRONT", "image:INGREDIENTS", "image:BARCODE", "image:OTHER",
              *(f"avoid:{ref[k]}" for k in ("ai_egg", "ai_milk", "ai_honey", "ai_onion", "ai_peanut")), f"doc:{ref['dt_test_report']}"]
    assert refuse(client, v, [(f, "ệ\"" * 150) for f in fields]).status_code == 200
    assert len(version(client, h, v)["last_review"]["notes"]) == len(fields)
