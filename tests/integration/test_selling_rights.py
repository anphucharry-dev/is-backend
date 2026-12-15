"""UC18 · suspend and restore selling rights, and the daily job that suspends automatically when a mandatory
document expires (Decisions 2026-12-15 M7: #78, #79 and the owner's change 2: the moderator restores a TEMP_SUSPENDED
seller, a permanent SUSPENDED one needs the Administrator's permission SELLER_SUSPEND)."""

import time
from datetime import date, timedelta

from sqlalchemy import select, update

from app import jobs
from app.core import clock
from app.core.errors import AppError
from app.models import AuditLog, Document, Seller, SellerDecision
from app.modules.selling import service as selling
from tests.factories import register_seller
from tests.integration.test_concurrency import _run_together
from tests.order_factories import market
from tests.product_factories import active_seller, product_reference, staff_headers

ADMIN, MOD, SUP = "admin@san.vn", "mod@san.vn", "sp@san.vn"


def err(r) -> tuple[int, str]:
    return r.status_code, r.json()["error"]["code"]


def world(client, session):
    ref = product_reference(session)
    seller_id, hs = active_seller(client, session, ref)
    return {"ref": ref, "sid": seller_id, "hs": hs, "ad": staff_headers(client, ADMIN), "mo": staff_headers(client, MOD),
            "sp": staff_headers(client, SUP)}


def status_of(session, seller_id: int) -> str:
    session.expire_all()
    return session.get(Seller, seller_id).selling_status


def set_status(session, seller_id: int, status: str) -> None:
    session.execute(update(Seller).where(Seller.seller_id == seller_id).values(selling_status=status))
    session.commit()


def attp(session, seller_id: int, ref) -> Document:
    session.expire_all()
    return session.scalars(select(Document).where(Document.seller_id == seller_id, Document.doc_type_id == ref["dt_attp"])).one()


def expire_attp(session, seller_id: int, ref) -> None:
    d = attp(session, seller_id, ref)
    d.expiry_date, d.check_status = clock.today() - timedelta(days=1), "EXPIRED"
    session.commit()


def add_doc(session, seller_id: int, doc_type_id: int, expiry: date | None, status: str = "VALID") -> int:
    d = Document(seller_id=seller_id, doc_type_id=doc_type_id, issuer="UBND Quận 1", issue_date=date(2024, 1, 10), expiry_date=expiry,
                 file_url="doc.pdf", check_status=status, uploaded_at=clock.now())
    session.add(d)
    session.commit()
    return d.document_id


def decisions(session, seller_id: int, kind: str | None = None) -> list[SellerDecision]:
    session.expire_all()
    stmt = select(SellerDecision).where(SellerDecision.seller_id == seller_id).order_by(SellerDecision.decision_id)
    if kind:
        stmt = stmt.where(SellerDecision.decision_type == kind)
    return list(session.scalars(stmt))


def status_audits(session, seller_id: int) -> list[AuditLog]:
    session.expire_all()
    return list(session.scalars(select(AuditLog).where(AuditLog.entity_name == "SELLER", AuditLog.entity_id == str(seller_id),
                                                       AuditLog.action == "STATUS_CHANGE",
                                                       AuditLog.old_value.not_like("%PENDING%")).order_by(AuditLog.log_id)))


def act(client, h, seller_id: int, action: str, reason: str = "Có căn cứ"):
    return client.post(f"/staff/sellers/{seller_id}/{action}", headers=h, json={"reason": reason})


# --- reading ---------------------------------------------------------------------------------------------------------

def test_the_list_and_detail_need_the_suspend_or_the_restore_permission(client, session):
    w = world(client, session)
    for who in ("ad", "mo"):
        r = client.get("/staff/sellers", headers=w[who])
        assert r.status_code == 200 and [x["seller_id"] for x in r.json()] == [w["sid"]]
        assert client.get(f"/staff/sellers/{w['sid']}", headers=w[who]).status_code == 200
    assert err(client.get("/staff/sellers", headers=w["sp"])) == (403, "PERMISSION_DENIED")
    assert err(client.get(f"/staff/sellers/{w['sid']}", headers=w["sp"])) == (403, "PERMISSION_DENIED")
    assert err(client.get("/staff/sellers/999", headers=w["ad"])) == (404, "SELLER_NOT_FOUND")
    assert client.get("/staff/sellers", headers=w["ad"], params={"status": "SUSPENDED"}).json() == []


def test_the_detail_shows_status_history_documents_and_whether_restoring_is_possible(client, session):
    w = world(client, session)
    d = client.get(f"/staff/sellers/{w['sid']}", headers=w["mo"]).json()
    assert (d["selling_status"], d["eligible_for_restore"], d["missing_documents"]) == ("ACTIVE", True, [])
    assert [x["decision_type"] for x in d["decisions"]] == ["APPROVE"] and d["decisions"][0]["decided_at"].endswith("+07:00")
    assert {(x["type_name"], x["check_status"], x["is_mandatory"]) for x in d["documents"]} >= {("Giấy chứng nhận ATTP", "VALID", True)}
    expire_attp(session, w["sid"], w["ref"])
    d = client.get(f"/staff/sellers/{w['sid']}", headers=w["mo"]).json()
    assert d["eligible_for_restore"] is False and [m["doc_type_id"] for m in d["missing_documents"]] == [w["ref"]["dt_attp"]]


# --- suspend ---------------------------------------------------------------------------------------------------------

def test_the_administrator_suspends_a_seller_for_good_and_the_shop_leaves_search(client, session, fake_ocr):
    m = market(client, session, fake_ocr)
    ad = staff_headers(client, ADMIN)
    assert client.get("/products/search").json()["total"] == 2
    r = act(client, ad, m["s1"], "suspend", "Vi phạm nghiêm trọng")
    assert r.status_code == 200 and r.json()["selling_status"] == "SUSPENDED"
    [dec] = decisions(session, m["s1"], "SUSPEND")
    assert (dec.reason, dec.trigger_document_id) == ("Vi phạm nghiêm trọng", None) and dec.staff_id is not None
    [row] = status_audits(session, m["s1"])
    assert row.reason == "Vi phạm nghiêm trọng" and "ACTIVE" in row.old_value and "SUSPENDED" in row.new_value
    assert client.get("/products/search").json()["total"] == 1  # search and ordering use the new status at once


def test_suspending_needs_the_permission_a_reason_and_a_suspendable_seller(client, session):
    w = world(client, session)
    assert err(act(client, w["mo"], w["sid"], "suspend")) == (403, "PERMISSION_DENIED")  # the moderator holds no SELLER_SUSPEND
    assert act(client, w["ad"], w["sid"], "suspend", "  ").status_code == 422
    assert err(act(client, w["ad"], 999, "suspend")) == (404, "SELLER_NOT_FOUND")
    assert status_of(session, w["sid"]) == "ACTIVE" and not decisions(session, w["sid"], "SUSPEND")
    pending = register_seller(client, w["ref"], email="new@example.com", shop_name="Mới", tax_code="0399999999").json()["seller_id"]
    assert err(act(client, w["ad"], pending, "suspend")) == (409, "SELLER_STATUS_CONFLICT")
    assert act(client, w["ad"], w["sid"], "suspend").status_code == 200
    assert err(act(client, w["ad"], w["sid"], "suspend")) == (409, "SELLER_STATUS_CONFLICT")  # already suspended


def test_a_temporary_suspension_can_be_made_permanent(client, session):
    w = world(client, session)
    set_status(session, w["sid"], "TEMP_SUSPENDED")
    r = act(client, w["ad"], w["sid"], "suspend")
    assert r.status_code == 200 and r.json()["selling_status"] == "SUSPENDED"


# --- restore ---------------------------------------------------------------------------------------------------------

def test_the_moderator_restores_a_temporary_suspension_once_a_valid_replacement_exists(client, session, fake_ocr):
    m = market(client, session, fake_ocr)
    mo, ref = staff_headers(client, MOD), m["ref"]
    expire_attp(session, m["s1"], ref)
    set_status(session, m["s1"], "TEMP_SUSPENDED")
    assert client.get("/products/search").json()["total"] == 1
    new_expiry = clock.today() + timedelta(days=300)
    add_doc(session, m["s1"], ref["dt_attp"], new_expiry)
    r = act(client, mo, m["s1"], "restore", "Đã có giấy ATTP mới")
    assert r.status_code == 200 and r.json()["selling_status"] == "ACTIVE"
    [dec] = decisions(session, m["s1"], "RESTORE")
    assert (dec.reason, dec.valid_until) == ("Đã có giấy ATTP mới", new_expiry) and dec.staff_id is not None
    assert [(a.reason) for a in status_audits(session, m["s1"])] == ["Đã có giấy ATTP mới"]
    assert client.get("/products/search").json()["total"] == 2


def test_restoring_is_refused_while_a_mandatory_document_is_missing_and_lists_what_to_add(client, session):
    w = world(client, session)
    expire_attp(session, w["sid"], w["ref"])
    set_status(session, w["sid"], "TEMP_SUSPENDED")
    r = act(client, w["mo"], w["sid"], "restore")
    assert err(r) == (409, "RESTORE_NOT_ELIGIBLE")
    assert [x["doc_type_id"] for x in r.json()["error"]["details"]["missing_documents"]] == [w["ref"]["dt_attp"]]
    assert status_of(session, w["sid"]) == "TEMP_SUSPENDED" and not decisions(session, w["sid"], "RESTORE")
    add_doc(session, w["sid"], w["ref"]["dt_attp"], clock.today() + timedelta(days=30), status="UNCHECKED")
    assert err(act(client, w["mo"], w["sid"], "restore")) == (409, "RESTORE_NOT_ELIGIBLE")  # unchecked is not enough


def test_a_permanent_suspension_is_restored_only_with_the_suspend_permission(client, session):
    w = world(client, session)
    assert act(client, w["ad"], w["sid"], "suspend").status_code == 200
    r = act(client, w["mo"], w["sid"], "restore")
    assert (r.status_code, r.json()["error"]["details"]["permission"]) == (403, "SELLER_SUSPEND")
    assert err(act(client, w["sp"], w["sid"], "restore")) == (403, "PERMISSION_DENIED")
    r = act(client, w["ad"], w["sid"], "restore", "Xem xét lại, đủ điều kiện")
    assert r.status_code == 200 and r.json()["selling_status"] == "ACTIVE"
    assert [d.decision_type for d in decisions(session, w["sid"])] == ["APPROVE", "SUSPEND", "RESTORE"]


def test_only_a_suspended_seller_can_be_restored(client, session):
    w = world(client, session)
    assert err(act(client, w["mo"], w["sid"], "restore")) == (409, "SELLER_STATUS_CONFLICT")  # ACTIVE
    pending = register_seller(client, w["ref"], email="new@example.com", shop_name="Mới", tax_code="0399999999").json()["seller_id"]
    assert err(act(client, w["mo"], pending, "restore")) == (409, "SELLER_STATUS_CONFLICT")  # PENDING
    assert act(client, w["mo"], w["sid"], "restore", " ").status_code == 422
    assert err(act(client, w["mo"], 999, "restore")) == (404, "SELLER_NOT_FOUND")


def test_checking_a_replacement_document_does_not_restore_the_seller_by_itself(client, session):
    w = world(client, session)
    expire_attp(session, w["sid"], w["ref"])
    set_status(session, w["sid"], "TEMP_SUSPENDED")
    doc_id = add_doc(session, w["sid"], w["ref"]["dt_attp"], clock.today() + timedelta(days=200), status="UNCHECKED")
    r = client.post(f"/staff/documents/{doc_id}/check", headers=w["mo"], json={"result": "VALID", "verify_source": "Cổng ATTP"})
    assert r.status_code == 200
    assert status_of(session, w["sid"]) == "TEMP_SUSPENDED"  # someone has to restore explicitly (#79)
    assert client.get(f"/staff/sellers/{w['sid']}", headers=w["mo"]).json()["eligible_for_restore"] is True
    assert act(client, w["mo"], w["sid"], "restore").status_code == 200


# --- the daily job ---------------------------------------------------------------------------------------------------

def test_a_mandatory_document_expiring_suspends_the_seller_automatically_once(client, session, fixed_clock):
    w = world(client, session)
    d = attp(session, w["sid"], w["ref"])
    fixed_clock.advance(days=(d.expiry_date - clock.today()).days)  # the expiry day itself: still valid
    assert jobs.expire_documents() == 0 and status_of(session, w["sid"]) == "ACTIVE"
    fixed_clock.advance(days=1)
    assert jobs.expire_documents() == 1
    assert attp(session, w["sid"], w["ref"]).check_status == "EXPIRED" and status_of(session, w["sid"]) == "TEMP_SUSPENDED"
    [dec] = decisions(session, w["sid"], "AUTO_SUSPEND")
    assert dec.staff_id is None and dec.trigger_document_id == d.document_id and dec.decided_at == fixed_clock.value
    [row] = status_audits(session, w["sid"])
    assert (row.actor_type, row.staff_id) == ("SYSTEM", None) and "TEMP_SUSPENDED" in row.new_value
    assert jobs.expire_documents() == 0 and len(decisions(session, w["sid"], "AUTO_SUSPEND")) == 1  # nothing more the second time


def test_an_optional_document_expiring_marks_it_expired_but_the_shop_keeps_selling(client, session, fixed_clock):
    w = world(client, session)
    opt = add_doc(session, w["sid"], w["ref"]["dt_optional"], clock.today() + timedelta(days=5))
    fixed_clock.advance(days=6)
    assert jobs.expire_documents() == 1
    session.expire_all()
    assert session.get(Document, opt).check_status == "EXPIRED" and status_of(session, w["sid"]) == "ACTIVE"
    assert not decisions(session, w["sid"], "AUTO_SUSPEND")


def test_a_valid_replacement_of_the_same_type_keeps_the_shop_active(client, session, fixed_clock):
    w = world(client, session)
    add_doc(session, w["sid"], w["ref"]["dt_attp"], clock.today() + timedelta(days=900))
    fixed_clock.advance(days=400)
    assert jobs.expire_documents() == 1  # the old copy is marked, the new one still covers the requirement
    assert status_of(session, w["sid"]) == "ACTIVE" and not decisions(session, w["sid"], "AUTO_SUSPEND")


def test_the_job_never_changes_a_permanent_suspension_or_touches_unchecked_documents(client, session, fixed_clock):
    w = world(client, session)
    assert act(client, w["ad"], w["sid"], "suspend").status_code == 200
    unchecked = add_doc(session, w["sid"], w["ref"]["dt_optional"], clock.today() + timedelta(days=2), status="UNCHECKED")
    fixed_clock.advance(days=400)
    assert jobs.expire_documents() == 1  # only the VALID ATTP copy
    session.expire_all()
    assert session.get(Document, unchecked).check_status == "UNCHECKED"
    assert status_of(session, w["sid"]) == "SUSPENDED" and not decisions(session, w["sid"], "AUTO_SUSPEND")


def test_the_scheduler_runs_the_document_job_daily():
    assert jobs.build_scheduler().get_job("expire_documents") is not None


# --- concurrency: the seller row lock (the one mutation check of M7) ----------------------------------------------------------

def test_two_administrators_suspending_the_same_seller_at_once_write_one_decision(client, session, monkeypatch):
    w = world(client, session)
    from tests.factories import create_staff
    admins = [create_staff(session, f"ad{i}@san.vn", ["Administrator"]) for i in (2, 3)]
    real_now = clock.now

    def slow_now():
        time.sleep(0.3)  # between the status check and the commit, so that without the lock both would pass the check
        return real_now()

    monkeypatch.setattr(clock, "now", slow_now)
    out = _run_together(2, lambda s, i: selling.suspend(s, admins[i], w["sid"], "Vi phạm"))
    errors = [o for o in out if isinstance(o, AppError)]
    assert len(errors) == 1 and errors[0].code == "SELLER_STATUS_CONFLICT"
    assert len(decisions(session, w["sid"], "SUSPEND")) == 1 and status_of(session, w["sid"]) == "SUSPENDED"
