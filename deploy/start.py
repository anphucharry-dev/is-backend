"""Start the online copy: python -m deploy.start (the Dockerfile does it).

First start on an empty database: tables, seed, three staff accounts, then the simulated catalogue through the API.
Later starts find the data and only start the site. Tables with data in them are never dropped.

Variables: MYSQL_URL (or DATABASE_URL) and DEMO_PASSWORD (one password for every demo account; typed on the host's
page, never committed). Uploads and the generated secrets live in the volume (RAILWAY_VOLUME_MOUNT_PATH or DATA_DIR)."""

import os
import re
import secrets
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PORT = os.environ.get("PORT", "8080")
STAFF = [("mod@demo.example.com", "Kiểm duyệt demo", "Moderator"), ("admin@demo.example.com", "Quản trị demo", "Administrator"),
         ("hotro@demo.example.com", "Hỗ trợ demo", "Support")]
BUYER = "buyer@demo.example.com"


def say(text: str) -> None:
    print(f"[deploy] {text}", flush=True)


def stop(text: str) -> None:
    say(f"DỪNG: {text}")
    sys.exit(1)


def database_url(raw: str) -> str:
    """mysql://user:pass@host:port/name as hosts give it -> the form SQLAlchemy needs."""
    url = re.sub(r"^mysql(\+\w+)?://", "mysql+pymysql://", raw.strip())
    return url if "charset=" in url else url + ("&" if "?" in url else "?") + "charset=utf8mb4"


def secret(data: Path, name: str) -> str:
    """Made once and kept in the volume, so a restart does not sign everybody out."""
    file = data / f".{name.lower()}"
    if not file.exists():
        file.touch(mode=0o600)
        file.write_text(secrets.token_urlsafe(48), encoding="ascii")
    return file.read_text(encoding="ascii")


def configure() -> Path:
    raw = os.environ.get("DATABASE_URL") or os.environ.get("MYSQL_URL")
    if not raw:
        stop("thiếu biến MYSQL_URL (địa chỉ database).")
    if len(os.environ.get("DEMO_PASSWORD", "")) < 8:
        stop("thiếu biến DEMO_PASSWORD, hoặc mật khẩu ngắn hơn 8 ký tự.")
    volume = os.environ.get("RAILWAY_VOLUME_MOUNT_PATH") or os.environ.get("DATA_DIR")
    if not volume:
        say("CẢNH BÁO: chưa gắn volume. Tệp tải lên sẽ mất ở lần khởi động sau.")
    data = Path(volume or ROOT / "var" / "online")
    data.mkdir(parents=True, exist_ok=True)
    os.environ["DATABASE_URL"] = database_url(raw)
    os.environ["UPLOAD_DIR"] = str(data / "uploads")
    for name in ("JWT_SECRET", "GATEWAY_SECRET"):
        if not os.environ.get(name):
            os.environ[name] = secret(data, name)
    os.environ.setdefault("DEMO_MODE", "true")
    os.environ.setdefault("IMAGE_SEARCH_ENGINE", "basic")  # the image model does not fit in a small free server
    return data


def wait_for_database(engine, seconds: int = 90) -> None:
    from sqlalchemy import text

    for _ in range(seconds // 3):
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return
        except Exception as exc:  # noqa: BLE001 - the database may still be starting
            reason = type(exc).__name__
        time.sleep(3)
    stop(f"không kết nối được database sau {seconds} giây ({reason}).")


def prepare_database(engine) -> None:
    """Create the tables and the seed when the database is empty, or when a first start was cut off before any account."""
    from sqlalchemy import inspect, text

    from app.dbtools import SCHEMA_PATH, split_sql

    script = SCHEMA_PATH.read_text(encoding="utf-8")
    ours = set(re.findall(r"CREATE TABLE (?:IF NOT EXISTS )?`?(\w+)`?", script))
    found = set(inspect(engine).get_table_names())
    with engine.connect() as conn:
        if found:
            if found - ours:
                stop(f"database này có bảng của chương trình khác: {', '.join(sorted(found - ours)[:5])}. Hãy dùng database trống.")
            used = [t for t in ("staff", "buyer", "seller") if t in found and conn.scalar(text(f"SELECT COUNT(*) FROM {t}"))]
            if used:
                say("Database đã có dữ liệu, giữ nguyên.")
                return
            say("Lần khởi tạo trước bị ngắt khi chưa có tài khoản nào. Làm lại từ đầu.")
            conn.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
            for table in found:
                conn.execute(text(f"DROP TABLE `{table}`"))
            conn.execute(text("SET FOREIGN_KEY_CHECKS = 1"))
        say("Tạo bảng và dữ liệu nền …")
        for stmt in split_sql(script):
            if not re.match(r"(CREATE DATABASE|USE)\b", stmt, re.I):
                conn.execute(text(stmt))
        for seed in sorted((ROOT / "db" / "seed").glob("0*.sql")):
            for stmt in split_sql(seed.read_text(encoding="utf-8")):
                if not re.match(r"USE\b", stmt, re.I):
                    conn.execute(text(stmt))
        conn.commit()


def create_accounts(engine) -> None:
    from sqlalchemy import text

    from app.cli import create_staff

    for email, name, role in STAFF:
        with engine.connect() as conn:
            exists = conn.scalar(text("SELECT COUNT(*) FROM staff WHERE LOWER(email) = :e"), {"e": email})
        if not exists:
            create_staff(email, name, [role], os.environ["DEMO_PASSWORD"])
            say(f"Đã tạo tài khoản {email}")


def load_catalogue(done: Path) -> None:
    """Beside the running site; a failed run is tried again at the next start (the loader skips what exists)."""
    import httpx

    base = f"http://127.0.0.1:{PORT}/api"
    for _ in range(60):
        try:
            if httpx.get(f"{base}/health", timeout=5).status_code == 200:
                break
        except httpx.HTTPError:
            pass
        time.sleep(1)
    say("Nạp sản phẩm mẫu, mất vài phút. Trang web đã mở được trong lúc này.")
    password = os.environ["DEMO_PASSWORD"]
    env = dict(os.environ, DEMO_MOD_EMAIL=STAFF[0][0], DEMO_MOD_PASSWORD=password, DEMO_SELLER_PASSWORD=password,
               DEMO_BUYER_EMAIL=BUYER, DEMO_BUYER_PASSWORD=password, PYTHONUTF8="1")
    code = subprocess.call([sys.executable, "-m", "scripts.load_demo_data", "--base-url", base], cwd=ROOT, env=env)
    if code == 0:
        done.touch()
        say("XONG: dữ liệu mẫu đã đủ.")
    else:
        say("Nạp dữ liệu chưa đủ, xem các dòng phía trên. Khởi động lại để nạp tiếp phần còn thiếu.")


def main() -> None:
    data = configure()
    import uvicorn

    from app.core.db import get_engine

    engine = get_engine()
    wait_for_database(engine)
    prepare_database(engine)
    create_accounts(engine)
    done = data / ".demo-loaded"
    if not done.exists():
        threading.Thread(target=load_catalogue, args=(done,), daemon=True).start()
    # one process: the 30-minute job must not run twice
    uvicorn.run("deploy.server:site", host=os.environ.get("HOST", "0.0.0.0"), port=int(PORT), proxy_headers=True, forwarded_allow_ips="*")


if __name__ == "__main__":
    main()
