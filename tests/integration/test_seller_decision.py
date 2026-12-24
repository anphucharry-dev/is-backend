"""One decision per category, papers and tax code before "Duyệt", asking again (owner's request 2026-12-24)."""

import json
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.models import AuditLog, Document, Seller, SellerDecision
from tests.factories import create_category, login, submit_round
from tests.integration.test_seller_onboarding import _seller, _validate_all_docs, mod, ref  # noqa: F401  (fixtures)

HTML = '<img src=x onerror=alert(1)> & "nháy"'


@pytest.fixture
def third(session, ref):  # noqa: F811
    return create_category(session, "Đồ uống")


def send(client, h, application_id: int, decision: str, reason=None, **scopes):
    body = {"decision": decision, "reason": reason, "scopes": [
        {"category_id": int(k[1:]), "status": "GRANTED" if v is True else "REFUSED", "reason": None if v in (True, False) else v}
        for k, v in scopes.items()] or None}
    return client.post(f"/staff/seller-applications/{application_id}/decision", headers=h, json=body)


def code(r) -> tuple[int, str | None]:
    return r.status_code, r.json().get("error", {}).get("code")


def detail(client, h, application_id: int) -> dict:
    return client.get(f"/staff/seller-applications/{application_id}", headers=h).json()


def standing(client, h) -> dict[int, tuple]:
    return {c["category_id"]: (c["state"], c["reason"], c["can_ask_again"]) for c in client.get("/sellers/me", headers=h).json()["category_standing"]}


@pytest.fixture
def shop(client, session, ref, mod):  # noqa: F811
    body, h = _seller(client, ref)
    _validate_all_docs(client, mod, session, body["seller_id"])
    return {"id": body["seller_id"], "app": body["application_id"], "h": h, "a": ref["cat_sauce"], "b": ref["cat_snack"]}


def test_a_refused_category_needs_a_reason_and_the_shop_reads_it(client, session, mod, shop):  # noqa: F811
    a, b, app = f"c{shop['a']}", f"c{shop['b']}", shop["app"]
    assert standing(client, shop["h"]) == {shop["a"]: ("PENDING", None, False), shop["b"]: ("PENDING", None, False)}
    for silent in (False, "", "  "):
        assert code(send(client, mod, app, "APPROVE", **{a: True, b: silent})) == (422, "SCOPE_REASON_REQUIRED")
    r = send(client, mod, app, "APPROVE", **{a: True, b: HTML})  # no general note
    assert r.status_code == 200, r.text
    assert {s["category_id"]: (s["scope_status"], s["reason"]) for s in r.json()["scopes"]} == {
        shop["a"]: ("GRANTED", None), shop["b"]: ("REFUSED", HTML)}
    sentence = "Duyệt hồ sơ: cấp Gia vị và nước chấm; chưa cấp Bánh và đồ ăn vặt."
    assert r.json()["decisions"][0]["reason"] == sentence == session.scalars(select(SellerDecision)).one().reason
    log = session.scalars(select(AuditLog).where(AuditLog.entity_name == "SELLER_APPLICATION", AuditLog.action == "APPROVE")).one()
    assert json.loads(log.new_value)["categories"] == [{"category_id": shop["a"], "status": "GRANTED", "reason": None},
                                                       {"category_id": shop["b"], "status": "REFUSED", "reason": HTML}]
    assert standing(client, shop["h"]) == {shop["a"]: ("GRANTED", None, False), shop["b"]: ("REFUSED", HTML, True)}


def test_the_general_note(client, session, mod, shop):  # noqa: F811
    a, b, app = f"c{shop['a']}", f"c{shop['b']}", shop["app"]
    for decision in ("REQUEST_MORE", "REJECT"):
        assert code(send(client, mod, app, decision)) == (422, "DECISION_REASON_REQUIRED")
        assert code(send(client, mod, app, decision, "   ")) == (422, "DECISION_REASON_REQUIRED")
        assert code(send(client, mod, app, decision, "ab")) == (422, "VALIDATION_ERROR")
        assert code(send(client, mod, app, decision, **{b: False})) == (422, "SCOPE_REASON_REQUIRED")
        assert code(send(client, mod, app, decision, "Lý do chung", **{a: True})) == (422, "SCOPES_ONLY_ON_APPROVE")
        assert code(send(client, mod, app, decision, c99999="Không có trong hồ sơ")) == (422, "SCOPE_DECISION_REQUIRED")
    assert code(send(client, mod, app, "APPROVE", **{a: "Thiếu ảnh kho", b: "Thiếu ảnh bếp"})) == (422, "NO_CATEGORY_GRANTED")
    twice = client.post(f"/staff/seller-applications/{app}/decision", headers=mod, json={"decision": "APPROVE", "scopes": [
        {"category_id": shop["a"], "status": "GRANTED"}, {"category_id": shop["a"], "status": "REFUSED", "reason": "Hai lần"},
        {"category_id": shop["b"], "status": "GRANTED"}]})
    assert code(twice) == (422, "VALIDATION_ERROR")
    r = send(client, mod, app, "REQUEST_MORE", **{b: "Chưa có phiếu kiểm nghiệm"})  # a category reason is enough
    assert r.status_code == 200 and r.json()["decisions"][0]["reason"] == "Yêu cầu bổ sung hồ sơ: chưa cấp Bánh và đồ ăn vặt."
    assert standing(client, shop["h"]) == {shop["a"]: ("NEED_MORE", None, True), shop["b"]: ("NEED_MORE", "Chưa có phiếu kiểm nghiệm", True)}


def test_a_typed_note_is_kept_as_it_is(client, session, mod, shop):  # noqa: F811
    r = send(client, mod, shop["app"], "APPROVE", f"  {HTML} ", **{f"c{shop['a']}": True, f"c{shop['b']}": True})
    assert r.json()["decisions"][0]["reason"] == HTML


def test_asking_again_never_takes_a_category_away(client, session, ref, mod, shop, third):  # noqa: F811
    a, b, c = shop["a"], shop["b"], third
    assert send(client, mod, shop["app"], "APPROVE", **{f"c{a}": True, f"c{b}": "Chưa có phiếu kiểm nghiệm"}).status_code == 200
    held = lambda: [x["category_id"] for x in client.get("/sellers/me", headers=shop["h"]).json()["granted_categories"]]  # noqa: E731

    second = submit_round(client, shop["h"], ref, categories=[b]).json()["application_id"]  # names only the refused one
    assert held() == [a] and standing(client, shop["h"])[b] == ("PENDING", None, False)  # not paused while it waits
    page = detail(client, mod, second)
    assert [x["category_id"] for x in page["held_categories"]] == [a] and [s["category_id"] for s in page["scopes"]] == [b]
    assert send(client, mod, second, "REJECT", **{f"c{b}": "Phiếu đã hết hạn"}).status_code == 200
    assert held() == [a] and standing(client, shop["h"]) == {a: ("GRANTED", None, False), b: ("REJECTED", "Phiếu đã hết hạn", True)}

    third_round = submit_round(client, shop["h"], ref, categories=[b, c]).json()["application_id"]
    r = send(client, mod, third_round, "APPROVE", **{f"c{b}": True, f"c{c}": "Chưa có kho lạnh"})
    assert r.status_code == 200 and r.json()["decisions"][0]["reason"] == (
        "Duyệt hồ sơ: cấp Bánh và đồ ăn vặt; chưa cấp Đồ uống; giữ nguyên Gia vị và nước chấm.")
    assert held() == [a, b]

    fourth = submit_round(client, shop["h"], ref, categories=[a, c]).json()["application_id"]
    assert code(send(client, mod, fourth, "APPROVE", **{f"c{a}": "Muốn lấy lại", f"c{c}": True})) == (422, "CATEGORY_ALREADY_GRANTED")
    assert code(send(client, mod, fourth, "REJECT", **{f"c{a}": "Muốn lấy lại"})) == (422, "CATEGORY_ALREADY_GRANTED")
    assert send(client, mod, fourth, "APPROVE", **{f"c{c}": True}).status_code == 200  # the held ones need no choice
    assert held() == [a, b, c]

    renewal = submit_round(client, shop["h"], ref, categories=[a]).json()["application_id"]  # papers only, nothing new asked
    r = send(client, mod, renewal, "APPROVE")
    assert r.status_code == 200 and held() == [a, b, c] and r.json()["decisions"][0]["reason"].startswith("Duyệt hồ sơ: giữ nguyên ")


def test_papers_block_before_the_click_and_on_the_server(client, session, ref, mod):  # noqa: F811
    body, _ = _seller(client, ref)
    app, both = body["application_id"], {f"c{ref['cat_sauce']}": True, f"c{ref['cat_snack']}": True}
    states = lambda: {n["doc_type_id"]: n["state"] for n in detail(client, mod, app)["document_needs"]}  # noqa: E731
    assert states() == {ref["dt_household"]: "UNCHECKED", ref["dt_attp"]: "UNCHECKED"}
    assert code(send(client, mod, app, "APPROVE", **both)) == (409, "MISSING_MANDATORY_DOCUMENTS")
    _validate_all_docs(client, mod, session, body["seller_id"])
    session.scalars(select(Document).where(Document.doc_type_id == ref["dt_attp"])).one().expiry_date = date.today() - timedelta(days=1)
    session.commit()
    assert states() == {ref["dt_attp"]: "EXPIRED"}
    assert code(send(client, mod, app, "APPROVE", **both)) == (409, "MISSING_MANDATORY_DOCUMENTS")


def test_a_tax_code_of_another_approved_shop(client, session, ref, mod, shop):  # noqa: F811
    both = {f"c{shop['a']}": True, f"c{shop['b']}": True}
    r = client.get("/sellers/me/applications", headers=shop["h"])
    other, h2 = _seller(client, ref, email="hai@example.com", shop_name="Bếp Hai")  # the same tax code, both only waiting
    _validate_all_docs(client, mod, session, other["seller_id"])
    assert detail(client, mod, other["application_id"])["tax_code_owner"] is None
    assert send(client, mod, shop["app"], "APPROVE", **both).status_code == 200
    assert detail(client, mod, other["application_id"])["tax_code_owner"] == {"seller_id": shop["id"], "shop_name": "Chay An"}
    assert detail(client, mod, shop["app"])["tax_code_owner"] is None  # not its own
    assert code(send(client, mod, other["application_id"], "APPROVE", **both)) == (409, "TAX_CODE_TAKEN")
    assert session.get(Seller, other["seller_id"]).tax_code is None
    # what the second shop can read never names the first one
    assert send(client, mod, other["application_id"], "REQUEST_MORE", "Mã số thuế cần kiểm tra lại").status_code == 200
    for path in ("/sellers/me", "/sellers/me/applications", "/sellers/me/documents"):
        assert "Chay An" not in client.get(path, headers=h2).text.replace("Hộ kinh doanh Chay An", "")  # its own legal name
    assert r.status_code == 200


def test_two_shops_with_one_tax_code_approved_at_the_same_moment(client, session, ref, mod, shop, monkeypatch):  # noqa: F811
    """The check passes for both; the UNIQUE column lets one through and the other gets the same 409, not a 500."""
    from app.modules.sellers import rules
    other, _ = _seller(client, ref, email="hai@example.com", shop_name="Bếp Hai")
    _validate_all_docs(client, mod, session, other["seller_id"])
    both = {f"c{shop['a']}": True, f"c{shop['b']}": True}
    monkeypatch.setattr(rules, "tax_code_owner", lambda *a: None)
    assert send(client, mod, shop["app"], "APPROVE", **both).status_code == 200
    assert code(send(client, mod, other["application_id"], "APPROVE", **both)) == (409, "TAX_CODE_TAKEN")
    session.expire_all()
    assert session.get(Seller, other["seller_id"]).selling_status == "PENDING"


def test_who_may_decide(client, session, ref, shop):  # noqa: F811
    both = {f"c{shop['a']}": True, f"c{shop['b']}": True}
    assert code(send(client, login(client, "staff", "sp@san.vn"), shop["app"], "APPROVE", **both)) == (403, "PERMISSION_DENIED")
    assert send(client, shop["h"], shop["app"], "APPROVE", **both).status_code in (401, 403)
