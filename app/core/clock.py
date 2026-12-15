"""One place for "now" and for the time convention (business-rules.md, "Time convention").

- Storage: DATETIME columns have no time zone. They hold Vietnam wall-clock time (UTC+7, no
  daylight saving, so nothing is lost), whole seconds (MySQL rounds fractional seconds, which
  could move a time forward). The MySQL session time zone is pinned to +07:00 (app/core/db.py),
  so NOW() in SQL agrees with now() here.
- API: every datetime goes out as ISO 8601 with its offset, e.g. 2026-12-14T21:42:05+07:00
  (app.shared.types.ApiDateTime). A datetime coming in must carry an offset; to_db() converts it.
- Dates (expiry_date, valid_until, ...) are Vietnam calendar dates: compare them with today().
- Scheduled jobs (30-minute auto-cancel, 3-day auto-complete, document expiry) compute deadlines
  from now() / today() against the stored Vietnam wall-clock values, never from the OS clock or UTC.
"""

from datetime import date, datetime
from functools import lru_cache
from zoneinfo import ZoneInfo

from app.core.config import get_settings


@lru_cache
def vn_tz() -> ZoneInfo:
    return ZoneInfo(get_settings().timezone)


def now_vn() -> datetime:
    """Current Vietnam time, zone-aware, whole seconds."""
    return datetime.now(vn_tz()).replace(microsecond=0)


def now() -> datetime:
    """Current time as stored in DATETIME columns: Vietnam wall-clock time, no zone."""
    return now_vn().replace(tzinfo=None)


def today() -> date:
    return now_vn().date()


def as_vn(value: datetime) -> datetime:
    """A stored (naive, Vietnam wall-clock) or zone-aware datetime as an aware Vietnam time."""
    if value.tzinfo is None:
        return value.replace(tzinfo=vn_tz())
    return value.astimezone(vn_tz())


def to_db(value: datetime) -> datetime:
    """A zone-aware datetime from a client or partner as the naive Vietnam value to store."""
    if value.tzinfo is None:
        raise ValueError("datetime must carry a UTC offset, e.g. 2026-12-14T21:42:05+07:00")
    return value.astimezone(vn_tz()).replace(tzinfo=None, microsecond=0)
