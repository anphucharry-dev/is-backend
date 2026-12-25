"""Package 7 of the staff area (docs/qa/ADMIN_PLAN.md): Nhật ký (AUDIT_VIEW). Filters, paging, the list of people, and
that nothing private leaves the server, on the new view and on the older endpoint. Written from the plan, not the code."""

import json
from datetime import datetime, time, timedelta

import pytest
from sqlalchemy import event, select

from app.core import clock
from app.core.db import get_engine
from app.models import AuditLog, Staff
from app.shared.audit import Actor, record
from tests.factories import create_staff
from tests.order_factories import market
from tests.product_factories import product_reference, staff_headers

VIEW, PEOPLE, OLD = "/staff/audit-log/view", "/staff/audit-log/people", "/staff/audit-log"
HIDDEN = "(đã ẩn)"
FIELDS = {"log_id", "logged_at", "actor_type", "actor_name", "entity_name", "entity_id", "subject", "action", "old_value", "new_value", "reason"}


def err(r) -> tuple[int, str]:
    return r.status_code, r.json()["error"]["code"]


def ok(r, status: int = 200):
    assert r.status_code == status, r.text
    return r.json()


def view(client, h, **q) -> dict:
    return ok(client.get(VIEW, headers=h, params=q))


def actions(page: dict) -> list[str]:
    return [i["action"] for i in page["items"]]


def write(session, action: str, actor: Actor | None = None, kind: str = "QA_KIND", entity_id: object = 1, at: datetime | None = None, **values) -> int:
    row = record(session, actor or Actor.system(), kind, entity_id, action, **values)
    if at is not None:
        row.logged_at = at
    session.commit()
    return row.log_id


@pytest.fixture
def log(client, session):
    """Staff of every role; `rows` are the hand-made ones, all of the kind QA_KIND unless said otherwise."""
    product_reference(session)
    ids = {s.email: s.staff_id for s in session.scalars(select(Staff))}
    return {"ad": staff_headers(client, "admin@san.vn"), "admin": ids["admin@san.vn"], "mod": ids["mod@san.vn"]}


# --- filters and paging ---------------------------------------------------------------------------------------------------------------

def test_each_filter_narrows_and_they_work_together(client, session, log):
    ad = log["ad"]
    write(session, "ONE", Actor.staff(log["mod"]))
    write(session, "TWO", Actor.staff(log["admin"]))
    write(session, "THREE", Actor.system())
    write(session, "FOUR", Actor.partner())
    write(session, "OTHER", Actor.staff(log["mod"]), kind="QA_OTHER")
    page = view(client, ad, kind="QA_KIND")
    assert (actions(page), page["total"], page["page"], page["page_size"]) == (["FOUR", "THREE", "TWO", "ONE"], 4, 1, 20)  # newest first
    assert all(set(i) == FIELDS and i["logged_at"].endswith("+07:00") for i in page["items"])
    assert actions(view(client, ad, staff_id=log["mod"], kind="QA_KIND")) == ["ONE"]
    assert actions(view(client, ad, staff_id=log["mod"]))[:2] == ["OTHER", "ONE"]
    assert actions(view(client, ad, kind="QA_KIND", actor_type="STAFF")) == ["TWO", "ONE"]
    assert actions(view(client, ad, kind="QA_KIND", actor_type="SYSTEM")) == ["THREE"]
    assert view(client, ad, staff_id=log["mod"], actor_type="SYSTEM")["total"] == 0
    assert view(client, ad, kind="KHONG_CO")["items"] == [] and view(client, ad, staff_id=999999)["total"] == 0


def test_the_days_are_whole_days_in_vietnam(client, session, log):
    ad, day = log["ad"], clock.today() - timedelta(days=10)
    at = lambda d, *t: datetime.combine(day + timedelta(days=d), time(*t))  # noqa: E731
    for name, when in (("BEFORE", at(-1, 23, 59, 59)), ("FIRST", at(0, 0, 0, 0)), ("LAST", at(0, 23, 59, 59)), ("AFTER", at(1, 0, 0, 0))):
        write(session, name, at=when)
    d = lambda n: (day + timedelta(days=n)).isoformat()  # noqa: E731
    got = lambda **q: actions(view(client, ad, kind="QA_KIND", **q))  # noqa: E731
    assert got(**{"from": d(0), "to": d(0)}) == ["LAST", "FIRST"]
    assert got(**{"from": d(0)}) == ["AFTER", "LAST", "FIRST"] and got(to=d(0)) == ["LAST", "FIRST", "BEFORE"]
    [first] = view(client, ad, kind="QA_KIND", **{"from": d(-1), "to": d(-1)})["items"]
    assert first["logged_at"] == f"{d(-1)}T23:59:59+07:00"


def test_pages_hold_every_row_once(client, session, log):
    same_moment = clock.now()
    ids = [write(session, f"A{n}", at=same_moment) for n in range(5)]
    pages = [view(client, log["ad"], kind="QA_KIND", page=n, page_size=2) for n in (1, 2, 3, 4)]
    assert [i["log_id"] for p in pages for i in p["items"]] == ids[::-1] and {p["total"] for p in pages} == {5}
    assert [len(p["items"]) for p in pages] == [2, 2, 1, 0]


def test_who_may_read_it_and_bad_input(client, log):
    ad = log["ad"]
    for url in (VIEW, PEOPLE):
        assert err(client.get(url)) == (401, "NOT_AUTHENTICATED")
        for email in ("mod@san.vn", "sp@san.vn"):
            assert err(client.get(url, headers=staff_headers(client, email))) == (403, "PERMISSION_DENIED")
    for bad in ({"page": 0}, {"page_size": 0}, {"page_size": 51}, {"from": "hôm qua"}, {"to": "2026-13-01"}, {"staff_id": "x"}, {"actor_type": "ROBOT"}):
        assert err(client.get(VIEW, headers=ad, params=bad)) == (422, "VALIDATION_ERROR"), bad
    for url in (VIEW, PEOPLE):
        assert list(client.get("/openapi.json").json()["paths"][url]) == ["get"]  # read only


# --- names --------------------------------------------------------------------------------------------------------------------------------

def test_the_list_of_people_holds_names_only_and_also_those_who_left(client, session, log):
    gone = create_staff(session, "da.nghi@san.vn", ["Moderator"], is_active=False)
    write(session, "OLD_WORK", Actor.staff(gone))
    r = client.get(PEOPLE, headers=log["ad"])
    people = {p["staff_id"]: p for p in ok(r)}
    assert all(set(p) == {"staff_id", "full_name"} for p in people.values()) and "@" not in r.text
    assert {log["admin"], log["mod"], gone} <= set(people) and people[gone]["full_name"] == "da.nghi"
    assert view(client, log["ad"], staff_id=gone)["items"][0]["actor_name"] == "da.nghi"


def test_actors_and_subjects_are_named_and_buyers_are_not(client, session, fake_ocr):
    m = market(client, session, fake_ocr)
    ad = staff_headers(client, "admin@san.vn")
    ids = {s.email: s.staff_id for s in session.scalars(select(Staff))}
    buyer_id = session.scalar(select(AuditLog.buyer_id).where(AuditLog.buyer_id.is_not(None)))
    write(session, "Q_BUYER", Actor.buyer(buyer_id), kind="BUYER", entity_id=buyer_id)
    write(session, "Q_SHOP", Actor.seller(m["s1"]), kind="SELLER", entity_id=m["s1"])
    write(session, "Q_PRODUCT", Actor.staff(ids["mod@san.vn"]), kind="PRODUCT", entity_id=m["p1"])
    write(session, "Q_STAFF", Actor.system(), kind="STAFF", entity_id=ids["sp@san.vn"])
    write(session, "Q_GONE", Actor.system(), kind="PRODUCT", entity_id=999999)
    write(session, "Q_ODD", Actor.system(), kind="ROLE_PERMISSION", entity_id="khong/phai-so")
    r = client.get(VIEW, headers=ad, params={"page_size": 50})
    rows = {i["action"]: i for i in ok(r)["items"]}
    someone = f"Người mua #{buyer_id}"
    assert (rows["Q_BUYER"]["actor_name"], rows["Q_BUYER"]["subject"]) == (someone, someone)
    assert rows["Q_SHOP"]["actor_name"] == "Chay An" and "Chay An" in rows["Q_SHOP"]["subject"]
    assert rows["Q_PRODUCT"]["actor_name"] == "mod" and "Nước tương" in rows["Q_PRODUCT"]["subject"]
    assert rows["Q_STAFF"]["actor_name"] is None and "sp" in rows["Q_STAFF"]["subject"]
    assert rows["Q_GONE"]["subject"] is None  # what no longer exists has no name, and the page still opens
    assert rows["Q_ODD"]["entity_id"] == "khong/phai-so"
    # Everything the real sign-ups, addresses and approvals of this market wrote, page by page: no private word.
    private = ("Nguyễn An", "an@example.com", "0901234567", "Nguyễn Huệ", "shop@example.com", "0281234567", "Lê Lợi", "0312345678", "079090001234", "Trần Bình", "$2b$")
    total = view(client, ad)["total"]
    seen = 0
    for n in range(1, total // 50 + 2):
        for url, q in ((VIEW, {"page": n, "page_size": 50}), (OLD, {"page": n, "page_size": 50})):
            r = client.get(url, headers=ad, params=q)
            assert [w for w in private if w in r.text] == [], (url, n)
        seen += len(ok(r)["items"])
    assert seen >= total > 10


# --- nothing private leaves the server ----------------------------------------------------------------------------------------------------

# One hand-made row per key. The words of the plan, each as it is or as part of a longer name.
KEYS = ["password", "password_hash", "access_token", "token", "secret", "gateway_secret", "hash", "file_hash", "representative_id_no", "tax_code", "phone",
        "email", "address", "business_address", "pickup_address", "street", "ward", "province", "recipient", "recipient_name", "full_name", "legal_name",
        "representative_name", "file_url"]


@pytest.mark.parametrize("url", [VIEW, OLD])
def test_no_redacted_key_ever_leaves_the_server(client, session, log, url):
    """Each key at the top, inside an object in a list, in capitals, and with a value that is a number, a list or an object."""
    secret = {k: f"LO-{n:02d}-BIMAT" for n, k in enumerate(KEYS)}
    ids = {}
    for k in KEYS:
        s = secret[k]
        ids[k] = write(session, "EDIT", old={k: s, "status": "ACTIVE"},
                       new={"status": "PENDING", "rounds": [{"n": 1, "inner": {k: s, "note": "giữ lại"}}, {k.upper(): s}], k: [s, {"a": s}]})
        write(session, "EDIT_OBJECT", old={k: {"value": s, "parts": [s]}}, new=json.dumps({"deep": {"er": [[{k: s}]]}}, ensure_ascii=False))
    texts = [client.get(url, headers=log["ad"], params={"page": n, "page_size": 50, **({"kind": "QA_KIND"} if url == VIEW else {"entity_name": "QA_KIND"})}) for n in (1, 2)]
    rows = {i["log_id"]: i for r in texts for i in ok(r)["items"]}
    assert len(rows) == 2 * len(KEYS) <= 100
    leaked = [k for k in KEYS if any(secret[k] in r.text for r in texts)]
    assert leaked == []
    for k in KEYS:
        old, new = json.loads(rows[ids[k]]["old_value"]), json.loads(rows[ids[k]]["new_value"])
        assert old == {k: HIDDEN, "status": "ACTIVE"}, k
        assert new["status"] == "PENDING" and new[k] == HIDDEN and new["rounds"][0] == {"n": 1, "inner": {k: HIDDEN, "note": "giữ lại"}}, k
    session.expire_all()
    assert secret["phone"] in session.get(AuditLog, ids["phone"]).old_value  # the log itself is not rewritten


def test_a_number_under_a_redacted_key_is_hidden_and_what_is_not_private_is_shown(client, session, log):
    write(session, "PLAIN", old="ACTIVE", new={"max_amount": 200000, "shop_name": "Chay An", "item_name": "Lạc", "is_active": False, "product_name": "Nước tương"},
          reason="<b>Gọi 0901234567</b>")
    write(session, "NUMBER", old={"phone": 84901234567}, new=None)
    number, plain = view(client, log["ad"], kind="QA_KIND")["items"]
    assert "84901234567" not in json.dumps(number) and number["new_value"] is None
    assert plain["old_value"] == "ACTIVE" and json.loads(plain["new_value"]) == {
        "max_amount": 200000, "shop_name": "Chay An", "item_name": "Lạc", "is_active": False, "product_name": "Nước tương"}
    assert plain["reason"] == "<b>Gọi 0901234567</b>"  # typed by a person: shown as written, as the plan says


# --- speed --------------------------------------------------------------------------------------------------------------------------------

def test_a_longer_page_asks_the_database_no_more_often(client, session, fake_ocr):
    m = market(client, session, fake_ocr)
    ad = staff_headers(client, "admin@san.vn")
    staff = [create_staff(session, f"nv{n}@san.vn", ["Support"]) for n in range(6)]
    for n in range(24):
        write(session, "X", Actor.staff(staff[n % 6]), kind=("PRODUCT", "SELLER", "STAFF")[n % 3], entity_id=(m["p1"], m["s2"], staff[n % 6])[n % 3])

    def queries(size: int) -> int:
        seen = []
        listen = lambda *a: seen.append(a[2])  # noqa: E731
        event.listen(get_engine(), "before_cursor_execute", listen)
        try:
            assert len(view(client, ad, page_size=size)["items"]) == size
        finally:
            event.remove(get_engine(), "before_cursor_execute", listen)
        return len(seen)

    assert queries(24) <= queries(3)  # both pages hold the same three kinds
