"""Test setup.

Integration tests run against a real MySQL database (CHECK constraints, triggers and
SELECT ... FOR UPDATE must behave as in production). TEST_DATABASE_URL in .env names it;
the name must end with "_test" because the database is dropped and recreated from
docs/schema.sql once per test session. Every test starts with empty tables.
"""

import os
import re
import tempfile

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url

from app.core.config import get_settings

_settings = get_settings()
os.environ["DATABASE_URL"] = _settings.test_database_url
os.environ["UPLOAD_DIR"] = tempfile.mkdtemp(prefix="is-backend-uploads-")
os.environ.setdefault("JWT_SECRET", "test-secret-test-secret-test-secret")
# Tests never call the real OCR program; tests that need OCR use the fake_ocr fixture.
os.environ["OCR_ENGINE"] = "none"
# Image search runs at the basic level unless a test installs the fake_embedder fixture (no model weights needed).
os.environ["IMAGE_SEARCH_ENGINE"] = "basic"
# Scheduled jobs never run on their own in tests; tests call the job functions directly.
os.environ["SCHEDULER_ENABLED"] = "false"
os.environ["DEMO_MODE"] = "false"
os.environ.setdefault("GATEWAY_SECRET", "test-gateway-secret")
# Lowest bcrypt cost: hashing stays real bcrypt, only cheaper (production default is 12).
os.environ["BCRYPT_ROUNDS"] = "4"
get_settings.cache_clear()

TEST_URL = get_settings().database_url
_db_name = make_url(TEST_URL).database or ""
assert _db_name.endswith("_test"), f"Refusing to run tests against database {_db_name!r}: name must end with _test"

_db_state: dict[str, object] = {}


def _prepare_database() -> None:
    if "ready" in _db_state:
        if _db_state["ready"] is not True:
            pytest.skip(str(_db_state["ready"]))
        return
    from app.dbtools import recreate_database

    try:
        recreate_database(TEST_URL)
    except Exception as exc:  # noqa: BLE001 - report any connection problem as a skip reason
        _db_state["ready"] = f"MySQL test database unavailable ({type(exc).__name__}: {exc}). See README: set TEST_DATABASE_URL in .env."
        pytest.skip(str(_db_state["ready"]))
    _db_state["ready"] = True


def _dirty_tables(conn) -> list[str]:
    """Tables the previous test left rows in, or whose AUTO_INCREMENT moved (rows inserted then deleted).
    Only these are cleaned: every test still starts with empty tables and IDs from 1, without paying
    for DELETE + ALTER on every table each time."""
    conn.execute(text("SET SESSION information_schema_stats_expiry = 0"))  # exact AUTO_INCREMENT values
    rows = conn.execute(text("SELECT TABLE_NAME, AUTO_INCREMENT FROM information_schema.TABLES "
                             "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_TYPE = 'BASE TABLE'")).all()
    probe = " UNION ALL ".join(f"(SELECT '{name}' FROM `{name}` LIMIT 1)" for name, _ in rows)
    non_empty = {r[0] for r in conn.execute(text(probe))} if rows else set()
    return [name for name, auto in rows if name in non_empty or (auto or 1) > 1]


@pytest.fixture
def db_ready():
    _prepare_database()
    from app.core.db import get_engine, reset_engine

    reset_engine()
    engine = get_engine()
    with engine.begin() as conn:
        dirty = _dirty_tables(conn)
        if dirty:
            conn.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
            for t in dirty:
                # audit_log refuses DELETE (trigger); TRUNCATE is DDL and bypasses it on purpose, tests only.
                conn.execute(text(f"TRUNCATE TABLE `{t}`" if t == "audit_log" else f"DELETE FROM `{t}`"))
                conn.execute(text(f"ALTER TABLE `{t}` AUTO_INCREMENT = 1"))
            conn.execute(text("SET FOREIGN_KEY_CHECKS = 1"))
    yield engine


@pytest.fixture
def fake_embedder():
    """Replace the image model (app/integrations/image_embedding.py) with tests.fakes.FakeEmbedder for one test."""
    from app.integrations import image_embedding
    from tests.fakes import FakeEmbedder

    embedder = FakeEmbedder()
    image_embedding.set_embedder(embedder)
    yield embedder
    image_embedding.set_embedder(None)


@pytest.fixture
def fake_ocr():
    """Replace the OCR engine (app/integrations/ocr.py) with tests.fakes.FakeOcr for one test."""
    from app.integrations import ocr
    from tests.fakes import FakeOcr

    engine = FakeOcr()
    ocr.set_engine(engine)
    yield engine
    ocr.set_engine(None)


class FixedClock:
    """clock.now() / clock.today() frozen at .value; move it with .advance(seconds=...)."""

    def __init__(self, value):
        self.value = value

    def advance(self, **delta):
        from datetime import timedelta
        self.value = self.value + timedelta(**delta)


@pytest.fixture
def fixed_clock(monkeypatch):
    from app.core import clock

    fc = FixedClock(clock.now())
    monkeypatch.setattr(clock, "now", lambda: fc.value)
    monkeypatch.setattr(clock, "today", lambda: fc.value.date())
    return fc


@pytest.fixture
def demo_client(db_ready, monkeypatch):
    """An app built with DEMO_MODE=true (the /demo/* routes exist)."""
    from fastapi.testclient import TestClient

    from app.main import create_app

    monkeypatch.setenv("DEMO_MODE", "true")
    get_settings.cache_clear()
    try:
        with TestClient(create_app()) as c:
            c.event_hooks = {"request": [], "response": [_check_response]}
            yield c
    finally:
        monkeypatch.setenv("DEMO_MODE", "false")
        get_settings.cache_clear()


@pytest.fixture
def session(db_ready):
    from app.core.db import new_session

    s = new_session()
    try:
        yield s
    finally:
        s.rollback()
        s.close()


@pytest.fixture
def client(db_ready):
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        c.event_hooks = {"request": [], "response": [_check_response]}
        yield c


_ISO_DATETIME = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}")
_HAS_OFFSET = re.compile(r"(Z|[+-]\d{2}:\d{2})$")


def _check_response(response) -> None:
    response.read()
    if response.headers.get("content-type", "").startswith("application/json"):
        _datetimes_have_offset(response.json(), f"{response.request.method} {response.request.url.path}")
    if response.status_code >= 400:
        _error_is_declared(response)


def _datetimes_have_offset(value, where: str, at: str = "$") -> None:
    """business-rules.md "Time convention": every datetime in a response carries its UTC offset."""
    if isinstance(value, dict):
        for k, v in value.items():
            _datetimes_have_offset(v, where, f"{at}.{k}")
    elif isinstance(value, list):
        for i, v in enumerate(value):
            _datetimes_have_offset(v, where, f"{at}[{i}]")
    elif isinstance(value, str) and _ISO_DATETIME.match(value):
        assert _HAS_OFFSET.search(value), f"{where}: {at} = {value!r} has no UTC offset"


def _error_is_declared(response) -> None:
    """Every error the API returns during a test must be declared in OpenAPI for that endpoint
    (status and error.code). Keeps the documented responses honest."""
    from app.core.errors import declared_error_codes
    from app.main import app

    request = response.request
    spec = app.openapi()
    path = next((t for t in spec["paths"]
                 if re.fullmatch(re.sub(r"\{[^}]+\}", "[^/]+", t), request.url.path)
                 and request.method.lower() in spec["paths"][t]), None)
    if path is None:
        return  # 404/405 for an unknown path: nothing to declare
    code = response.json()["error"]["code"]
    declared = declared_error_codes(spec, path, request.method).get(response.status_code, set())
    assert code in declared, (
        f"{request.method} {path} returned {response.status_code} {code}, "
        f"not declared in OpenAPI (declared: {sorted(declared)})")
