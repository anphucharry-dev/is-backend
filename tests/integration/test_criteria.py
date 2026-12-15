"""UC17 · review criteria: document types, required documents per category, avoid items (Decisions 2026-12-15 M7:
#76, #81 and the owner's changes 3–4: avoid items have no updated_at so no STALE_VERSION; deactivate, never delete;
an edit that removes products from the Vegan / avoid filters first needs confirm_impact)."""

from sqlalchemy import func, select

from app.models import AuditLog, AvoidItem, DocumentType, RequiredDocument
from app.modules.products import rules
from tests.order_factories import market
from tests.product_factories import product_reference, staff_headers

ADMIN, MOD = "admin@san.vn", "mod@san.vn"


def setup(client, session):
    ref = product_reference(session)
    return ref, staff_headers(client, ADMIN), staff_headers(client, MOD)


def audits(session, entity: str, action: str | None = None) -> list[AuditLog]:
    session.expire_all()
    stmt = select(AuditLog).where(AuditLog.entity_name == entity).order_by(AuditLog.log_id)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    return list(session.scalars(stmt))


def err(r) -> tuple[int, str]:
    return r.status_code, r.json()["error"]["code"]


def new_type(client, h, name="Giấy kiểm định", **kw):
    body = {"type_name": name, "applies_to": "PRODUCT", "seller_requirement": "NONE", "has_expiry": True, "reason": "Bổ sung loại giấy"}
    return client.post("/staff/criteria/document-types", headers=h, json={**body, **kw})


# --- document types ---------------------------------------------------------------------------------------------

def test_criteria_endpoints_need_criteria_manage(client, session):
    ref, ad, mo = setup(client, session)
    calls = [client.get("/staff/criteria/document-types", headers=mo), new_type(client, mo),
             client.get("/staff/criteria/avoid-items", headers=mo),
             client.post("/staff/criteria/avoid-items", headers=mo, json={"item_name": "Cần tây", "is_animal_product": False,
                                                                       "is_mandatory": False, "reason": "x"}),
             client.get(f"/staff/criteria/categories/{ref['cat_sauce']}/required-documents", headers=mo)]
    assert [err(c) for c in calls] == [(403, "PERMISSION_DENIED")] * 5
    assert client.get("/staff/criteria/document-types", headers=ad).status_code == 200


def test_create_a_document_type_with_audit_and_unique_name(client, session):
    _, ad, _ = setup(client, session)
    r = new_type(client, ad)
    assert r.status_code == 201 and r.json()["updated_at"].endswith("+07:00") and r.json()["type_name"] == "Giấy kiểm định"
    [row] = audits(session, "DOCUMENT_TYPE", "CREATE")
    assert row.reason == "Bổ sung loại giấy" and row.entity_id == str(r.json()["doc_type_id"])
    assert err(new_type(client, ad)) == (409, "DOCUMENT_TYPE_NAME_TAKEN")


def test_a_product_type_cannot_be_required_of_sellers(client, session):
    _, ad, _ = setup(client, session)
    r = new_type(client, ad, name="Giấy lạ", seller_requirement="ALL")
    assert err(r) == (422, "DOCUMENT_TYPE_REQUIREMENT_INVALID")
    ok = new_type(client, ad, name="Giấy nhà bán", applies_to="SELLER", seller_requirement="ENTERPRISE")
    assert ok.status_code == 201


def test_editing_a_document_type_needs_the_current_version(client, session, fixed_clock):
    ref, ad, _ = setup(client, session)
    t = new_type(client, ad).json()
    fixed_clock.advance(seconds=30)
    edit = {"type_name": "Giấy kiểm định (mới)", "seller_requirement": "NONE", "has_expiry": False, "reason": "Không cần hạn",
            "expected_updated_at": t["updated_at"]}
    r = client.put(f"/staff/criteria/document-types/{t['doc_type_id']}", headers=ad, json=edit)
    assert r.status_code == 200 and (r.json()["type_name"], r.json()["has_expiry"]) == ("Giấy kiểm định (mới)", False)
    assert [a.reason for a in audits(session, "DOCUMENT_TYPE", "EDIT")] == ["Không cần hạn"]
    fixed_clock.advance(seconds=30)
    assert err(client.put(f"/staff/criteria/document-types/{t['doc_type_id']}", headers=ad, json=edit)) == (409, "STALE_VERSION")
    assert err(client.put("/staff/criteria/document-types/999", headers=ad, json=edit)) == (404, "DOCUMENT_TYPE_NOT_FOUND")
    taken = {**edit, "type_name": "Phiếu kết quả kiểm nghiệm", "expected_updated_at": r.json()["updated_at"]}
    assert err(client.put(f"/staff/criteria/document-types/{t['doc_type_id']}", headers=ad, json=taken)) == (409, "DOCUMENT_TYPE_NAME_TAKEN")


def test_a_type_edit_does_not_rewrite_documents_already_checked(client, session):
    ref, ad, _ = setup(client, session)
    current = next(x for x in client.get("/staff/criteria/document-types", headers=ad).json() if x["doc_type_id"] == ref["dt_attp"])
    r = client.put(f"/staff/criteria/document-types/{ref['dt_attp']}", headers=ad, json={
        "type_name": current["type_name"], "seller_requirement": "ALL", "has_expiry": False, "reason": "Bỏ hạn",
        "expected_updated_at": current["updated_at"]})
    assert r.status_code == 200
    session.expire_all()
    assert session.get(DocumentType, ref["dt_attp"]).has_expiry is False  # only the type changed; no document row is touched


# --- required documents per category -----------------------------------------------------------------------------

def req(session, category_id: int, doc_type_id: int) -> RequiredDocument | None:
    session.expire_all()
    return session.get(RequiredDocument, (category_id, doc_type_id))


def test_set_change_and_remove_a_required_document(client, session, fixed_clock):
    ref, ad, _ = setup(client, session)
    cat, dt = ref["cat_sauce"], ref["dt_test_report"]
    url = f"/staff/criteria/categories/{cat}/required-documents/{dt}"
    assert rules.mandatory_product_doc_types(session, cat) == []
    r = client.put(url, headers=ad, json={"is_mandatory": True, "reason": "Nước chấm cần kiểm nghiệm"})
    assert r.status_code == 200 and r.json()["is_mandatory"] is True
    assert [t.doc_type_id for t in rules.mandatory_product_doc_types(session, cat)] == [dt]  # takes effect at once
    fixed_clock.advance(seconds=30)
    stale = client.put(url, headers=ad, json={"is_mandatory": False, "reason": "Nới lỏng"})  # exists now: version required
    assert err(stale) == (409, "STALE_VERSION")
    r2 = client.put(url, headers=ad, json={"is_mandatory": False, "reason": "Nới lỏng", "expected_updated_at": r.json()["updated_at"]})
    assert r2.status_code == 200 and req(session, cat, dt).is_mandatory is False
    fixed_clock.advance(seconds=30)
    assert err(client.post(f"{url}/remove", headers=ad, json={"reason": "Bỏ", "expected_updated_at": r.json()["updated_at"]})) == (409, "STALE_VERSION")
    assert client.post(f"{url}/remove", headers=ad, json={"reason": "Bỏ", "expected_updated_at": r2.json()["updated_at"]}).status_code == 200
    assert req(session, cat, dt) is None
    assert err(client.post(f"{url}/remove", headers=ad, json={"reason": "Bỏ", "expected_updated_at": r2.json()["updated_at"]})) == (404, "REQUIRED_DOCUMENT_NOT_FOUND")
    assert [a.action for a in audits(session, "REQUIRED_DOCUMENT")] == ["SET", "CHANGE", "REMOVE"]


def test_required_documents_are_product_types_of_known_categories(client, session):
    ref, ad, _ = setup(client, session)
    body = {"is_mandatory": True, "reason": "x"}
    cat = ref["cat_sauce"]
    assert err(client.put(f"/staff/criteria/categories/{cat}/required-documents/{ref['dt_household']}", headers=ad, json=body)) == (422, "DOCUMENT_TYPE_NOT_FOR_PRODUCTS")
    assert err(client.put(f"/staff/criteria/categories/{cat}/required-documents/999", headers=ad, json=body)) == (404, "DOCUMENT_TYPE_NOT_FOUND")
    assert err(client.put(f"/staff/criteria/categories/999/required-documents/{ref['dt_test_report']}", headers=ad, json=body)) == (422, "UNKNOWN_CATEGORY")
    listed = client.get(f"/staff/criteria/categories/{ref['cat_snack']}/required-documents", headers=ad).json()
    assert [(x["doc_type_id"], x["is_mandatory"]) for x in listed] == [(ref["dt_test_report"], True)]


# --- avoid items ---------------------------------------------------------------------------------------------------

def item(client, h, **kw):
    body = {"item_name": "Cần tây", "is_animal_product": False, "is_mandatory": False, "reason": "Bổ sung nguyên liệu"}
    return client.post("/staff/criteria/avoid-items", headers=h, json={**body, **kw})


def edit_item(client, h, item_id: int, **kw):
    return client.put(f"/staff/criteria/avoid-items/{item_id}", headers=h, json={"reason": "Điều chỉnh", **kw})


def search_total(client, **params) -> int:
    return client.get("/products/search", params=params).json()["total"]


def test_creating_an_item_when_no_product_is_approved_needs_no_confirmation(client, session):
    _, ad, _ = setup(client, session)
    r = item(client, ad)
    assert r.status_code == 201 and (r.json()["item_name"], r.json()["is_active"]) == ("Cần tây", True) and "updated_at" not in r.json()
    assert [a.reason for a in audits(session, "AVOID_ITEM", "CREATE")] == ["Bổ sung nguyên liệu"]
    assert err(item(client, ad)) == (409, "AVOID_ITEM_NAME_TAKEN")


def test_creating_an_item_first_reports_how_many_approved_products_drop_out_then_applies_on_confirm(client, session, fake_ocr):
    m = market(client, session, fake_ocr)  # two APPROVED VEGAN products without a row for any new item
    ad = staff_headers(client, ADMIN)
    before = session.scalar(select(func.count()).select_from(AvoidItem))
    r = item(client, ad, item_name="Cần tây", is_animal_product=True)
    assert err(r) == (409, "IMPACT_CONFIRM_REQUIRED")
    assert r.json()["error"]["details"] == {"products_leaving_vegan_filter": 2, "products_missing_for_avoid_filter": 2, "affected_products": 2}
    assert session.scalar(select(func.count()).select_from(AvoidItem)) == before and not audits(session, "AVOID_ITEM")
    assert search_total(client, diet="VEGAN") == 2
    ok = item(client, ad, item_name="Cần tây", is_animal_product=True, confirm_impact=True)
    assert ok.status_code == 201 and len(audits(session, "AVOID_ITEM", "CREATE")) == 1
    assert search_total(client, diet="VEGAN") == 0  # exactly what the 409 announced: missing rows never pass
    assert m["p1"]


def test_a_new_ordinary_item_only_costs_the_avoid_filter(client, session, fake_ocr):
    market(client, session, fake_ocr)
    ad = staff_headers(client, ADMIN)
    r = item(client, ad, item_name="Cần tây")
    assert err(r) == (409, "IMPACT_CONFIRM_REQUIRED")
    assert r.json()["error"]["details"] == {"products_leaving_vegan_filter": 0, "products_missing_for_avoid_filter": 2, "affected_products": 2}
    new_id = item(client, ad, item_name="Cần tây", confirm_impact=True).json()["avoid_item_id"]
    assert search_total(client, diet="VEGAN") == 2 and search_total(client, avoid=[new_id]) == 0


def test_turning_on_is_animal_product_or_is_mandatory_needs_confirmation_but_turning_off_or_renaming_does_not(client, session, fake_ocr):
    ref = market(client, session, fake_ocr)["ref"]
    ad = staff_headers(client, ADMIN)
    peanut = ref["ai_peanut"]  # not animal, not mandatory, active; no approved product declares it
    r = edit_item(client, ad, peanut, is_animal_product=True)
    assert err(r) == (409, "IMPACT_CONFIRM_REQUIRED") and r.json()["error"]["details"]["products_leaving_vegan_filter"] == 2
    r = edit_item(client, ad, peanut, is_mandatory=True)
    assert err(r) == (409, "IMPACT_CONFIRM_REQUIRED") and r.json()["error"]["details"]["products_missing_for_avoid_filter"] == 2
    assert err(edit_item(client, ad, peanut, is_animal_product=True, confirm_impact=False)) == (409, "IMPACT_CONFIRM_REQUIRED")
    session.expire_all()
    assert session.get(AvoidItem, peanut).is_animal_product is False and not audits(session, "AVOID_ITEM", "EDIT")
    assert edit_item(client, ad, peanut, item_name="Đậu phộng (lạc)").status_code == 200  # rename: nothing drops out
    assert edit_item(client, ad, peanut, is_animal_product=True, confirm_impact=True).status_code == 200
    assert search_total(client, diet="VEGAN") == 0
    assert edit_item(client, ad, peanut, is_animal_product=False).status_code == 200  # widening needs no confirmation
    assert search_total(client, diet="VEGAN") == 2
    assert len(audits(session, "AVOID_ITEM", "EDIT")) == 3


def test_deactivating_is_the_only_way_to_retire_an_item_and_reactivating_is_an_impact(client, session, fake_ocr):
    ref = market(client, session, fake_ocr)["ref"]
    ad = staff_headers(client, ADMIN)
    egg = ref["ai_egg"]
    assert edit_item(client, ad, egg, is_active=False).status_code == 200  # no confirmation
    assert egg not in [i["avoid_item_id"] for i in client.get("/avoid-items").json()]
    assert egg in [i["avoid_item_id"] for i in client.get("/staff/criteria/avoid-items", headers=ad).json()]  # staff still see it
    paths = client.get("/openapi.json").json()["paths"]
    assert all("delete" not in v for k, v in paths.items() if k.startswith("/staff/criteria"))  # nothing is ever deleted
    # the retired mandatory item "Mục cũ" has no declarations; reactivating it is an avoid-filter impact
    old = ref["ai_retired"]
    assert err(edit_item(client, ad, old, is_active=True)) == (409, "IMPACT_CONFIRM_REQUIRED")
    assert edit_item(client, ad, old, is_active=True, confirm_impact=True).status_code == 200
    assert err(edit_item(client, ad, 999, item_name="x")) == (404, "AVOID_ITEM_NOT_FOUND")
    assert err(edit_item(client, ad, egg, item_name="Sữa")) == (409, "AVOID_ITEM_NAME_TAKEN")


def test_two_edits_in_the_same_second_still_change_the_version(client, session, fixed_clock):
    """#82: the clock does not move between the two edits, yet the second one made with the old version gets 409."""
    ref, ad, _ = setup(client, session)
    t = new_type(client, ad).json()
    fixed_clock.advance(seconds=5)
    edit = {"type_name": "Giấy kiểm định A", "seller_requirement": "NONE", "has_expiry": False, "reason": "Sửa lần 1",
            "expected_updated_at": t["updated_at"]}
    url = f"/staff/criteria/document-types/{t['doc_type_id']}"
    first = client.put(url, headers=ad, json=edit)
    assert first.status_code == 200 and first.json()["updated_at"] != t["updated_at"]
    second = client.put(url, headers=ad, json={**edit, "type_name": "Giấy kiểm định B"})  # same second, old version
    assert err(second) == (409, "STALE_VERSION")
    third = client.put(url, headers=ad, json={**edit, "type_name": "Giấy kiểm định B", "expected_updated_at": first.json()["updated_at"]})
    assert third.status_code == 200 and third.json()["updated_at"] != first.json()["updated_at"]

