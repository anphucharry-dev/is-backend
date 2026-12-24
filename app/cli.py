"""Admin commands. Staff accounts are created here, never with password hashes in SQL files.

    .venv\\Scripts\\python -m app.cli create-staff --email admin@san.vn --name "Quản trị" --role Administrator
The password is typed at the prompt (not shown, not stored in shell history).

    .venv\\Scripts\\python -m app.cli export-openapi
writes the API description to docs/openapi.json.

    .venv\\Scripts\\python -m app.cli run-jobs
runs the scheduled jobs once (they also run every minute inside the app when SCHEDULER_ENABLED=true).

    .venv\\Scripts\\python -m app.cli download-image-model
fetches the image-search model (OpenCLIP ViT-B/32: image tower ~350 MB, text tower ~127 MB + tokenizer) into
IMAGE_MODEL_DIR (default var/models) and computes the product-type text vectors.

    .venv\\Scripts\\python -m app.cli rebuild-image-vectors [--all]
computes VERSION_IMAGE.image_vector for the photos of approved versions (only the missing ones unless --all).

    .venv\\Scripts\\python -m app.cli grant-moderator-complaints
runs db/seed/04_moderator_complaints.sql on the database of DATABASE_URL: the Moderator role may handle complaints and
approve refunds up to 500 000 đ (owner's decision 2026-12-24). Repeatable; nothing else changes.

    .venv\\Scripts\\python -m app.cli correct-batch-stock [--database NAME] [--include-edited]
lists the batches whose past deliveries were never subtracted from the stock, then corrects them after a confirmation.
Repeatable: every delivery is subtracted once, also those made after the app started doing it itself."""

import argparse
import getpass
import json
import sys
from pathlib import Path

from sqlalchemy import func, select

from app.core import clock
from app.core.db import new_session
from app.core.security import hash_password
from app.models import Role, Staff, StaffRole
from app.shared.audit import Actor, record


def create_staff(email: str, name: str, roles: list[str], password: str | None = None) -> int:
    """`password` is for scripts/simulate_sales.py, which asks for it itself; the command line always prompts."""
    if password is None:
        password = getpass.getpass("Mật khẩu (≥ 8 ký tự): ")
        if len(password) < 8 or password != getpass.getpass("Nhập lại: "):
            sys.exit("Mật khẩu quá ngắn hoặc không khớp.")
    with new_session() as s:
        if s.scalar(select(func.count()).select_from(Staff).where(func.lower(Staff.email) == email.lower())):
            sys.exit(f"Đã có nhân viên với email {email}.")
        role_ids = {r.role_name: r.role_id for r in s.scalars(select(Role).where(Role.role_name.in_(roles)))}
        unknown = set(roles) - set(role_ids)
        if unknown:
            sys.exit(f"Vai trò không tồn tại: {', '.join(sorted(unknown))}. Đã chạy db/seed/01_roles_permissions.sql chưa?")
        staff = Staff(full_name=name, email=email.lower(), password_hash=hash_password(password), is_active=True)
        s.add(staff)
        s.flush()
        for r in roles:
            s.add(StaffRole(staff_id=staff.staff_id, role_id=role_ids[r], assigned_at=clock.now()))
        record(s, Actor.system(), "STAFF", staff.staff_id, "CREATE_STAFF", new={"email": staff.email, "roles": roles})
        s.commit()
        return staff.staff_id


OPENAPI_PATH = Path(__file__).resolve().parents[1] / "docs" / "openapi.json"


def openapi_json() -> str:
    from app.main import app

    return json.dumps(app.openapi(), ensure_ascii=False, indent=2) + "\n"


def export_openapi(path: Path = OPENAPI_PATH) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(openapi_json(), encoding="utf-8", newline="\n")
    return path


def download_image_model() -> None:
    from app.integrations import clip_text, image_embedding
    from app.modules.imagesearch import similar

    print(f"Tải {image_embedding.MODEL_NAME} (MIT) từ {image_embedding.SOURCE_URL}")

    def progress(done: int, total: int) -> None:
        print(f"\r  {done / 2**20:6.0f} / {total / 2**20:.0f} MB", end="", flush=True)

    try:
        path = image_embedding.download_model(progress=progress)
        print(f"\nĐã lưu {path} (đã kiểm tra vector tham chiếu).")
        print("Tải phần văn bản (text tower + tokenizer) để so ảnh với loại sản phẩm")
        text_path = clip_text.download(progress=progress)
        print(f"\nĐã lưu {text_path} (đã kiểm tra vector tham chiếu).")
        similar.type_vectors()  # computed once, cached next to the model
    except Exception as exc:  # network, disk or checksum problem: say so, the app keeps working at the basic level
        sys.exit(f"\nKhông tải được mô hình: {exc}")
    print("Chạy tiếp: python -m app.cli rebuild-image-vectors")


def rebuild_image_vectors(everything: bool) -> None:
    from app.modules.imagesearch import vectors

    with new_session() as s:
        try:
            done, failed = vectors.rebuild(s, everything)
        except RuntimeError as exc:
            sys.exit(str(exc))
        s.commit()
    print(f"Đã tính {done} vector ảnh" + (f", {failed} ảnh không đọc được (thiếu tệp?)" if failed else ""))


def grant_moderator_complaints(ask=input) -> int:
    from sqlalchemy import text

    from app.core.config import ROOT_DIR
    from app.dbtools import split_sql

    grants = text("""SELECT p.permission_code, rp.max_amount, rp.role_id, rp.permission_id FROM role_permission rp JOIN role r ON r.role_id = rp.role_id
                     JOIN permission p ON p.permission_id = rp.permission_id
                     WHERE r.role_name = 'Moderator' AND p.permission_code IN ('COMPLAINT_HANDLE', 'REFUND_APPROVE') ORDER BY 1""")
    with new_session() as s:
        name = s.scalar(text("SELECT DATABASE()"))
        before = s.execute(grants).all()
        print(f"Database '{name}': cấp cho vai trò Moderator quyền COMPLAINT_HANDLE và REFUND_APPROVE (tối đa 500.000đ).")
        if ask(f"Gõ đúng tên database ({name}) để tiếp tục: ").strip() != name:
            print("Đã hủy, không thay đổi gì.")
            return 1
        for stmt in split_sql((ROOT_DIR / "db" / "seed" / "04_moderator_complaints.sql").read_text(encoding="utf-8")):
            if not stmt.upper().startswith("USE "):  # stay on the database of DATABASE_URL
                s.execute(text(stmt))
        after = s.execute(grants).all()
        for code, limit, role_id, permission_id in after:
            if code not in {row[0] for row in before}:
                record(s, Actor.system(), "ROLE_PERMISSION", f"{role_id}/{permission_id}", "GRANT",
                       new={"permission": code, "max_amount": None if limit is None else int(limit)},
                       reason="Quyết định của chủ dự án 2026-12-24")
        s.commit()
    if len(after) != 2:
        print("Thiếu vai trò hoặc quyền: đã chạy db/seed/01_roles_permissions.sql chưa?")
        return 1
    for code, limit, *_ in after:
        print(f"  {code}: {'có' if limit is None else f'có, tối đa {int(limit):,}đ'.replace(',', '.')}")
    print("Không có gì mới (đã cấp từ trước)." if before == after else "Xong. Có hiệu lực ngay, không cần khởi động lại.")
    return 0


def correct_batch_stock(database: str | None = None, include_edited: bool = False, ask=input) -> int:
    import os

    from sqlalchemy import text
    from sqlalchemy.engine import make_url

    from app.core.config import get_settings
    from app.core.db import reset_engine
    from app.modules.orders import stock

    if database:
        os.environ["DATABASE_URL"] = make_url(get_settings().database_url).set(database=database).render_as_string(hide_password=False)
        get_settings.cache_clear()
        reset_engine()
    with new_session() as s:
        name = s.scalar(text("SELECT DATABASE()"))
        found = stock.find_corrections(s, include_edited)
        todo, skipped = [c for c in found if c.missing], [c for c in found if c.counted]
        shops = stock.shop_names(s, [c.product_id for c in found])
        print(f"Database '{name}': {len(todo)} lô có hàng đã giao nhưng chưa trừ khỏi tồn.")
        for c in todo:
            print(f"  Lô {c.batch_code} (#{c.batch_id}, {shops[c.product_id]}): tồn {c.on_hand}, đã giao chưa trừ {c.missing}, "
                  f"đang giữ {c.reserved} -> {c.corrected}" + (f"  (đã bán vượt {c.oversold})" if c.oversold else ""))
        if skipped:
            print("Không đụng tới các đơn giao TRƯỚC lần cửa hàng tự nhập lại số tồn, vì số đó có thể đã trừ rồi:")
            for c in skipped:
                print(f"  Lô {c.batch_code} (#{c.batch_id}, {shops[c.product_id]}): tồn {c.on_hand}, đã giao trước đó {c.counted}")
            print("  Nếu chắc chắn chưa trừ, chạy lại với --include-edited.")
        s.rollback()  # nothing stays locked or read while the question waits
        if not todo:
            print("Không có gì để sửa.")
            return 0
        if ask(f"Gõ đúng tên database ({name}) để sửa: ").strip() != name:
            print("Đã hủy, không thay đổi gì.")
            return 1
        changed = stock.apply_corrections(s, include_edited)
        s.commit()
    print(f"Đã sửa {len(changed)} lô, trừ {sum(c.missing for c in changed)} sản phẩm. Mỗi lô có một dòng trong nhật ký.")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="cmd", required=True)
    cs = sub.add_parser("create-staff", help="Tạo tài khoản nhân viên")
    cs.add_argument("--email", required=True)
    cs.add_argument("--name", required=True)
    cs.add_argument("--role", action="append", required=True, help="Moderator / Support / Administrator; lặp lại để gán nhiều vai trò")
    eo = sub.add_parser("export-openapi", help="Ghi mô tả API ra docs/openapi.json")
    eo.add_argument("--out", type=Path, default=OPENAPI_PATH)
    sub.add_parser("run-jobs", help="Chạy các job định kỳ một lần (hủy đơn ONLINE chưa thanh toán sau 30 phút)")
    sub.add_parser("download-image-model", help="Tải mô hình tìm kiếm bằng ảnh (OpenCLIP ViT-B/32, ~350 MB) vào IMAGE_MODEL_DIR")
    sub.add_parser("grant-moderator-complaints", help="Cấp quyền xử lý khiếu nại và hoàn tiền cho Moderator (db/seed/04)")
    st = sub.add_parser("correct-batch-stock", help="Trừ tồn cho các đơn đã giao trước khi hệ thống tự trừ (xem trước, hỏi rồi mới sửa)")
    st.add_argument("--database", metavar="TÊN", help="database khác trên cùng máy chủ, ví dụ is_backend_history (mặc định: DATABASE_URL)")
    st.add_argument("--include-edited", action="store_true", help="tính cả đơn giao trước lần cửa hàng tự nhập lại số tồn")
    rv = sub.add_parser("rebuild-image-vectors", help="Tính lại image_vector cho ảnh của các phiên bản đã duyệt")
    rv.add_argument("--all", action="store_true", help="tính lại cả những ảnh đã có vector")
    args = parser.parse_args()
    if args.cmd == "download-image-model":
        download_image_model()
        return
    if args.cmd == "rebuild-image-vectors":
        rebuild_image_vectors(args.all)
        return
    if args.cmd == "grant-moderator-complaints":
        sys.exit(grant_moderator_complaints())
    if args.cmd == "correct-batch-stock":
        sys.exit(correct_batch_stock(args.database, args.include_edited))
    if args.cmd == "export-openapi":
        print(f"Đã ghi {export_openapi(args.out)}")
    elif args.cmd == "run-jobs":
        from app.jobs import run_all_once

        print(run_all_once())
    elif args.cmd == "create-staff":
        print(f"Đã tạo staff_id={create_staff(args.email, args.name, args.role)}")


if __name__ == "__main__":
    main()
