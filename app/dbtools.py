"""Load docs/schema.sql into a database of a chosen name (used by tests and db/scripts).
schema.sql is executed as written; only the database name in CREATE DATABASE / USE is replaced."""

import re
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app.core.config import ROOT_DIR

SCHEMA_PATH = ROOT_DIR / "docs" / "schema.sql"


def split_sql(script: str) -> list[str]:
    """Split a MySQL script into statements, honouring client-side DELIMITER changes."""
    statements: list[str] = []
    delimiter = ";"
    buffer: list[str] = []
    for line in script.splitlines():
        stripped = line.strip()
        if stripped.upper().startswith("DELIMITER "):
            delimiter = stripped.split(None, 1)[1]
            continue
        if not buffer and (stripped.startswith("--") or not stripped):
            continue
        buffer.append(line)
        if stripped.endswith(delimiter):
            stmt = "\n".join(buffer).rstrip()
            stmt = stmt[: -len(delimiter)].strip()
            if stmt:
                statements.append(stmt)
            buffer = []
    tail = "\n".join(buffer).strip()
    if tail:
        statements.append(tail)
    return statements


def recreate_database(database_url: str, schema_path: Path = SCHEMA_PATH) -> None:
    url = make_url(database_url)
    db_name = url.database
    if not db_name or not re.fullmatch(r"[A-Za-z0-9_]+", db_name):
        raise ValueError(f"Bad database name: {db_name!r}")
    script = schema_path.read_text(encoding="utf-8")
    script = script.replace("CREATE DATABASE IF NOT EXISTS is_backend ", f"CREATE DATABASE {db_name} ")
    script = script.replace("USE is_backend;", f"USE {db_name};")
    # url.set(database=None) keeps the old name (None means "unchanged"); _replace really drops it.
    server = create_engine(url._replace(database=None), future=True)
    try:
        with server.connect() as conn:
            conn.execute(text(f"DROP DATABASE IF EXISTS {db_name}"))
            for stmt in split_sql(script):
                conn.execute(text(stmt))
            conn.commit()
    finally:
        server.dispose()
