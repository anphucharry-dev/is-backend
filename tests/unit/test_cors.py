"""CORS: the React frontend (another origin) may call the API. Allowed origins come from
CORS_ORIGINS, comma-separated; default http://localhost:5173 (Vite) and http://localhost:3000."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import create_app

PREFLIGHT = {"Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "authorization,content-type"}


@pytest.fixture
def make_client(monkeypatch):
    def _make(origins: str | None):
        if origins is None:
            monkeypatch.delenv("CORS_ORIGINS", raising=False)
        else:
            monkeypatch.setenv("CORS_ORIGINS", origins)
        get_settings.cache_clear()
        return TestClient(create_app())

    yield _make
    get_settings.cache_clear()


def test_default_origins():
    assert Settings(_env_file=None).cors_origin_list == ["http://localhost:5173", "http://localhost:3000"]


def test_origins_are_trimmed_and_trailing_slash_dropped():
    s = Settings(_env_file=None, cors_origins=" https://chay.vn/ , http://localhost:5173 ,, ")
    assert s.cors_origin_list == ["https://chay.vn", "http://localhost:5173"]


@pytest.mark.parametrize("origin", ["http://localhost:5173", "http://localhost:3000"])
def test_preflight_from_default_frontend_origins_is_allowed(make_client, monkeypatch, origin):
    r = make_client(None).options("/auth/buyer/login", headers={"Origin": origin, **PREFLIGHT})
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == origin
    assert "authorization" in r.headers["access-control-allow-headers"].lower()


def test_unknown_origin_gets_no_cors_header(make_client):
    r = make_client(None).options("/auth/buyer/login", headers={"Origin": "http://evil.example", **PREFLIGHT})
    assert "access-control-allow-origin" not in r.headers


def test_origins_come_from_the_environment(make_client):
    client = make_client("https://fe.chaydemo.vn")
    ok = client.options("/auth/buyer/login", headers={"Origin": "https://fe.chaydemo.vn", **PREFLIGHT})
    assert ok.headers["access-control-allow-origin"] == "https://fe.chaydemo.vn"
    old = client.options("/auth/buyer/login", headers={"Origin": "http://localhost:5173", **PREFLIGHT})
    assert "access-control-allow-origin" not in old.headers


def test_error_responses_also_carry_the_cors_header(make_client):
    # Without it the browser hides the 401 body and the frontend cannot read error.code.
    r = make_client(None).get("/buyers/me", headers={"Origin": "http://localhost:5173"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "NOT_AUTHENTICATED"
    assert r.headers["access-control-allow-origin"] == "http://localhost:5173"
