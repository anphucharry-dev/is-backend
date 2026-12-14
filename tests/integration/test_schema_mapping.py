"""Guard: the code must not invent tables or columns that docs/schema.sql does not have."""

from sqlalchemy import inspect

from app.models import Base


def test_every_mapped_column_exists_in_schema(db_ready):
    insp = inspect(db_ready)
    db_tables = set(insp.get_table_names())
    assert len(db_tables) == 39
    for table in Base.metadata.sorted_tables:
        assert table.name in db_tables, f"{table.name} is not in schema.sql"
        db_cols = {c["name"] for c in insp.get_columns(table.name)}
        mapped = {c.name for c in table.columns}
        assert mapped == db_cols, f"{table.name}: mapped {sorted(mapped ^ db_cols)} differ from schema.sql"
