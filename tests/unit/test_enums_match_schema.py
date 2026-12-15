"""Guard: app/models/enums.py may not invent a status. Every enum class must equal one ENUM(...)
column of docs/schema.sql."""

import re
from pathlib import Path

from app.models import enums

SCHEMA = (Path(__file__).resolve().parents[2] / "docs" / "schema.sql").read_text(encoding="utf-8")
SCHEMA_ENUMS = {frozenset(re.findall(r"'([A-Z_]+)'", m)) for m in re.findall(r"ENUM\(([^)]*)\)", SCHEMA)}


def test_every_enum_class_matches_a_schema_enum():
    classes = [e for e in vars(enums).values() if isinstance(e, type) and issubclass(e, enums._S) and e is not enums._S]
    assert len(classes) >= 15
    for cls in classes:
        assert frozenset(m.value for m in cls) in SCHEMA_ENUMS, f"{cls.__name__} values are not an ENUM in schema.sql"
