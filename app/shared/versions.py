"""Row versions for optimistic editing (UC17). updated_at has whole-second resolution, so two edits in the same
second would share a version; the new version is therefore GREATEST(now, previous + 1 second) and always changes."""

from datetime import datetime, timedelta

from app.core import clock


def next_version(previous: datetime) -> datetime:
    return max(clock.now(), previous + timedelta(seconds=1))
