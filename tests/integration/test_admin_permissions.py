"""Who may call which staff endpoint (docs/qa/ADMIN_PLAN.md): Moderator, Support, Administrator, a person with two roles
and one without any, plus a buyer, a seller and nobody signed in.

The table is written by hand from the business rules, so a change of a grant or of a check in the code shows up here.
Every id is one that does not exist: a caller with the permission gets past the check to 200, 404, 409 or 422, and
nothing is changed (apart from draft blog posts in the test database). A new staff endpoint must get a row: the last test fails until it has one."""

import re

from tests.factories import create_staff, login, register_buyer, register_seller
from tests.product_factories import product_reference, staff_headers

NO = 999999
WHY = {"reason": "Kiểm tra quyền"}
NOTE = {"note": "Kiểm tra quyền"}
WHEN = "2026-12-24T00:00:00+07:00"
PERIOD = "?from=2026-12-01&to=2026-12-07"
M, S, A = "Moderator", "Support", "Administrator"
EVERYBODY = {M, S, A}

# (method, path with query, body, roles that may)
TABLE: list[tuple[str, str, dict | None, set[str]]] = [
    # Package 0 and 1 · overview
    ("GET", "/staff/work-queues", None, EVERYBODY),
    ("GET", f"/staff/reports/overview{PERIOD}", None, {A}),
    ("GET", f"/staff/reports/daily{PERIOD}", None, {A}),
    ("GET", f"/staff/reports/sellers{PERIOD}", None, {A}),
    # Review
    ("GET", "/staff/seller-applications", None, {M}),
    ("GET", f"/staff/seller-applications/{NO}", None, {M}),
    ("POST", f"/staff/seller-applications/{NO}/decision", {"decision": "REJECT", "reason": "Kiểm tra quyền"}, {M}),
    ("POST", f"/staff/documents/{NO}/check", {"result": "VALID", "verify_source": "Cổng công bố"}, {M}),
    ("GET", "/staff/product-versions", None, {M}),
    ("GET", f"/staff/product-versions/{NO}", None, {M}),
    ("POST", f"/staff/product-versions/{NO}/decision", {"decision": "REJECT", "reason": "Kiểm tra quyền"}, {M}),
    # Complaints: COMPLAINT_HANDLE decides; REFUND_APPROVE alone may read
    ("GET", "/staff/complaints", None, EVERYBODY),
    ("GET", f"/staff/complaints/{NO}", None, EVERYBODY),
    ("POST", f"/staff/complaints/{NO}/claim", None, {M, S}),
    ("POST", f"/staff/complaints/{NO}/request-evidence", NOTE, {M, S}),
    ("POST", f"/staff/complaints/{NO}/ask-seller", NOTE, {M, S}),
    ("POST", f"/staff/complaints/{NO}/escalate", NOTE, {M, S}),
    ("POST", f"/staff/complaints/{NO}/resume", NOTE, {M, S}),
    ("POST", f"/staff/complaints/{NO}/resolve", {"verification": "CONFIRMED", "resolution": "Kiểm tra quyền của nhân viên"}, {M, S}),
    ("POST", f"/staff/complaints/{NO}/close", WHY, {M, S}),
    ("POST", f"/staff/complaints/{NO}/refunds", {"amount": 1000, **WHY}, {M, S}),
    # Refunds and reconciliation
    ("GET", "/staff/refunds", None, EVERYBODY),
    ("GET", f"/staff/refunds/{NO}", None, EVERYBODY),
    ("POST", f"/staff/refunds/{NO}/approve", None, EVERYBODY),
    ("POST", f"/staff/refunds/{NO}/reject", WHY, EVERYBODY),
    ("POST", f"/staff/refunds/{NO}/retry", None, EVERYBODY),
    ("GET", "/staff/payments", None, {S, A}),
    ("POST", f"/staff/payments/{NO}/reconcile", {"decision": "MARK_FAILED", **NOTE}, {S, A}),
    ("POST", f"/demo/refund-transactions/{NO}/result", {"result": "SUCCESS"}, {S, A}),
    # Measures
    ("GET", "/staff/measures", None, {S, A}),
    ("GET", f"/staff/measures/{NO}", None, {S, A}),
    ("GET", f"/staff/measures/{NO}/affected-orders", None, {S, A}),
    ("POST", "/staff/measures", {"action": "HIDE_PRODUCT", "product_id": NO, **WHY}, {S}),
    ("POST", f"/staff/measures/{NO}/apply", None, {S, A}),
    ("POST", f"/staff/measures/{NO}/reject", WHY, {S, A}),
    ("POST", f"/staff/measures/{NO}/lift", WHY, {S, A}),
    ("GET", "/staff/measures/targets?q=nuoc", None, {S}),
    ("POST", "/staff/measures/submit", {"action": "HIDE_PRODUCT", "product_id": NO, **WHY}, {S}),
    ("GET", "/staff/measures/board", None, {S, A}),
    ("GET", f"/staff/measures/{NO}/detail", None, {S, A}),
    ("GET", f"/staff/measures/{NO}/photo", None, {S, A}),
    ("GET", f"/staff/measures/{NO}/evidence/{NO}/file", None, {S, A}),
    # Shops
    ("GET", "/staff/sellers/search", None, {M, A}),
    ("GET", "/staff/sellers", None, {M, A}),
    ("GET", f"/staff/sellers/{NO}", None, {M, A}),
    ("POST", f"/staff/sellers/{NO}/suspend", WHY, {A}),
    ("POST", f"/staff/sellers/{NO}/restore", WHY, {M, A}),
    # Permissions
    ("GET", "/staff/permissions", None, {A}),
    ("GET", "/staff/roles", None, {A}),
    ("PUT", f"/staff/roles/{NO}/permissions/REPORT_VIEW", WHY, {A}),
    ("POST", f"/staff/roles/{NO}/permissions/REPORT_VIEW/revoke", {**WHY, "expected_updated_at": WHEN}, {A}),
    ("GET", "/staff/accounts", None, {A}),
    ("POST", f"/staff/accounts/{NO}/roles/{NO}", WHY, {A}),
    ("POST", f"/staff/accounts/{NO}/roles/{NO}/remove", WHY, {A}),
    # Criteria (the two POSTs that create are sent with an empty body: 422 for the Administrator, nothing is created)
    ("GET", "/staff/criteria/document-types", None, {A}),
    ("POST", "/staff/criteria/document-types", {}, {A}),
    ("PUT", f"/staff/criteria/document-types/{NO}",
     {"type_name": "Giấy thử", "seller_requirement": "NONE", "has_expiry": False, "expected_updated_at": WHEN, **WHY}, {A}),
    ("GET", f"/staff/criteria/categories/{NO}/required-documents", None, {A}),
    ("PUT", f"/staff/criteria/categories/{NO}/required-documents/{NO}", {"is_mandatory": True, **WHY}, {A}),
    ("POST", f"/staff/criteria/categories/{NO}/required-documents/{NO}/remove", {"expected_updated_at": WHEN, **WHY}, {A}),
    ("GET", "/staff/criteria/avoid-items", None, {A}),
    ("POST", "/staff/criteria/avoid-items", {}, {A}),
    ("PUT", f"/staff/criteria/avoid-items/{NO}", {"is_active": False, **WHY}, {A}),
    # Audit log
    ("GET", "/staff/audit-log", None, {A}),
    # Blog (no page in this task, but the same staff area)
    ("GET", "/staff/blog/posts", None, {M, A}),
    ("POST", "/staff/blog/posts", {"title": "Bài thử", "content": "Nội dung thử", "status": "DRAFT"}, {M, A}),
    ("PATCH", f"/staff/blog/posts/{NO}", {"title": "Bài thử"}, {M, A}),
    ("DELETE", f"/staff/blog/posts/{NO}", None, {M, A}),
]

# Frozen in the plan for later packages. A row is checked as soon as its endpoint exists; when a package is closed its
# rows move up into TABLE, so that an endpoint that disappears is noticed.
PLANNED: list[tuple[str, str, dict | None, set[str]]] = [
    ("GET", "/staff/refunds/board", None, EVERYBODY),                                                            # 4
    ("GET", "/staff/payments/board", None, {S, A}),
    ("GET", "/staff/audit-log/view", None, {A}),                                                                 # 7
    ("GET", "/staff/audit-log/people", None, {A}),
]
OPEN_TO_ALL_STAFF = {("GET", "/staff/me"), ("GET", "/staff/badges")}


def _templates(client) -> set[tuple[str, str]]:
    paths = client.get("/openapi.json").json()["paths"]
    return {(m.upper(), p) for p, ops in paths.items() for m in ops if p.startswith("/staff/")}


def _template_of(method: str, path: str, templates: set[tuple[str, str]]) -> tuple[str, str] | None:
    """The endpoint a request goes to; a fixed path wins over one with {id}."""
    plain = path.split("?")[0]
    if (method, plain) in templates:
        return method, plain
    if plain.endswith(("/search", "/targets", "/submit", "/board", "/view", "/people")):
        return None  # the fixed path is not built yet: {seller_id} would swallow it
    return next((t for t in sorted(templates) if t[0] == method and re.fullmatch(re.sub(r"\{[^}]+\}", "[^/]+", t[1]), plain)), None)


def test_each_person_against_every_staff_endpoint(demo_client, session):
    ref = product_reference(session)
    people = {"mod@san.vn": {M}, "sp@san.vn": {S}, "admin@san.vn": {A}, "two@san.vn": {M, S}, "none@san.vn": set()}
    create_staff(session, "two@san.vn", [M, S])
    create_staff(session, "none@san.vn", [])
    headers = {e: staff_headers(demo_client, e) for e in people}
    register_buyer(demo_client)
    assert register_seller(demo_client, ref).status_code == 201
    outsiders = {"buyer": login(demo_client, "buyer", "an@example.com"), "seller": login(demo_client, "seller", "shop@example.com")}
    templates = _templates(demo_client)
    rows = TABLE + [r for r in PLANNED if _template_of(r[0], r[1], templates)]

    wrong = []
    for method, path, body, roles in rows:
        def call(h, method=method, path=path, body=body):
            r = demo_client.request(method, path, headers=h, json=body)
            return r.status_code, r.json()["error"]["code"] if r.status_code >= 400 else None
        for email, held in people.items():
            status, code = call(headers[email])
            if held & roles:
                if status in (401, 403) or status >= 500:
                    wrong.append(f"{method} {path}: {email} should get in, got {status} {code}")
            elif (status, code) != (403, "PERMISSION_DENIED"):
                wrong.append(f"{method} {path}: {email} should be refused, got {status} {code}")
        for who, h in outsiders.items():
            if call(h) != (403, "WRONG_ACCOUNT_KIND"):
                wrong.append(f"{method} {path}: a {who} got {call(h)}")
        if call(None) != (401, "NOT_AUTHENTICATED"):
            wrong.append(f"{method} {path}: without a login got {call(None)}")
    assert not wrong, "\n".join(wrong)


def test_every_staff_endpoint_has_a_row(demo_client):
    templates = _templates(demo_client)
    covered = {_template_of(m, p, templates) for m, p, *_ in TABLE + PLANNED} | OPEN_TO_ALL_STAFF
    assert templates - covered == set()
    gone = [(m, p) for m, p, *_ in TABLE if p.startswith("/staff/") and _template_of(m, p, templates) is None]
    assert gone == []


def test_a_person_who_loses_a_role_loses_the_endpoint_at_once(demo_client, session):
    product_reference(session)
    two = create_staff(session, "two@san.vn", [M, S])
    h, ad = staff_headers(demo_client, "two@san.vn"), staff_headers(demo_client, "admin@san.vn")
    assert demo_client.get("/staff/payments", headers=h).status_code == demo_client.get("/staff/product-versions", headers=h).status_code == 200
    roles = {r["role_name"]: r["role_id"] for r in demo_client.get("/staff/roles", headers=ad).json()}
    assert demo_client.post(f"/staff/accounts/{two}/roles/{roles[S]}/remove", headers=ad, json=WHY).status_code == 200
    r = demo_client.get("/staff/payments", headers=h)  # the same token as before
    assert (r.status_code, r.json()["error"]["code"]) == (403, "PERMISSION_DENIED")
    assert demo_client.get("/staff/product-versions", headers=h).status_code == 200
    body = demo_client.get("/staff/badges", headers=h).json()
    assert body["payments"] is None and body["measures"] is None and body["product_versions"] == 0
