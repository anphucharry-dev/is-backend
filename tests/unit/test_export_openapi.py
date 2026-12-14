"""docs/frontend/openapi.json is what the frontend reads. It must match the code:
after changing an endpoint, run  python -m app.cli export-openapi  again."""

import json

from app.cli import OPENAPI_PATH, export_openapi, openapi_json
from app.main import app


def test_export_writes_the_current_spec(tmp_path):
    out = export_openapi(tmp_path / "openapi.json")
    assert json.loads(out.read_text(encoding="utf-8")) == app.openapi()


def test_committed_openapi_json_is_up_to_date():
    assert OPENAPI_PATH.exists(), "run: python -m app.cli export-openapi"
    assert OPENAPI_PATH.read_text(encoding="utf-8") == openapi_json(), (
        "docs/frontend/openapi.json is out of date: run python -m app.cli export-openapi")
