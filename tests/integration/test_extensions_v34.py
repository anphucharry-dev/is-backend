"""Extensions after design (v3.4), merged from backend-fix-v2: blog posts (BLOG_MANAGE), the seller-only OCR
autofill helper, and migration 001 being safe to run more than once."""

from pathlib import Path

from sqlalchemy import text

from app.core.db import get_engine
from app.dbtools import split_sql
from tests.product_factories import active_seller, product_reference, staff_headers

ROOT = Path(__file__).resolve().parents[2]
LABEL = (ROOT / "docs" / "demo-data" / "labels" / "p01_front.png").read_bytes()


def _post(client, h, title, status, slug):
    return client.post("/staff/blog/posts", headers=h, json={"title": title, "slug": slug, "content": "Nội dung", "status": status})


def test_public_blog_lists_only_published_posts(client, session):
    product_reference(session)
    h = staff_headers(client)  # Moderator has BLOG_MANAGE
    assert _post(client, h, "Bài đã đăng", "PUBLISHED", "bai-da-dang").status_code == 201
    draft = _post(client, h, "Bản nháp", "DRAFT", "ban-nhap")
    assert draft.status_code == 201
    archived = _post(client, h, "Bài cũ", "PUBLISHED", "bai-cu").json()
    assert client.patch(f"/staff/blog/posts/{archived['post_id']}", headers=h, json={"status": "ARCHIVED"}).status_code == 200
    page = client.get("/blog/posts").json()
    assert [p["slug"] for p in page["items"]] == ["bai-da-dang"] and page["total"] == 1
    assert client.get("/blog/posts/ban-nhap").status_code == 404
    assert client.get("/blog/posts/bai-da-dang").status_code == 200
    assert client.get("/staff/blog/posts", headers=h).json()["total"] == 3


def test_staff_blog_crud_needs_blog_manage(client, session):
    product_reference(session)
    support = staff_headers(client, "sp@san.vn")  # Support has no BLOG_MANAGE
    r = _post(client, support, "Không được đăng", "DRAFT", "khong-duoc")
    assert r.status_code == 403 and r.json()["error"]["code"] == "PERMISSION_DENIED"
    assert client.get("/staff/blog/posts", headers=support).status_code == 403
    mod = staff_headers(client)
    post = _post(client, mod, "Bài của mod", "DRAFT", "bai-cua-mod").json()
    assert client.patch(f"/staff/blog/posts/{post['post_id']}", headers=support, json={"title": "Sửa"}).status_code == 403
    assert client.delete(f"/staff/blog/posts/{post['post_id']}", headers=support).status_code == 403
    assert client.delete(f"/staff/blog/posts/{post['post_id']}", headers=mod).status_code == 204
    assert client.post("/staff/blog/posts", json={"title": "Ẩn danh", "content": "x"}).status_code == 401


def test_ocr_autofill_rejects_anonymous_and_other_account_kinds(client, session, fake_ocr):
    ref = product_reference(session)
    files = {"file": ("label.png", LABEL, "image/png")}
    r = client.post("/ocr/autofill", data={"doc_kind": "PRODUCT_LABEL"}, files=files)
    assert r.status_code == 401 and r.json()["error"]["code"] == "NOT_AUTHENTICATED"
    r = client.post("/ocr/autofill", headers=staff_headers(client), data={"doc_kind": "PRODUCT_LABEL"}, files=files)
    assert r.status_code == 403 and r.json()["error"]["code"] == "WRONG_ACCOUNT_KIND"
    _, h = active_seller(client, session, ref)
    r = client.post("/ocr/autofill", headers=h, data={"doc_kind": "PRODUCT_LABEL"}, files=files)
    assert r.status_code == 200, r.text
    r = client.post("/ocr/autofill", headers=h, data={"doc_kind": "PRODUCT_LABEL"}, files={"file": ("a.txt", b"hello", "text/plain")})
    assert r.status_code == 422 and r.json()["error"]["code"] == "BAD_FILE_TYPE"


def test_migration_001_runs_twice_without_changes(db_ready):
    sql = (ROOT / "db" / "migrations" / "001_backend_fix_fulfillment_and_blog.sql").read_text(encoding="utf-8")
    seed = (ROOT / "db" / "seed" / "01_roles_permissions.sql").read_text(encoding="utf-8")
    grants = """SELECT r.role_name FROM role_permission rp JOIN role r ON r.role_id = rp.role_id
                JOIN permission p ON p.permission_id = rp.permission_id WHERE p.permission_code = 'BLOG_MANAGE' ORDER BY 1"""
    with get_engine().begin() as conn:
        for stmt in split_sql(seed):
            if not stmt.strip().upper().startswith("USE "):
                conn.execute(text(stmt))
    for _ in range(2):  # the schema already has the column and table: both runs must be no-ops
        with get_engine().begin() as conn:
            for stmt in split_sql(sql):
                conn.execute(text(stmt))
    with get_engine().connect() as conn:
        assert [r[0] for r in conn.execute(text(grants))] == ["Administrator", "Moderator"]
        assert conn.execute(text("SELECT COUNT(*) FROM permission WHERE permission_code = 'BLOG_MANAGE'")).scalar() == 1
        assert conn.execute(text("SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() "
                                 "AND TABLE_NAME = 'orders' AND COLUMN_NAME = 'fulfillment_type'")).scalar() == 1
