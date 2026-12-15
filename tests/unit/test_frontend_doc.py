"""docs/frontend/FRONTEND_M*.md are read by the frontend developer, who does not read the code.
These checks keep it in step with docs/frontend/openapi.json and the code: no invented endpoint,
error code or field name, and every endpoint documented."""

import importlib
import json
import pkgutil
import re
from pathlib import Path

import pytest
from pydantic import BaseModel

import app
from app.core.errors import ERROR_CODES, VALIDATION, declared_error_codes
from app.models import enums

DOCS = Path(__file__).resolve().parents[2] / "docs" / "frontend"
DOC_FILES = sorted(DOCS.glob("FRONTEND_M*.md"))
DOC = "\n\n".join(p.read_text(encoding="utf-8") for p in DOC_FILES)
SPEC = json.loads((DOCS / "openapi.json").read_text(encoding="utf-8"))
ENDPOINT = re.compile(r"\b(GET|POST|PUT|PATCH|DELETE) (/[A-Za-z0-9_\-/{}]*)")
STATUS_CODE = re.compile(r"\b(401|403|404|409|422) ([A-Z][A-Z_]+)\b")
SEED = (Path(__file__).resolve().parents[2] / "db" / "seed" / "01_roles_permissions.sql").read_text(encoding="utf-8")


def _prose(text: str) -> str:
    """The document without fenced code blocks (JS examples use their own names)."""
    return re.sub(r"```.*?```", "", text, flags=re.S)


def _doc_endpoints(text: str) -> set[tuple[str, str]]:
    return {(m, p.rstrip("/") or "/") for m, p in ENDPOINT.findall(text)}


def test_every_endpoint_in_the_doc_exists_in_openapi():
    for method, path in _doc_endpoints(DOC):
        assert path in SPEC["paths"] and method.lower() in SPEC["paths"][path], f"{method} {path} not in openapi.json"


def test_every_api_endpoint_is_documented():
    documented = _doc_endpoints(DOC)
    for path, item in SPEC["paths"].items():
        if path == "/health":
            assert "/health" in DOC
            continue
        for method in item:
            assert (method.upper(), path) in documented, f"{method.upper()} {path} missing from docs/frontend/FRONTEND_M*.md"


def _screens() -> list[tuple[str, str]]:
    parts = re.split(r"^#### ", _prose(DOC), flags=re.M)[1:]
    return [(p.splitlines()[0], p) for p in parts]


@pytest.mark.parametrize("title,body", _screens(), ids=lambda v: v[:40] if isinstance(v, str) else "")
def test_error_codes_of_each_screen_are_declared_for_its_endpoints(title, body):
    endpoints = _doc_endpoints(body)
    if not endpoints:  # e.g. "Đăng nhập người mua" only points to section 3.1
        return
    declared: dict[int, set[str]] = {}
    for method, path in endpoints:
        for status, codes in declared_error_codes(SPEC, path, method).items():
            declared.setdefault(status, set()).update(codes)
    for status, code in STATUS_CODE.findall(body):
        assert code in declared.get(int(status), set()), f"{title}: {status} {code} is not returned by {sorted(endpoints)}"


def test_every_status_code_pair_in_the_doc_is_real():
    for status, code in STATUS_CODE.findall(_prose(DOC)):
        if code == VALIDATION:
            assert status == "422"
        else:
            assert ERROR_CODES[code][0] == int(status), f"{status} {code}"


def _vocabulary_upper() -> set[str]:
    values = {m.value for e in vars(enums).values() if isinstance(e, type) and issubclass(e, enums.Enum)
              for m in e}  # type: ignore[attr-defined]
    permissions = set(re.findall(r"'([A-Z_]{4,})'", SEED))
    return set(ERROR_CODES) | {VALIDATION} | values | permissions | _spec_enum_values(SPEC)


def _spec_enum_values(node) -> set[str]:
    """Literal values of request/response fields (e.g. purchase_blocks), as listed in openapi.json."""
    found: set[str] = set()
    if isinstance(node, dict):
        found.update(v for v in node.get("enum", []) if isinstance(v, str))
        for v in node.values():
            found |= _spec_enum_values(v)
    elif isinstance(node, list):
        for v in node:
            found |= _spec_enum_values(v)
    return found


ENV_EXAMPLE = (Path(__file__).resolve().parents[2] / ".env.example").read_text(encoding="utf-8")


def test_every_upper_case_code_in_backticks_is_known():
    tokens = set(re.findall(r"`([A-Z][A-Z_]{2,})`", _prose(DOC)))
    env_names = set(re.findall(r"^#?\s*([A-Z_]+)=", ENV_EXAMPLE, flags=re.M)) | {"DOI_MAT_KHAU_NAY"}
    assert tokens - _vocabulary_upper() - env_names == set()


def _field_names() -> set[str]:
    names: set[str] = set()

    def walk(node):
        if isinstance(node, dict):
            names.update(node.get("properties", {}).keys())
            if node.get("in") in ("query", "path"):
                names.add(node["name"])
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(SPEC)
    # multipart `data` is a JSON string, so its models are not in openapi.json: take them from the code
    for mod in pkgutil.walk_packages(app.__path__, "app."):
        importlib.import_module(mod.name)
    stack = list(BaseModel.__subclasses__())
    while stack:
        cls = stack.pop()
        stack.extend(cls.__subclasses__())
        if cls.__module__.startswith("app."):
            names.update(cls.model_fields)
    return names


def test_every_snake_case_field_in_backticks_exists():
    tokens = {t.split(".")[-1] for t in re.findall(r"`([a-z][a-z0-9_.]*_[a-z0-9_.]*)`", _prose(DOC))}
    tokens = {t for t in tokens if not t.isdigit()}
    # keys of error.details are built in the services, not schemas: they must appear in the code
    source = "\n".join(p.read_text(encoding="utf-8") for p in Path(app.__path__[0]).rglob("*.py"))
    detail_keys = {t for t in tokens if f'"{t}"' in source}
    unknown = tokens - _field_names() - detail_keys - {"is_backend", "is_backend_test", "is_app"}
    assert unknown == set()
