"""Admin commands. Staff accounts are created here, never with password hashes in SQL files.

    .venv\\Scripts\\python -m app.cli create-staff --email admin@san.vn --name "Quản trị" --role Administrator
The password is typed at the prompt (not shown, not stored in shell history).

    .venv\\Scripts\\python -m app.cli export-openapi
writes the API description to docs/openapi.json.

    .venv\\Scripts\\python -m app.cli run-jobs
runs the scheduled jobs once (they also run every minute inside the app when SCHEDULER_ENABLED=true)."""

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


def create_staff(email: str, name: str, roles: list[str]) -> int:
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
    args = parser.parse_args()
    if args.cmd == "export-openapi":
        print(f"Đã ghi {export_openapi(args.out)}")
    elif args.cmd == "run-jobs":
        from app.jobs import run_all_once

        print(run_all_once())
    elif args.cmd == "create-staff":
        print(f"Đã tạo staff_id={create_staff(args.email, args.name, args.role)}")


if __name__ == "__main__":
    main()
