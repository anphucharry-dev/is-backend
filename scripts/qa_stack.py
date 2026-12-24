"""An isolated copy of the site for browser testing: TEST database, backend :8010, web :5180, own upload folder.

    .venv\\Scripts\\python -m scripts.qa_stack reset    recreate the TEST database (schema + seeds), empty var/qa/uploads
    .venv\\Scripts\\python -m scripts.qa_stack start    start backend :8010 and Vite :5180 (PIDs in var/qa/pids.json)
    .venv\\Scripts\\python -m scripts.qa_stack load     staff accounts + demo data through the API
    .venv\\Scripts\\python -m scripts.qa_stack stop     stop only the processes this script started
    .venv\\Scripts\\python -m scripts.qa_stack run -- <command ...>    run a command with this stack's settings

The test database URL comes from the app settings and is never printed; a name that does not end in "_test" is
refused, so the demo database and var/uploads are never touched. Never run pytest while this stack is up: the tests
drop the same database. Every account uses one throwaway password derived in memory from the local JWT secret
(QA_PASSWORD in the environment of `run`); it is not written anywhere."""

import hashlib
import hmac
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
QA_DIR = ROOT / "var" / "qa"
UPLOADS = QA_DIR / "uploads"
PIDS = QA_DIR / "pids.json"
API_PORT, WEB_PORT = 8010, 5180
SEEDS = ["01_roles_permissions.sql", "02_reference_data.sql", "03_m7_permissions.sql",
         "04_moderator_complaints.sql"]
MODERATOR = "qa.moderator@example.com"
STAFF = {MODERATOR: ("QA Kiểm duyệt", ["Moderator"]), "qa.support@example.com": ("QA Hỗ trợ", ["Support"]),
         "qa.admin@example.com": ("QA Quản trị", ["Administrator"])}


def _derived(label: str) -> str:
    from app.core.config import get_settings
    return hmac.new(get_settings().jwt_secret.encode(), f"qa-stack:{label}".encode(), hashlib.sha256).hexdigest()


def stack_env() -> dict[str, str]:
    from app.core.config import get_settings

    url = os.environ.get("QA_STACK_URL") or get_settings().test_database_url
    if not (make_url(url).database or "").endswith("_test"):
        raise SystemExit("Từ chối: TEST_DATABASE_URL phải trỏ tới database có tên kết thúc bằng _test.")
    return dict(os.environ, DATABASE_URL=url, UPLOAD_DIR=str(UPLOADS), JWT_SECRET=_derived("jwt"), DEMO_MODE="true",
                CORS_ORIGINS=f"http://localhost:{WEB_PORT}", VITE_API_URL=f"http://localhost:{API_PORT}",
                QA_PASSWORD="Qa1-" + _derived("password")[:20], PYTHONIOENCODING="utf-8", PYTHONUTF8="1",
                QA_API=f"http://localhost:{API_PORT}", QA_WEB=f"http://localhost:{WEB_PORT}")


def _listening(port: int) -> bool:
    for family, host in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        with socket.socket(family, socket.SOCK_STREAM) as s:
            s.settimeout(0.5)
            if s.connect_ex((host, port)) == 0:
                return True
    return False


def reset(env: dict[str, str]) -> None:
    from app.dbtools import recreate_database, split_sql

    if _listening(API_PORT):
        raise SystemExit("Backend QA đang chạy: chạy 'stop' trước khi reset.")
    recreate_database(env["DATABASE_URL"])
    engine = create_engine(env["DATABASE_URL"], future=True)
    try:
        with engine.begin() as conn:
            for name in SEEDS:
                for stmt in split_sql((ROOT / "db" / "seed" / name).read_text(encoding="utf-8")):
                    if not stmt.upper().startswith("USE "):  # the seeds name the demo database; stay on *_test
                        assert "USE is_backend" not in stmt, name
                        conn.execute(text(stmt))
                assert conn.execute(text("SELECT DATABASE()")).scalar().endswith("_test")
    finally:
        engine.dispose()
    shutil.rmtree(UPLOADS, ignore_errors=True)
    UPLOADS.mkdir(parents=True)
    print("Database test và thư mục tải lên của QA đã được làm mới.")


def start(env: dict[str, str]) -> None:
    QA_DIR.mkdir(parents=True, exist_ok=True)
    for port in (API_PORT, WEB_PORT):
        if _listening(port):
            raise SystemExit(f"Cổng {port} đang được dùng; không khởi động.")
    flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    vite = ROOT / "frontend" / "node_modules" / "vite" / "bin" / "vite.js"
    node = shutil.which("node") or r"C:\Program Files\nodejs\node.exe"
    commands = {"backend": ([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(API_PORT)], ROOT),
                "web": ([node, str(vite), "--port", str(WEB_PORT), "--strictPort", "--bypass-lock"], ROOT / "frontend")}
    pids = {}
    for name, (command, cwd) in commands.items():
        with (QA_DIR / f"{name}.log").open("w", encoding="utf-8") as log:
            pids[name] = subprocess.Popen(command, cwd=cwd, env=env, stdout=log, stderr=log, stdin=subprocess.DEVNULL,
                                          creationflags=flags).pid
    PIDS.write_text(json.dumps(pids))
    deadline = time.time() + 90
    while time.time() < deadline and not (_listening(API_PORT) and _listening(WEB_PORT)):
        time.sleep(0.5)
    print(f"backend :{API_PORT} {'OK' if _listening(API_PORT) else 'LỖI'}, web :{WEB_PORT} {'OK' if _listening(WEB_PORT) else 'LỖI'}")


def stop() -> None:
    if not PIDS.is_file():
        print("Không có tiến trình nào do script này khởi động.")
        return
    for name, pid in json.loads(PIDS.read_text()).items():
        if os.name == "nt":  # the venv launcher has a child: stop this PID and what it started, nothing else
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, check=False)
        else:
            os.kill(pid, 15)
        print(f"đã dừng {name} (PID {pid})")
    PIDS.unlink()


_CREATE_STAFF = """
import json, os, sys, getpass
getpass.getpass = lambda *_: os.environ["QA_PASSWORD"]
from app.cli import create_staff
for email, (name, roles) in json.loads(sys.argv[1]).items():
    create_staff(email, name, roles)
"""


def load(env: dict[str, str]) -> int:
    subprocess.run([sys.executable, "-c", _CREATE_STAFF, json.dumps(STAFF)], cwd=ROOT, env=env, check=True)
    env = dict(env, DEMO_MOD_EMAIL=MODERATOR, DEMO_MOD_PASSWORD=env["QA_PASSWORD"], DEMO_SELLER_PASSWORD=env["QA_PASSWORD"],
               DEMO_BUYER_EMAIL="qa.buyer@example.com", DEMO_BUYER_PASSWORD=env["QA_PASSWORD"])
    return subprocess.call([sys.executable, "-m", "scripts.load_demo_data", "--base-url", env["QA_API"]], cwd=ROOT, env=env)


def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    action = argv[0] if argv else ""
    if action == "stop":
        stop()
        return 0
    if action not in ("reset", "start", "load", "run"):
        print(__doc__)
        return 2
    env = stack_env()
    if action == "run":
        command = argv[2:] if argv[1:2] == ["--"] else argv[1:]
        if command[0] == "python":
            command[0] = sys.executable
        return subprocess.call([shutil.which(command[0]) or command[0], *command[1:]], cwd=ROOT, env=env)
    if action == "load":
        return load(env)
    (reset if action == "reset" else start)(env)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
