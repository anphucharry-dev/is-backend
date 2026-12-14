"""Every endpoint documents its error responses (401/403/404/409/422) in OpenAPI, with the
error.code values it can return. tests/conftest.py also checks, during every integration
test, that each error the API actually returns was declared for that endpoint."""

import re
from pathlib import Path

import pytest

from app.core.errors import (
    AUTH_BUYER,
    AUTH_SELLER,
    AUTH_STAFF,
    ERROR_CODES,
    declared_error_codes,
)
from app.main import app

APP_DIR = Path(__file__).resolve().parents[2] / "app"
_STATUS = {"Unauthorized": 401, "Forbidden": 403, "NotFound": 404, "Conflict": 409, "Invalid": 422}
_RAISE = re.compile(r"\b(Unauthorized|Forbidden|NotFound|Conflict|Invalid)\(\s*\"([A-Z_]+)\"")


def _raised_codes() -> set[tuple[str, int]]:
    found = set()
    for path in APP_DIR.rglob("*.py"):
        for cls, code in _RAISE.findall(path.read_text(encoding="utf-8")):
            found.add((code, _STATUS[cls]))
    return found


@pytest.fixture(scope="module")
def spec():
    app.openapi_schema = None
    return app.openapi()


def _operations(spec):
    for path, item in spec["paths"].items():
        for method, op in item.items():
            yield path, method.upper(), op


def test_every_raised_code_is_registered_with_its_status():
    raised = _raised_codes()
    assert raised, "regex found no raise sites"
    assert {(c, s) for c, s in raised} <= {(c, s) for c, (s, _) in ERROR_CODES.items()} | {("VALIDATION_ERROR", 422)}


def test_every_registered_code_is_declared_by_some_endpoint(spec):
    declared = set()
    for path, method, _ in _operations(spec):
        for codes in declared_error_codes(spec, path, method).values():
            declared |= codes
    assert set(ERROR_CODES) <= declared


def test_error_responses_use_the_error_envelope_and_one_example_per_code(spec):
    for path, method, op in _operations(spec):
        for status, resp in op.get("responses", {}).items():
            if not status.startswith(("4",)):
                continue
            content = resp["content"]["application/json"]
            assert content["schema"] == {"$ref": "#/components/schemas/ErrorOut"}, (method, path, status)
            for code, example in content["examples"].items():
                assert example["value"]["error"]["code"] == code
                if code != "VALIDATION_ERROR":
                    assert ERROR_CODES[code][0] == int(status), (method, path, code)
            assert all(f"`{code}`" in resp["description"] for code in content["examples"])


def test_authenticated_endpoints_declare_their_auth_errors(spec):
    presets = {"/buyers/me": AUTH_BUYER, "/sellers/me": AUTH_SELLER, "/staff/": AUTH_STAFF}
    for path, method, _ in _operations(spec):
        prefix = next((p for p in presets if path.startswith(p)), None)
        if prefix is None:
            continue
        codes = set().union(*declared_error_codes(spec, path, method).values())
        assert set(presets[prefix]) <= codes, (method, path)


@pytest.mark.parametrize("method,path,status,codes", [
    ("POST", "/auth/buyer/login", 401, {"INVALID_CREDENTIALS"}),
    ("POST", "/auth/buyer/login", 403, {"ACCOUNT_LOCKED"}),
    ("POST", "/auth/staff/login", 403, {"ACCOUNT_INACTIVE"}),
    ("POST", "/buyers", 409, {"EMAIL_TAKEN"}),
    ("DELETE", "/buyers/me/addresses/{address_id}", 404, {"ADDRESS_NOT_FOUND"}),
    ("DELETE", "/buyers/me/addresses/{address_id}", 409, {"ADDRESS_IN_USE"}),
    ("POST", "/sellers/register", 409, {"EMAIL_TAKEN", "SHOP_NAME_TAKEN", "ACCOUNT_TAKEN"}),
    ("GET", "/staff/seller-applications", 403, {"PERMISSION_DENIED", "WRONG_ACCOUNT_KIND", "ACCOUNT_INACTIVE"}),
    ("POST", "/staff/seller-applications/{application_id}/decision", 404, {"APPLICATION_NOT_FOUND"}),
    ("POST", "/staff/seller-applications/{application_id}/decision", 409,
     {"APPLICATION_NOT_PENDING", "MISSING_MANDATORY_DOCUMENTS", "TAX_CODE_TAKEN"}),
    ("POST", "/staff/documents/{document_id}/check", 409, {"DOCUMENT_ALREADY_CHECKED", "DOCUMENT_EXPIRED"}),
])
def test_specific_endpoints(spec, method, path, status, codes):
    assert codes <= declared_error_codes(spec, path, method).get(status, set())


def test_public_endpoints_declare_no_auth_errors(spec):
    for path in ("/auth/seller/login", "/buyers", "/sellers/register"):
        codes = set().union(*declared_error_codes(spec, path, "POST").values())
        assert not codes & {"NOT_AUTHENTICATED", "INVALID_TOKEN", "WRONG_ACCOUNT_KIND"}, path
