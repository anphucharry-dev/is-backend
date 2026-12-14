"""Storage side of the time convention: the app's MySQL sessions and the seed files use the same
Vietnam wall-clock time as app.core.clock, whatever the server's own time zone is."""

from datetime import timedelta

from sqlalchemy import text

from app.core import clock
from app.core.db import get_engine
from tests.integration.test_seed import _load_seed


def test_mysql_session_now_matches_clock_now(db_ready):
    with get_engine().connect() as conn:
        assert conn.execute(text("SELECT @@session.time_zone")).scalar() == "+07:00"
        db_now = conn.execute(text("SELECT NOW()")).scalar()
    assert abs(db_now - clock.now()) < timedelta(seconds=5)


def test_seed_timestamps_are_vietnam_time(db_ready):
    _load_seed(session_time_zone="+00:00")  # as if run in Workbench on a server set to UTC
    with get_engine().connect() as conn:
        stamps = conn.execute(text("SELECT updated_at FROM document_type")).scalars().all()
    assert stamps and all(abs(s - clock.now()) < timedelta(seconds=30) for s in stamps)
