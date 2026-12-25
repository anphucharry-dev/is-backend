"""scripts/reset_demo.py: the demo accounts of the staff area (docs/qa/ADMIN_PLAN.md, "Demo accounts").

The script really drops a database, so here its step 1 is replaced and every program it starts is caught: `create-staff`
runs in this process on the test database with a pretended keyboard, the other programs are only written down."""

import getpass
import sys
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.engine import make_url

from app import cli
from app.core.config import get_settings
from app.core.security import verify_password
from app.models import AuditLog, Role, Staff, StaffRole
from scripts import reset_demo
from tests.integration.test_seed import _load_seed

ADMIN, SUPPORT, MODERATOR = "admin@demo.example.com", "hotro@demo.example.com", "kiemduyet@demo.example.com"
PASSWORDS = {ADMIN: "Quan-tri-rieng-1", SUPPORT: "Ho-tro-rieng-2", MODERATOR: "Kiem-duyet-3"}


class Keyboard:
    """Answers the prompts, starts nothing outside this process, and remembers everything that left the script."""

    def __init__(self) -> None:
        self.creating: str | None = None  # whose password create-staff is asking for
        self.commands: list[list[str]] = []
        self.environments: list[dict] = []
        self.asked: list[tuple[str | None, str]] = []
        self.emails = [MODERATOR]  # answers to "Email moderator"; the last one is repeated
        self.mistakes: dict[str, int] = {}  # how often the second typing of a password differs

    def line(self, prompt: str = "") -> str:
        text = prompt.lower()
        if "tên database" in text:
            return make_url(get_settings().database_url).database
        if "email moderator" in text:
            return self.emails.pop(0) if len(self.emails) > 1 else self.emails[0]
        if "email người mua" in text:
            return "nguoimua@demo.example.com"
        return ""  # Enter: the default

    def password(self, prompt: str = "", stream=None) -> str:
        self.asked.append((self.creating, prompt))
        if self.creating is None:
            return "Mat-khau-khac-9"
        if len([1 for who, _ in self.asked if who == self.creating]) % 2 == 0 and self.mistakes.get(self.creating, 0) > 0:
            self.mistakes[self.creating] -= 1
            return "go-nham"
        return PASSWORDS[self.creating]

    def call(self, command, *args, env=None, **kwargs) -> int:
        command = [str(c) for c in command]
        self.commands.append(command)
        self.environments.append(dict(env or {}))
        if "create-staff" not in command:
            return 0
        assert command[1:3] == ["-m", "app.cli"], command
        self.creating = command[command.index("--email") + 1]
        argv, sys.argv = sys.argv, ["app.cli", *command[3:]]
        try:
            cli.main()
            return 0
        except SystemExit as exc:
            if isinstance(exc.code, str):
                print(exc.code)
            return 0 if exc.code in (None, 0) else 1
        finally:
            sys.argv, self.creating = argv, None


@pytest.fixture
def run(session, monkeypatch, tmp_path):
    _load_seed()
    settings = get_settings()
    assert make_url(settings.database_url).database.endswith("_test")
    monkeypatch.setattr(settings, "upload_dir", tmp_path)
    monkeypatch.setattr(reset_demo, "reset_database", lambda *a, **k: None)
    for name in ("DEMO_MOD_PASSWORD", "DEMO_SELLER_PASSWORD", "DEMO_BUYER_EMAIL", "DEMO_BUYER_PASSWORD"):
        monkeypatch.delenv(name, raising=False)
    keyboard = Keyboard()
    monkeypatch.setattr("builtins.input", keyboard.line)
    monkeypatch.setattr(getpass, "getpass", keyboard.password)
    for name in ("call", "run", "check_call", "Popen", "check_output"):
        monkeypatch.setattr(reset_demo.subprocess, name, keyboard.call)

    def go():
        return reset_demo.main(), keyboard
    go.keyboard = keyboard
    return go


def staff_with_roles(session) -> dict[str, list[str]]:
    session.expire_all()
    rows = session.execute(select(Staff.email, Role.role_name).join(StaffRole, StaffRole.staff_id == Staff.staff_id)
                           .join(Role, Role.role_id == StaffRole.role_id).order_by(Staff.staff_id)).all()
    found: dict[str, list[str]] = {}
    for email, role in rows:
        found.setdefault(email, []).append(role)
    return found


def test_the_demo_accounts_get_their_role_and_no_password_is_left_anywhere(session, run, capfd):
    code, keyboard = run()
    out = "".join(capfd.readouterr())
    assert code == 0, out
    assert staff_with_roles(session) == {MODERATOR: ["Moderator"], ADMIN: ["Administrator"], SUPPORT: ["Support"]}
    people = {s.email: s for s in session.scalars(select(Staff))}
    assert all(p.is_active and p.full_name.strip() for p in people.values())
    for email, password in PASSWORDS.items():
        assert verify_password(password, people[email].password_hash), email  # the one typed at its own prompt
        assert len([1 for who, _ in keyboard.asked if who == email]) == 2, email  # typed twice, by create-staff itself
    # Nowhere in the open: not on the screen, not in a command line (every user can read those), not in the log or the tables.
    log = " ".join(f"{a.old_value} {a.new_value} {a.reason}" for a in session.scalars(select(AuditLog)))
    stored = " ".join(str(getattr(p, c.name)) for p in people.values() for c in Staff.__table__.columns)
    for password in [*PASSWORDS.values(), "Mat-khau-khac-9"]:
        assert password not in out and password not in log and password not in stored
        assert not any(password in part for command in keyboard.commands for part in command)
    # The loader needs the passwords it is given; the two new ones are none of its business.
    for env in keyboard.environments:
        assert not {PASSWORDS[ADMIN], PASSWORDS[SUPPORT]} & set(env.values())


def test_a_second_run_makes_no_second_account(session, run):
    run()
    before = [(s.staff_id, s.email, s.password_hash) for s in session.scalars(select(Staff).order_by(Staff.staff_id))]
    run()  # here step 1 did not empty the tables, so the accounts exist already
    session.expire_all()
    assert [(s.staff_id, s.email, s.password_hash) for s in session.scalars(select(Staff).order_by(Staff.staff_id))] == before
    assert staff_with_roles(session) == {MODERATOR: ["Moderator"], ADMIN: ["Administrator"], SUPPORT: ["Support"]}


def test_the_address_of_another_account_is_not_taken_for_the_moderator(session, run, capfd):
    run.keyboard.emails = [ADMIN, SUPPORT.upper(), MODERATOR]
    code, _ = run()
    assert code == 0 and capfd.readouterr().out.count("Hãy nhập địa chỉ khác") == 2
    assert staff_with_roles(session) == {MODERATOR: ["Moderator"], ADMIN: ["Administrator"], SUPPORT: ["Support"]}


def test_a_typing_mistake_gets_two_more_tries_and_a_failure_says_what_to_do(session, run, capfd):
    run.keyboard.mistakes = {ADMIN: 2, SUPPORT: 3}
    code, keyboard = run()
    out = capfd.readouterr().out
    assert code == 1 and "Chưa xong: hãy chạy lại lệnh này từ đầu." in out
    assert staff_with_roles(session) == {MODERATOR: ["Moderator"], ADMIN: ["Administrator"]}  # the third try of ADMIN was right
    assert not any("load_demo_data" in part for command in keyboard.commands for part in command)  # it stopped there
    assert "go-nham" not in out and not any(p in out for p in PASSWORDS.values())


def test_the_script_holds_no_password_and_refuses_a_test_database(tmp_path):
    source = Path(reset_demo.__file__).read_text(encoding="utf-8")
    assert "--password" not in source and "write_text" not in source and ".open(" not in source
    keep = tmp_path / "giu-lai.txt"
    keep.write_text("x", encoding="utf-8")
    with pytest.raises(SystemExit, match="Từ chối"):
        reset_demo.reset_database(get_settings().database_url, tmp_path)
    assert keep.exists()
