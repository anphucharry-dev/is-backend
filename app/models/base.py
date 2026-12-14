from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Mappings onto the tables created by docs/schema.sql.
    Never call Base.metadata.create_all(): schema.sql is the only source of the schema,
    and tests/integration/test_schema_mapping.py checks every mapped column exists there."""
