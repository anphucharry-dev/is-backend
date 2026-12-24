"""UC01 · Register as a seller, moderator review (AD06), Decisions #7, B2."""

from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.models import (
    AuditLog,
    Document,
    Seller,
    SellerApplication,
    SellerDecision,
    SellerScope,
)
from tests.factories import (
    create_staff,
    doc,
    login,
    register_seller,
    seed_roles,
    seller_reference_data,
    submit_round,
)

IN_A_YEAR = date.today() + timedelta(days=365)


@pytest.fixture
def ref(session):
    seed_roles(session)
    create_staff(session, "mod@san.vn", ["Moderator"])
    create_staff(session, "sp@san.vn", ["Support"])
    return seller_reference_data(session)


@pytest.fixture
def mod(client, ref):
    return login(client, "staff", "mod@san.vn")


def _seller(client, ref, **kw):
    r = register_seller(client, ref, **kw)
    assert r.status_code == 201, r.text
    return r.json(), login(client, "seller", kw.get("email", "shop@example.com"))


def _validate_all_docs(client, mod, session, seller_id):
    for d in session.scalars(select(Document).where(Document.seller_id == seller_id, Document.check_status == "UNCHECKED")):
        r = client.post(f"/staff/documents/{d.document_id}/check", headers=mod,
                        json={"result": "VALID", "verify_source": "Cổng ATTP Bộ Y tế"})
        assert r.status_code == 200, r.text


def _approve(client, mod, application_id, ref, grant=("cat_sauce", "cat_snack")):
    scopes = [{"category_id": ref[c], "status": "GRANTED"} for c in grant]
    return client.post(f"/staff/seller-applications/{application_id}/decision", headers=mod,
                       json={"decision": "APPROVE", "reason": "Hồ sơ đầy đủ", "scopes": scopes})


def _decide(client, mod, application_id, decision, reason="Lý do"):
    return client.post(f"/staff/seller-applications/{application_id}/decision", headers=mod,
                       json={"decision": decision, "reason": reason})


# --- submission ---------------------------------------------------------------

def test_register_creates_pending_seller_round_1_scopes_and_documents(client, session, ref):
    body, _ = _seller(client, ref)
    assert body["round_no"] == 1 and body["selling_status"] == "PENDING"
    seller = session.get(Seller, body["seller_id"])
    assert seller.selling_status == "PENDING" and seller.legal_name is None and seller.tax_code is None
    app_ = session.get(SellerApplication, body["application_id"])
    assert app_.status == "PENDING" and app_.round_no == 1
    scopes = session.scalars(select(SellerScope).where(SellerScope.application_id == app_.application_id)).all()
    assert {s.category_id for s in scopes} == {ref["cat_sauce"], ref["cat_snack"]}
    assert {s.scope_status for s in scopes} == {"REQUESTED"}
    docs = session.scalars(select(Document).where(Document.seller_id == seller.seller_id)).all()
    assert len(docs) == 2 and {d.check_status for d in docs} == {"UNCHECKED"}
    assert all(d.application_id == app_.application_id and d.file_url for d in docs)
    assert session.scalars(select(AuditLog).where(AuditLog.action == "SUBMIT_APPLICATION")).one().seller_id == seller.seller_id


def test_register_lists_missing_mandatory_seller_documents(client, ref):
    r = register_seller(client, ref, documents=[doc(ref["dt_household"], 0)])
    assert r.status_code == 201
    assert [m["doc_type_id"] for m in r.json()["missing_document_types"]] == [ref["dt_attp"]]


def test_register_rejects_duplicate_email_and_shop_name(client, ref):
    _seller(client, ref)
    r1 = register_seller(client, ref, email="SHOP@example.com", shop_name="Khác")
    r2 = register_seller(client, ref, email="other@example.com", shop_name="Chay An")
    assert r1.status_code == 409 and r1.json()["error"]["code"] == "EMAIL_TAKEN"
    assert r2.status_code == 409 and r2.json()["error"]["code"] == "SHOP_NAME_TAKEN"


@pytest.mark.parametrize("bad_doc, code", [
    (lambda ref: doc(ref["dt_attp"], 0), "EXPIRY_REQUIRED"),                       # has_expiry but no expiry_date
    (lambda ref: doc(ref["dt_product"], 0), "WRONG_DOCUMENT_KIND"),                # product document in a seller round
    (lambda ref: doc(9999, 0), "UNKNOWN_DOCUMENT_TYPE"),
    (lambda ref: doc(ref["dt_household"], 5), "BAD_FILE_INDEX"),
    (lambda ref: doc(ref["dt_attp"], 0, expiry=date(2020, 1, 1)), "EXPIRY_BEFORE_ISSUE"),
])
def test_register_rejects_bad_documents(client, ref, bad_doc, code):
    r = register_seller(client, ref, documents=[bad_doc(ref)], n_files=1)
    assert r.status_code == 422 and r.json()["error"]["code"] == code
    assert client.post("/auth/seller/login", json={"email": "shop@example.com", "password": "x"}).status_code == 401


def test_register_needs_at_least_one_known_category(client, ref):
    assert register_seller(client, ref, categories=[]).status_code == 422
    r = register_seller(client, ref, categories=[9999])
    assert r.status_code == 422 and r.json()["error"]["code"] == "UNKNOWN_CATEGORY"


def test_register_rejects_non_pdf_or_image_files(client, ref):
    import json
    data = {"account": {"shop_name": "S", "email": "s@example.com", "password": "Matkhau-123", "phone": "0281234567",
                        "pickup_address": "x"},
            "application": {"legal_name": "L", "tax_code": "0311111111", "business_type": "HOUSEHOLD", "business_address": "a",
                            "representative_name": "r", "representative_id_no": "079090001234", "category_ids": [ref["cat_sauce"]]},
            "documents": [doc(ref["dt_household"], 0)]}
    r = client.post("/sellers/register", data={"data": json.dumps(data)}, files=[("files", ("x.exe", b"MZ", "application/x-msdownload"))])
    assert r.status_code == 422 and r.json()["error"]["code"] == "BAD_FILE_TYPE"


# --- permissions ----------------------------------------------------------------

def test_queue_and_decision_need_seller_review_permission(client, ref):
    body, _ = _seller(client, ref)
    support = login(client, "staff", "sp@san.vn")
    assert client.get("/staff/seller-applications", headers=support).status_code == 403
    r = _decide(client, support, body["application_id"], "REJECT")
    assert r.status_code == 403 and r.json()["error"]["code"] == "PERMISSION_DENIED"


def test_seller_cannot_call_staff_endpoints(client, ref):
    body, seller_h = _seller(client, ref)
    assert _decide(client, seller_h, body["application_id"], "APPROVE").status_code == 403


def test_queue_lists_pending_rounds_with_details(client, ref, mod):
    body, _ = _seller(client, ref)
    queue = client.get("/staff/seller-applications", headers=mod).json()
    assert [a["application_id"] for a in queue] == [body["application_id"]]
    detail = client.get(f"/staff/seller-applications/{body['application_id']}", headers=mod).json()
    assert detail["seller"]["shop_name"] == "Chay An"
    assert len(detail["documents"]) == 2
    assert {s["category_id"] for s in detail["scopes"]} == {ref["cat_sauce"], ref["cat_snack"]}
    assert {m["doc_type_id"] for m in detail["missing_document_types"]} == {ref["dt_household"], ref["dt_attp"]}


# --- document check -------------------------------------------------------------

def test_document_check_records_moderator_source_and_audit(client, session, ref, mod):
    body, _ = _seller(client, ref)
    d = session.scalars(select(Document).where(Document.seller_id == body["seller_id"])).first()
    r = client.post(f"/staff/documents/{d.document_id}/check", headers=mod, json={"result": "VALID", "verify_source": "Cổng ATTP"})
    assert r.status_code == 200
    session.expire_all()
    d = session.get(Document, d.document_id)
    assert d.check_status == "VALID" and d.checked_by is not None and d.checked_at and d.verify_source == "Cổng ATTP"
    assert session.scalars(select(AuditLog).where(AuditLog.entity_name == "DOCUMENT")).one().action == "CHECK_VALID"
    again = client.post(f"/staff/documents/{d.document_id}/check", headers=mod, json={"result": "INVALID", "reason": "Ảnh mờ"})
    assert again.status_code == 409 and again.json()["error"]["code"] == "DOCUMENT_ALREADY_CHECKED"


def test_valid_needs_a_source(client, session, ref, mod):
    body, _ = _seller(client, ref)
    d = session.scalars(select(Document).where(Document.seller_id == body["seller_id"])).first()
    assert client.post(f"/staff/documents/{d.document_id}/check", headers=mod, json={"result": "VALID"}).status_code == 422


def test_invalid_needs_a_reason_which_is_audited_and_shown(client, session, ref, mod):
    """QA Q04: a paper refused by one click left no trace of why."""
    body, h = _seller(client, ref)
    d = session.scalars(select(Document).where(Document.seller_id == body["seller_id"])).first()
    url = f"/staff/documents/{d.document_id}/check"
    assert client.post(url, headers=mod, json={"result": "INVALID"}).status_code == 422
    assert client.post(url, headers=mod, json={"result": "INVALID", "reason": "   "}).status_code == 422
    r = client.post(url, headers=mod, json={"result": "INVALID", "reason": "Tên trên giấy khác hồ sơ"})
    assert r.status_code == 200 and r.json()["check_reason"] == "Tên trên giấy khác hồ sơ"
    assert session.scalars(select(AuditLog).where(AuditLog.action == "CHECK_INVALID")).one().reason == "Tên trên giấy khác hồ sơ"
    mine = {x["document_id"]: x["check_reason"] for x in client.get("/sellers/me/documents", headers=h).json()}
    assert mine.pop(d.document_id) == "Tên trên giấy khác hồ sơ" and set(mine.values()) == {None}


def test_the_detail_says_why_each_mandatory_paper_blocks_approval(client, session, ref, mod):
    """QA Q03: "Còn thiếu" was shown for papers that were there but unchecked, invalid or expired."""
    expired = doc(ref["dt_attp"], 0, expiry=date.today() - timedelta(days=1))
    body, h = _seller(client, ref, documents=[expired])
    url = f"/staff/seller-applications/{body['application_id']}"

    def states(where=url):
        return {n["doc_type_id"]: n["state"] for n in client.get(where, headers=mod).json()["document_needs"]}
    assert states() == {ref["dt_household"]: "NOT_SUBMITTED", ref["dt_attp"]: "EXPIRED"}
    second = submit_round(client, h, ref, [doc(ref["dt_household"], 0), doc(ref["dt_attp"], 1, expiry=IN_A_YEAR)]).json()
    url2 = f"/staff/seller-applications/{second['application_id']}"
    assert states(url2) == {ref["dt_household"]: "UNCHECKED", ref["dt_attp"]: "UNCHECKED"}
    household = session.scalars(select(Document).where(Document.doc_type_id == ref["dt_household"])).one()
    client.post(f"/staff/documents/{household.document_id}/check", headers=mod, json={"result": "INVALID", "reason": "Ảnh mờ"})
    assert states(url2) == {ref["dt_household"]: "INVALID", ref["dt_attp"]: "UNCHECKED"}
    third = submit_round(client, h, ref, [doc(ref["dt_household"], 0)]).json()
    for d in session.scalars(select(Document).where(Document.check_status == "UNCHECKED", Document.expiry_date.is_(None)
                                                    | (Document.expiry_date >= date.today()))):
        client.post(f"/staff/documents/{d.document_id}/check", headers=mod, json={"result": "VALID", "verify_source": "Cổng ATTP"})
    assert states(f"/staff/seller-applications/{third['application_id']}") == {}


# --- decisions --------------------------------------------------------------------

def test_approve_refused_until_mandatory_documents_are_valid(client, session, ref, mod):
    body, _ = _seller(client, ref)
    r = _approve(client, mod, body["application_id"], ref)
    assert r.status_code == 409 and r.json()["error"]["code"] == "MISSING_MANDATORY_DOCUMENTS"
    assert {m["doc_type_id"] for m in r.json()["error"]["details"]} == {ref["dt_household"], ref["dt_attp"]}
    assert session.get(SellerApplication, body["application_id"]).status == "PENDING"


def test_approve_activates_seller_copies_profile_grants_scope(client, session, ref, mod):
    body, seller_h = _seller(client, ref)
    _validate_all_docs(client, mod, session, body["seller_id"])
    r = client.post(
        f"/staff/seller-applications/{body['application_id']}/decision", headers=mod,
        json={"decision": "APPROVE", "reason": "Đủ hồ sơ",
              "scopes": [{"category_id": ref["cat_sauce"], "status": "GRANTED"},
                         {"category_id": ref["cat_snack"], "status": "REFUSED", "reason": "Chưa có phiếu kiểm nghiệm"}]})
    assert r.status_code == 200, r.text
    session.expire_all()
    seller = session.get(Seller, body["seller_id"])
    assert seller.selling_status == "ACTIVE"
    assert (seller.legal_name, seller.tax_code, seller.business_type, seller.representative_name) == (
        "Hộ kinh doanh Chay An", "0312345678", "HOUSEHOLD", "Trần Bình")
    dec = session.scalars(select(SellerDecision)).one()
    assert dec.decision_type == "APPROVE" and dec.staff_id is not None and dec.valid_until == IN_A_YEAR
    me = client.get("/sellers/me", headers=seller_h).json()
    assert [c["category_id"] for c in me["granted_categories"]] == [ref["cat_sauce"]]
    actions = {a.action for a in session.scalars(select(AuditLog).where(AuditLog.actor_type == "STAFF"))}
    assert {"APPROVE", "STATUS_CHANGE"} <= actions


def test_approve_needs_a_decision_for_every_requested_category_and_one_grant(client, session, ref, mod):
    body, _ = _seller(client, ref)
    _validate_all_docs(client, mod, session, body["seller_id"])
    partial = _approve(client, mod, body["application_id"], ref, grant=("cat_sauce",))
    assert partial.status_code == 422 and partial.json()["error"]["code"] == "SCOPE_DECISION_REQUIRED"
    none = client.post(f"/staff/seller-applications/{body['application_id']}/decision", headers=mod,
                       json={"decision": "APPROVE", "reason": "Đủ hồ sơ",
                             "scopes": [{"category_id": ref["cat_sauce"], "status": "REFUSED"},
                                        {"category_id": ref["cat_snack"], "status": "REFUSED"}]})
    assert none.status_code == 422 and none.json()["error"]["code"] == "NO_CATEGORY_GRANTED"


def test_expired_valid_document_does_not_count(client, session, ref, mod):
    body, _ = _seller(client, ref)
    _validate_all_docs(client, mod, session, body["seller_id"])
    attp = session.scalars(select(Document).where(Document.doc_type_id == ref["dt_attp"])).one()
    attp.expiry_date = date.today() - timedelta(days=1)
    session.commit()
    r = _approve(client, mod, body["application_id"], ref)
    assert r.status_code == 409 and [m["doc_type_id"] for m in r.json()["error"]["details"]] == [ref["dt_attp"]]


def test_reason_is_mandatory(client, ref, mod):
    body, _ = _seller(client, ref)
    assert _decide(client, mod, body["application_id"], "REJECT", reason="").status_code == 422


def test_request_more_then_resubmit_creates_round_2_and_old_decision_is_stale(client, session, ref, mod):
    body, seller_h = _seller(client, ref, documents=[doc(ref["dt_household"], 0)])
    assert _decide(client, mod, body["application_id"], "REQUEST_MORE", "Thiếu giấy ATTP").status_code == 200
    assert session.get(SellerApplication, body["application_id"]).status == "NEED_MORE"
    assert session.get(Seller, body["seller_id"]).selling_status == "PENDING"
    r = submit_round(client, seller_h, ref, documents=[doc(ref["dt_attp"], 0, expiry=IN_A_YEAR)])
    assert r.status_code == 201 and r.json()["round_no"] == 2
    stale = _decide(client, mod, body["application_id"], "APPROVE")
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "APPLICATION_NOT_PENDING"
    rounds = client.get("/sellers/me/applications", headers=seller_h).json()
    assert [(a["round_no"], a["status"]) for a in rounds] == [(2, "PENDING"), (1, "NEED_MORE")]
    assert rounds[1]["decisions"][0]["reason"] == "Thiếu giấy ATTP"


def test_resubmitting_while_pending_supersedes_the_older_round(client, session, ref):
    body, seller_h = _seller(client, ref)
    r = submit_round(client, seller_h, ref)
    assert r.status_code == 201
    session.expire_all()
    assert session.get(SellerApplication, body["application_id"]).status == "SUPERSEDED"
    pending = session.scalars(select(SellerApplication).where(SellerApplication.status == "PENDING")).all()
    assert [a.round_no for a in pending] == [2]


def test_documents_from_earlier_rounds_still_count(client, session, ref, mod):
    body, seller_h = _seller(client, ref)
    _validate_all_docs(client, mod, session, body["seller_id"])
    _decide(client, mod, body["application_id"], "REQUEST_MORE", "Bổ sung địa chỉ")
    round2 = submit_round(client, seller_h, ref).json()  # no new documents
    assert round2["missing_document_types"] == []
    assert _approve(client, mod, round2["application_id"], ref).status_code == 200


def test_reject_first_round_sets_seller_rejected_and_rejected_seller_may_resubmit(client, session, ref, mod):
    body, seller_h = _seller(client, ref)
    assert _decide(client, mod, body["application_id"], "REJECT", "Giấy tờ giả").status_code == 200
    session.expire_all()
    assert session.get(Seller, body["seller_id"]).selling_status == "REJECTED"
    # Decision #7
    r = submit_round(client, seller_h, ref, documents=[doc(ref["dt_household"], 0), doc(ref["dt_attp"], 1, expiry=IN_A_YEAR)])
    assert r.status_code == 201
    _validate_all_docs(client, mod, session, body["seller_id"])
    assert _approve(client, mod, r.json()["application_id"], ref).status_code == 200
    session.expire_all()
    assert session.get(Seller, body["seller_id"]).selling_status == "ACTIVE"


def test_active_seller_new_round_keeps_old_data_until_approved(client, session, ref, mod):
    """Decision B2."""
    body, seller_h = _seller(client, ref)
    _validate_all_docs(client, mod, session, body["seller_id"])
    _approve(client, mod, body["application_id"], ref, grant=("cat_sauce", "cat_snack"))
    r = submit_round(client, seller_h, ref, tax_code="0399999999", categories=[ref["cat_sauce"]])
    assert r.status_code == 201
    session.expire_all()
    seller = session.get(Seller, body["seller_id"])
    assert seller.selling_status == "ACTIVE" and seller.tax_code == "0312345678"
    me = client.get("/sellers/me", headers=seller_h).json()
    assert {c["category_id"] for c in me["granted_categories"]} == {ref["cat_sauce"], ref["cat_snack"]}

    assert _decide(client, mod, r.json()["application_id"], "REJECT", "Sai mã số thuế").status_code == 200
    session.expire_all()
    seller = session.get(Seller, body["seller_id"])
    assert seller.selling_status == "ACTIVE" and seller.tax_code == "0312345678"


def test_active_seller_new_round_approved_replaces_the_profile_and_keeps_the_scope(client, session, ref, mod):
    body, seller_h = _seller(client, ref)
    _validate_all_docs(client, mod, session, body["seller_id"])
    _approve(client, mod, body["application_id"], ref)
    r = submit_round(client, seller_h, ref, tax_code="0399999999", categories=[ref["cat_snack"]]).json()
    assert _approve(client, mod, r["application_id"], ref, grant=("cat_snack",)).status_code == 200
    session.expire_all()
    assert session.get(Seller, body["seller_id"]).tax_code == "0399999999"
    me = client.get("/sellers/me", headers=seller_h).json()
    assert [c["category_id"] for c in me["granted_categories"]] == [ref["cat_sauce"], ref["cat_snack"]]  # updated 2026-12-24: never taken away


def test_tax_code_already_used_by_another_seller_blocks_approval(client, session, ref, mod):
    a, _ = _seller(client, ref)
    b, _ = _seller(client, ref, email="b@example.com", shop_name="Shop B")
    for s in (a, b):
        _validate_all_docs(client, mod, session, s["seller_id"])
    assert _approve(client, mod, a["application_id"], ref).status_code == 200
    r = _approve(client, mod, b["application_id"], ref)
    assert r.status_code == 409 and r.json()["error"]["code"] == "TAX_CODE_TAKEN"


def test_decision_notifies_seller(client, ref, mod, caplog):
    import logging
    body, _ = _seller(client, ref)
    with caplog.at_level(logging.INFO, logger="notify"):
        _decide(client, mod, body["application_id"], "REQUEST_MORE", "Thiếu giấy")
    assert any("SELLER_APPLICATION_DECIDED" in r.getMessage() for r in caplog.records)


def test_seller_cannot_see_another_sellers_rounds(client, ref):
    _seller(client, ref)
    _, other_h = _seller(client, ref, email="b@example.com", shop_name="Shop B")
    rounds = client.get("/sellers/me/applications", headers=other_h).json()
    assert len(rounds) == 1
