"""The approved seed files (db/seed/) load cleanly on top of docs/schema.sql and say what was decided
(Decisions 2026-12-14, #9, #10, #10a, #10b)."""

from pathlib import Path

from sqlalchemy import text

from app.core.db import get_engine
from app.dbtools import split_sql

SEED_DIR = Path(__file__).resolve().parents[2] / "db" / "seed"


def _load_seed(session_time_zone: str | None = None) -> None:
    with get_engine().begin() as conn:
        if session_time_zone:
            conn.execute(text("SET time_zone = :tz"), {"tz": session_time_zone})
        for name in ("01_roles_permissions.sql", "02_reference_data.sql"):
            for stmt in split_sql((SEED_DIR / name).read_text(encoding="utf-8")):
                if stmt.strip().upper().startswith("USE "):
                    continue  # the test engine is already on is_backend_test
                conn.execute(text(stmt))
        conn.execute(text("SET time_zone = '+07:00'"))


def test_seed_loads_and_matches_decisions(db_ready):
    _load_seed()
    with get_engine().connect() as conn:
        q = lambda sql, **kw: conn.execute(text(sql), kw).all()  # noqa: E731
        assert {r[0] for r in q("SELECT role_name FROM role")} == {"Moderator", "Support", "Administrator"}
        refund = dict(q("""SELECT r.role_name, rp.max_amount FROM role_permission rp
                           JOIN role r ON r.role_id = rp.role_id JOIN permission p ON p.permission_id = rp.permission_id
                           WHERE p.permission_code = 'REFUND_APPROVE'"""))
        assert refund == {"Support": 500000, "Administrator": None}
        assert q("SELECT seller_requirement, has_expiry FROM document_type WHERE type_name = :n",
                 n="Giấy chứng nhận cơ sở đủ điều kiện ATTP") == [("ENTERPRISE", 1)]
        mandatory = {r[0] for r in q("SELECT item_name FROM avoid_item WHERE is_mandatory")}
        assert {"Hành", "Tỏi", "Hẹ", "Kiệu"} <= mandatory
        assert q("SELECT COUNT(*) FROM staff") == [(0,)]  # staff are created with app.cli, never in seed SQL


def test_seed_categories_and_seller_document_types(session):
    """Approved seed (Decisions #10, #10a): the six categories and the three seller document types,
    with their IDs (the demo scenario and db/seed rely on them)."""
    _load_seed()
    cats = session.execute(text("SELECT category_id, category_name FROM category ORDER BY 1")).all()
    assert [tuple(c) for c in cats] == [
        (1, "Gia vị và nước chấm"), (2, "Thực phẩm ăn liền"), (3, "Đồ hộp"),
        (4, "Đạm thực vật và thực phẩm khô"), (5, "Đồ uống"), (6, "Bánh và đồ ăn vặt")]
    types = session.execute(text("SELECT doc_type_id, type_name, applies_to, seller_requirement, has_expiry "
                                 "FROM document_type WHERE applies_to = 'SELLER' ORDER BY 1")).all()
    assert [tuple(t) for t in types] == [
        (1, "Giấy chứng nhận đăng ký hộ kinh doanh", "SELLER", "HOUSEHOLD", 0),
        (2, "Giấy chứng nhận đăng ký doanh nghiệp", "SELLER", "ENTERPRISE", 0),
        (3, "Giấy chứng nhận cơ sở đủ điều kiện ATTP", "SELLER", "ENTERPRISE", 1)]
