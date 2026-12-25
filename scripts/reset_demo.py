"""Reset the DEMO database to a clean, loaded state. Run it yourself; nothing here is automatic.

    .venv\Scripts\python -m scripts.reset_demo            (or scripts\reset_demo.ps1)

Steps: (1) drop and recreate the database named in DATABASE_URL, run docs/schema.sql and db/seed 01-04 and empty the
upload folder; (2) create a moderator, an administrator (admin@demo.example.com) and a support person
(hotro@demo.example.com) with `python -m app.cli create-staff` (each password is typed at that program's own prompt,
never stored; an account that exists is left as it is); (3) after you start the backend with DEMO_MODE=true, run scripts/load_demo_data.py;
(4) compute the image-search vectors of the approved photos (`python -m app.cli rebuild-image-vectors`; skipped with
a message when the image model is not downloaded).
Passwords for the loader are taken from DEMO_* environment variables or typed at a prompt; they are passed to the
loader's environment only and are never written anywhere. This deletes ALL data in the database: it asks you to type
the database name first. The test database (name ending _test) is refused."""

import getpass
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app.core.config import ROOT_DIR, get_settings
from app.dbtools import recreate_database, split_sql

SEEDS = ["01_roles_permissions.sql", "02_reference_data.sql", "03_m7_permissions.sql",
         "04_moderator_complaints.sql"]
PYTHON = sys.executable
STAFF = [("admin@demo.example.com", "Quản trị demo", "Administrator"), ("hotro@demo.example.com", "Hỗ trợ demo", "Support")]


def reset_database(url: str, upload_dir: Path) -> None:
    db_name = make_url(url).database or ""
    if not re.fullmatch(r"[A-Za-z0-9_]+", db_name) or db_name.endswith("_test"):
        raise SystemExit(f"Từ chối: DATABASE_URL trỏ tới '{db_name}'. Chỉ reset DB demo (không phải *_test).")
    print(f"Xóa và tạo lại '{db_name}' từ docs/schema.sql …")
    recreate_database(url)
    engine = create_engine(url, future=True)
    try:
        with engine.connect() as conn:
            for name in SEEDS:
                print(f"Seed {name} …")
                for stmt in split_sql((ROOT_DIR / "db" / "seed" / name).read_text(encoding="utf-8")):
                    conn.execute(text(stmt))
            conn.commit()
    finally:
        engine.dispose()
    if upload_dir.exists():
        for child in upload_dir.iterdir():
            shutil.rmtree(child) if child.is_dir() else child.unlink()
        print(f"Đã dọn thư mục tệp tải lên {upload_dir}")


def ask(prompt: str, default: str = "") -> str:
    text_in = input(f"{prompt}{f' [{default}]' if default else ''}: ").strip()
    return text_in or default


def staff_exists(url: str, email: str) -> bool:
    engine = create_engine(url, future=True)
    try:
        with engine.connect() as conn:
            return conn.scalar(text("SELECT COUNT(*) FROM staff WHERE LOWER(email) = :email"), {"email": email.lower()}) > 0
    finally:
        engine.dispose()


def create_account(url: str, email: str, name: str, role: str) -> bool:
    """create-staff asks for the password itself, so it never passes through this script. A typing mistake gets two more tries."""
    if staff_exists(url, email):
        print(f"Đã có tài khoản {email}, giữ nguyên.")
        return True
    print(f"\nTài khoản {email}, vai trò {role} (mật khẩu được hỏi ngay sau đây, không lưu ở đâu).")
    command = [PYTHON, "-m", "app.cli", "create-staff", "--email", email, "--name", name, "--role", role]
    return any(subprocess.call(command, cwd=ROOT_DIR) == 0 for _ in range(3))


def main() -> int:
    settings = get_settings()
    db_name = make_url(settings.database_url).database
    print(f"Sẽ XÓA TOÀN BỘ dữ liệu trong database '{db_name}' và thư mục {settings.upload_dir}.")
    if input(f"Gõ đúng tên database ({db_name}) để tiếp tục: ").strip() != db_name:
        print("Đã hủy, không thay đổi gì.")
        return 1
    reset_database(settings.database_url, settings.upload_dir)

    print("\nTạo ba tài khoản nhân viên: kiểm duyệt, quản trị, hỗ trợ.")
    while (email := ask("Email moderator")).lower() in {address for address, _, _ in STAFF}:
        print("Địa chỉ này dành cho tài khoản quản trị hoặc hỗ trợ. Hãy nhập địa chỉ khác.")
    name = ask("Tên hiển thị", "Kiểm duyệt demo")
    if not all(create_account(settings.database_url, *account) for account in [(email, name, "Moderator"), *STAFF]):
        print("Chưa xong: hãy chạy lại lệnh này từ đầu.")
        return 1

    print("\nBây giờ hãy (khởi động lại) backend với DEMO_MODE=true, ví dụ:")
    print('  $env:DEMO_MODE = "true"; .venv\\Scripts\\python -m uvicorn app.main:app')
    input("Khi backend đã chạy, nhấn Enter để nạp dữ liệu demo …")
    env = dict(os.environ, DEMO_MOD_EMAIL=email)
    env["DEMO_MOD_PASSWORD"] = os.environ.get("DEMO_MOD_PASSWORD") or getpass.getpass("Mật khẩu moderator (vừa đặt): ")
    env["DEMO_SELLER_PASSWORD"] = os.environ.get("DEMO_SELLER_PASSWORD") or getpass.getpass("Mật khẩu chung cho 5 nhà bán demo (đặt mới): ")
    if not env.get("DEMO_BUYER_EMAIL") and ask("Tạo người mua demo để có đơn mẫu và nhãn 'Đã bán'? (y/n)", "y").lower().startswith("y"):
        env["DEMO_BUYER_EMAIL"] = ask("Email người mua demo")
        env["DEMO_BUYER_PASSWORD"] = os.environ.get("DEMO_BUYER_PASSWORD") or getpass.getpass("Mật khẩu người mua demo (đặt mới): ")
    base = ask("Địa chỉ backend", "http://localhost:8000")
    code = subprocess.call([PYTHON, "-m", "scripts.load_demo_data", "--base-url", base], cwd=ROOT_DIR, env=env)
    # The backend already computes vectors when the moderator approves; this fills any it could not (no model then).
    subprocess.call([PYTHON, "-m", "app.cli", "rebuild-image-vectors"], cwd=ROOT_DIR)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
