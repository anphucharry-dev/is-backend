from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None


def get_engine() -> Engine:
    global _engine, _SessionLocal
    if _engine is None:
        # READ COMMITTED: a read after acquiring a row lock (SELECT ... FOR UPDATE) sees rows committed
        # by the transaction that held the lock; under REPEATABLE READ it could see an older snapshot.
        # time_zone +07:00: NOW()/CURRENT_TIMESTAMP in SQL give the same Vietnam wall-clock time as
        # app.core.clock.now(), whatever the server's own time zone is (see clock.py).
        _engine = create_engine(get_settings().database_url, pool_pre_ping=True, future=True,
                                isolation_level="READ COMMITTED",
                                connect_args={"init_command": "SET time_zone = '+07:00'"})
        _SessionLocal = sessionmaker(bind=_engine, expire_on_commit=False, autoflush=True)
    return _engine


def reset_engine() -> None:
    """Tests call this after changing DATABASE_URL."""
    global _engine, _SessionLocal
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _SessionLocal = None


def new_session() -> Session:
    get_engine()
    assert _SessionLocal is not None
    return _SessionLocal()


def get_session() -> Iterator[Session]:
    """One request = one transaction: commit on success, roll back on any error.
    Business rules and their AUDIT_LOG rows are therefore written together."""
    session = new_session()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
