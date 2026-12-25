"""Package 6 of the staff area (docs/qa/ADMIN_PLAN.md): Tiêu chí duyệt (UC17). What goes beyond test_criteria.py: the
sentences the page says about a change are true, the numbers it shows before asking again are what really happens, and
two administrators working at the same time. Written from UC17 and the plan, not from the code."""

import json

import pytest
from sqlalchemy import func, select

from app.core import clock
from app.models import (
    AuditLog,
    AvoidItem,
    DocumentType,
    ProductVersion,
    RequiredDocument,
    SellerApplication,
    Staff,
    VersionAvoidStatus,
)
from app.modules.criteria import schemas, service
from tests.factories import create_staff, register_seller
from tests.integration.test_criteria import audits, edit_item, err, item, new_type, search_total
from tests.order_factories import market, on_sale
from tests.product_factories import decide, product_reference, staff_headers, submitted_version
from tests.race import in_order, refusal

C = "/staff/criteria"
WHY = "Theo quy định mới"


def ok(r, status: int = 200):
    assert r.status_code == status, r.text
    return r.json()


def declarations(session) -> list[tuple]:
    session.expire_all()
    return sorted((v.version_id, v.avoid_item_id, v.status) for v in session.scalars(select(VersionAvoidStatus)))


# --- "Áp dụng cho mọi lần duyệt từ bây giờ, kể cả hồ sơ đang chờ" -----------------------------------------------------------------

def test_a_new_mandatory_paper_reaches_the_application_that_waits_and_not_the_shop_that_sells(client, session, fake_ocr):
    m = market(client, session, fake_ocr)
    ad, mo = staff_headers(client, "admin@san.vn"), staff_headers(client)
    waiting = ok(register_seller(client, m["ref"], email="cho@example.com", shop_name="Quán Đang Chờ", tax_code="0312345699"), 201)
    detail = ok(client.get(f"/staff/seller-applications/{waiting['application_id']}", headers=mo))
    for d in detail["documents"]:
        ok(client.post(f"/staff/documents/{d['document_id']}/check", headers=mo, json={"result": "VALID", "verify_source": "Cổng dịch vụ công"}))
    paper = ok(new_type(client, ad, name="Cam kết an toàn", applies_to="SELLER", seller_requirement="ALL", has_expiry=False), 201)

    def approve():
        return client.post(f"/staff/seller-applications/{waiting['application_id']}/decision", headers=mo, json={
            "decision": "APPROVE", "reason": "Đủ hồ sơ",
            "scopes": [{"category_id": m["ref"][c], "status": "GRANTED", "reason": None} for c in ("cat_sauce", "cat_snack")]})

    assert err(approve())[1] == "MISSING_MANDATORY_DOCUMENTS"
    assert ok(client.get("/sellers/me", headers=m["h1"]))["selling_status"] == "ACTIVE" and search_total(client) == 2  # nothing is taken down
    ok(client.put(f"{C}/document-types/{paper['doc_type_id']}", headers=ad, json={
        "type_name": paper["type_name"], "seller_requirement": "NONE", "has_expiry": False, "reason": WHY, "expected_updated_at": paper["updated_at"]}))
    ok(approve())  # without the requirement the same application passes
    session.expire_all()
    assert session.get(SellerApplication, waiting["application_id"]).status == "APPROVED"


def test_a_paper_made_mandatory_for_a_category_reaches_the_version_that_waits_and_not_the_product_on_sale(client, session, fake_ocr):
    m = market(client, session, fake_ocr)
    ad = staff_headers(client, "admin@san.vn")
    _, version_id = submitted_version(client, m["h1"], m["ref"], fake_ocr, product_name="Nước tương đang chờ")
    url = f"{C}/categories/{m['ref']['cat_sauce']}/required-documents/{m['ref']['dt_test_report']}"
    row = ok(client.put(url, headers=ad, json={"is_mandatory": True, "reason": WHY}))
    assert err(decide(client, version_id, "APPROVE"))[1] == "MISSING_MANDATORY_DOCUMENTS"
    assert search_total(client) == 2
    ok(client.put(url, headers=ad, json={"is_mandatory": False, "reason": WHY, "expected_updated_at": row["updated_at"]}))
    ok(decide(client, version_id, "APPROVE"))


# --- the numbers shown before asking again ------------------------------------------------------------------------------------------

def test_the_numbers_shown_are_the_products_that_really_leave_the_filters(client, session, fake_ocr):
    """On sale: p1 and p2 (VEGAN), p3 (VEGETARIAN). Hidden by its shop: p4 (VEGAN), so it counts nowhere."""
    m = market(client, session, fake_ocr)
    ad = staff_headers(client, "admin@san.vn")
    on_sale(client, m["h1"], m["ref"], fake_ocr, product_name="Nước chấm sữa", diet_type="VEGETARIAN")
    p4 = on_sale(client, m["h1"], m["ref"], fake_ocr, product_name="Nước tương ẩn")
    ok(client.patch(f"/sellers/me/products/{p4}", headers=m["h1"], json={"seller_hidden": True}))
    declared = declarations(session)
    assert (search_total(client), search_total(client, diet="VEGAN")) == (3, 2)

    r = item(client, ad, item_name="Cần tây", is_animal_product=True)
    assert err(r) == (409, "IMPACT_CONFIRM_REQUIRED")
    assert r.json()["error"]["details"] == {"products_leaving_vegan_filter": 2, "products_missing_for_avoid_filter": 3, "affected_products": 3}
    new_id = ok(item(client, ad, item_name="Cần tây", is_animal_product=True, confirm_impact=True), 201)["avoid_item_id"]
    assert (search_total(client, diet="VEGAN"), search_total(client, avoid=[new_id])) == (0, 0)
    assert search_total(client) == 3  # they leave the filters, not the shop window
    assert declarations(session) == declared  # "Lời khai của sản phẩm đã nộp không bị sửa"

    # "Ngừng dùng" gives everything back without asking; "Dùng lại" asks again, with the same numbers.
    ok(edit_item(client, ad, new_id, is_active=False))
    assert search_total(client, diet="VEGAN") == 2
    r = edit_item(client, ad, new_id, is_active=True)
    assert err(r) == (409, "IMPACT_CONFIRM_REQUIRED") and r.json()["error"]["details"]["affected_products"] == 3
    assert search_total(client, diet="VEGAN") == 2  # asking changed nothing
    ok(edit_item(client, ad, new_id, is_active=True, confirm_impact=True))
    assert search_total(client, diet="VEGAN") == 0 and declarations(session) == declared


def test_a_product_that_another_ingredient_already_keeps_out_is_not_counted_again(client, session, fake_ocr):
    """On sale: p1 and p2, both VEGAN. After "Mật cá" only p1 has declared it absent, so p2 is out of the filter already."""
    m = market(client, session, fake_ocr)
    ad = staff_headers(client, "admin@san.vn")
    first = ok(item(client, ad, item_name="Mật cá", is_animal_product=True, confirm_impact=True), 201)["avoid_item_id"]
    v1 = session.scalar(select(ProductVersion.version_id).where(ProductVersion.product_id == m["p1"]))
    session.add(VersionAvoidStatus(version_id=v1, avoid_item_id=first, status="ABSENT", label_conflict=False))
    session.commit()
    assert search_total(client, diet="VEGAN") == 1
    r = item(client, ad, item_name="Cần tây", is_animal_product=True)
    assert err(r) == (409, "IMPACT_CONFIRM_REQUIRED")
    assert r.json()["error"]["details"] == {"products_leaving_vegan_filter": 1, "products_missing_for_avoid_filter": 2, "affected_products": 2}
    second = ok(item(client, ad, item_name="Cần tây", is_animal_product=True, confirm_impact=True), 201)["avoid_item_id"]
    assert search_total(client, diet="VEGAN") == 0  # exactly the one that was announced has left
    # Used again while the other one keeps both out: nobody leaves; p1 declared it, p2 did not.
    ok(edit_item(client, ad, first, is_active=False))
    d = edit_item(client, ad, first, is_active=True).json()["error"]["details"]
    assert d == {"products_leaving_vegan_filter": 0, "products_missing_for_avoid_filter": 1, "affected_products": 1}
    # The ingredient that is asked about is not one of "the others": retired and asked about, it counts p1 again.
    ok(edit_item(client, ad, first, is_active=True, confirm_impact=True))
    ok(edit_item(client, ad, second, is_active=False))
    assert search_total(client, diet="VEGAN") == 1
    assert edit_item(client, ad, second, is_active=True).json()["error"]["details"]["products_leaving_vegan_filter"] == 1


# --- bad input -----------------------------------------------------------------------------------------------------------------------

def test_refused_input_leaves_no_trace(client, session):
    ref = product_reference(session)
    ad = staff_headers(client, "admin@san.vn")
    paper = {"type_name": "Giấy thử", "applies_to": "PRODUCT", "seller_requirement": "NONE", "has_expiry": False, "reason": WHY}
    thing = {"item_name": "Cần tây", "is_animal_product": False, "is_mandatory": False, "reason": WHY}
    t = next(x for x in ok(client.get(f"{C}/document-types", headers=ad)) if x["doc_type_id"] == ref["dt_test_report"])
    edit = {"type_name": t["type_name"], "seller_requirement": "NONE", "has_expiry": True, "reason": WHY, "expected_updated_at": t["updated_at"]}
    need = f"{C}/categories/{ref['cat_sauce']}/required-documents/{ref['dt_test_report']}"
    calls = [("POST", f"{C}/document-types", {**paper, **bad}) for bad in (
        {"type_name": ""}, {"type_name": "  "}, {"type_name": "x" * 101}, {"reason": ""}, {"reason": "x" * 501},
        {"applies_to": "BUYER"}, {"seller_requirement": "SOME"}, {"extra": 1})]
    calls += [("PUT", f"{C}/document-types/{t['doc_type_id']}", {**edit, **bad}) for bad in (
        {"applies_to": "SELLER"}, {"reason": " "}, {"expected_updated_at": None}, {"expected_updated_at": "hôm qua"})]
    calls += [("PUT", need, {"is_mandatory": True, "reason": ""}), ("PUT", need, {"reason": WHY}), ("POST", f"{need}/remove", {"reason": WHY})]
    calls += [("POST", f"{C}/avoid-items", {**thing, **bad}) for bad in ({"item_name": ""}, {"item_name": "x" * 51}, {"reason": ""}, {"is_mandatory": None})]
    calls += [("PUT", f"{C}/avoid-items/{ref['ai_egg']}", bad) for bad in ({"reason": WHY}, {"is_active": False}, {"is_active": False, "reason": ""})]
    rows = lambda: [session.scalar(select(func.count()).select_from(x)) for x in (AuditLog, DocumentType, RequiredDocument, AvoidItem)]  # noqa: E731
    before, wrong = rows(), []
    for method, url, body in calls:
        r = client.request(method, url, headers=ad, json=body)
        if r.status_code != 422 or err(r)[1] != "VALIDATION_ERROR":
            wrong.append((method, url, body, r.status_code))
    assert wrong == []
    session.commit()
    assert rows() == before


# --- two administrators -------------------------------------------------------------------------------------------------------------------

@pytest.fixture
def two(session):
    ref = product_reference(session)
    first = session.scalar(select(Staff.staff_id).where(Staff.email == "admin@san.vn"))
    second = create_staff(session, "ad2@san.vn", ["Administrator"])
    session.commit()
    return ref, first, second


def test_two_people_edit_the_same_kind_of_paper_the_second_is_told(session, two):
    ref, a, b = two
    opened = service.document_types(session)
    version = next(x for x in opened if x.doc_type_id == ref["dt_test_report"]).model_dump(mode="json")["updated_at"]
    session.commit()

    def edit(who, name):
        return lambda s: service.edit_document_type(s, who, ref["dt_test_report"], schemas.DocumentTypeEdit(
            type_name=name, seller_requirement="NONE", has_expiry=True, reason=WHY, expected_updated_at=version))

    r = in_order(edit(a, "Phiếu kiểm nghiệm A"), edit(b, "Phiếu kiểm nghiệm B"))
    assert r.waited and refusal(r.second) == "STALE_VERSION"
    session.expire_all()
    assert session.get(DocumentType, ref["dt_test_report"]).type_name == "Phiếu kiểm nghiệm A"
    assert [x.staff_id for x in audits(session, "DOCUMENT_TYPE", "EDIT")] == [a]


@pytest.mark.parametrize("what, code", [("paper", "DOCUMENT_TYPE_NAME_TAKEN"), ("need", "STALE_VERSION"), ("ingredient", "AVOID_ITEM_NAME_TAKEN")])
def test_two_people_add_the_same_thing_the_second_is_refused_in_words(session, two, what, code):
    """A refusal the page can show: never a second row and never a 500."""
    ref, a, b = two

    def add(who):
        if what == "paper":
            return lambda s: service.create_document_type(s, who, schemas.DocumentTypeIn(
                type_name="Giấy mới", applies_to="PRODUCT", seller_requirement="NONE", has_expiry=False, reason=WHY))
        if what == "need":
            return lambda s: service.set_required(s, who, ref["cat_sauce"], ref["dt_test_report"], schemas.RequiredDocumentIn(is_mandatory=True, reason=WHY))
        return lambda s: service.create_avoid_item(s, who, schemas.AvoidItemCreate(item_name="Cần tây", is_animal_product=False, is_mandatory=False, reason=WHY))

    assert refusal(in_order(add(a), add(b)).second) == code
    entity = {"paper": "DOCUMENT_TYPE", "need": "REQUIRED_DOCUMENT", "ingredient": "AVOID_ITEM"}[what]
    assert [x.staff_id for x in audits(session, entity)] == [a]


@pytest.mark.parametrize("what, code", [("paper", "DOCUMENT_TYPE_NAME_TAKEN"), ("ingredient", "AVOID_ITEM_NAME_TAKEN")])
def test_two_people_rename_two_rows_to_the_same_name_the_second_is_refused(session, two, what, code):
    ref, a, b = two
    versions = {t.doc_type_id: t.updated_at for t in session.scalars(select(DocumentType))}
    rows = [t for t in session.scalars(select(DocumentType).where(DocumentType.applies_to == "PRODUCT").order_by(DocumentType.doc_type_id))]
    papers = [(t.doc_type_id, t.type_name, t.has_expiry) for t in rows[:2]]
    items = [ref["ai_egg"], ref["ai_peanut"]]
    old_name = session.get(AvoidItem, items[1]).item_name
    session.commit()
    assert len(papers) == 2

    def rename(who, n):
        if what == "paper":
            doc_id, _, expiry = papers[n]
            return lambda s: service.edit_document_type(s, who, doc_id, schemas.DocumentTypeEdit(
                type_name="Tên chung", seller_requirement="NONE", has_expiry=expiry, reason=WHY, expected_updated_at=clock.as_vn(versions[doc_id])))
        return lambda s: service.edit_avoid_item(s, who, items[n], schemas.AvoidItemEdit(item_name="Tên chung", reason=WHY))

    r = in_order(rename(a, 0), rename(b, 1))
    assert refusal(r.first) is None and refusal(r.second) == code
    session.expire_all()
    left = session.get(DocumentType, papers[1][0]).type_name if what == "paper" else session.get(AvoidItem, items[1]).item_name
    assert left == (papers[1][1] if what == "paper" else old_name)
    assert [x.staff_id for x in audits(session, "DOCUMENT_TYPE" if what == "paper" else "AVOID_ITEM", "EDIT")] == [a]


def test_two_people_switch_the_same_paper_of_a_category_the_second_is_told(session, two):
    ref, a, b = two
    row = service.set_required(session, a, ref["cat_sauce"], ref["dt_test_report"], schemas.RequiredDocumentIn(is_mandatory=True, reason=WHY))
    seen = row.updated_at
    session.commit()

    def switch(who, value):
        return lambda s: service.set_required(s, who, ref["cat_sauce"], ref["dt_test_report"],
                                              schemas.RequiredDocumentIn(is_mandatory=value, reason=WHY, expected_updated_at=clock.as_vn(seen)))

    r = in_order(switch(a, False), switch(b, False))
    assert r.waited and refusal(r.first) is None and refusal(r.second) == "STALE_VERSION"
    assert [(x.action, x.staff_id) for x in audits(session, "REQUIRED_DOCUMENT")] == [("SET", a), ("CHANGE", a)]


def test_two_people_change_the_same_ingredient_and_the_history_stays_true(session, two):
    """An ingredient has no version, so both changes count; each line of the history starts where the one before ended."""
    ref, a, b = two

    def change(who, **kw):
        return lambda s: service.edit_avoid_item(s, who, ref["ai_peanut"], schemas.AvoidItemEdit(reason=WHY, **kw))

    r = in_order(change(a, item_name="Lạc"), change(b, is_active=False))
    assert r.waited and refusal(r.second) is None
    session.expire_all()
    row = session.get(AvoidItem, ref["ai_peanut"])
    assert (row.item_name, row.is_active) == ("Lạc", False)
    one, other = audits(session, "AVOID_ITEM", "EDIT")
    assert json.loads(one.new_value) == json.loads(other.old_value)
    assert one.logged_at <= other.logged_at <= clock.now()
