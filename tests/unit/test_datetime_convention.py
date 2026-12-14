"""Time convention (README "Cho frontend", business-rules "Decisions 2026-12-14"):
- DATETIME columns hold Vietnam local time without zone (UTC+7, no daylight saving);
- every datetime in a response is ISO 8601 with its offset, e.g. 2026-12-14T21:42:05+07:00;
- date-only fields stay YYYY-MM-DD.
tests/conftest.py also checks every JSON response of the integration tests for this."""

import importlib
import pkgutil
import typing
from datetime import date, datetime, timedelta, timezone

import pytest
from pydantic import BaseModel

import app
from app.core import clock
from app.shared.types import ApiDateTime, is_api_datetime


def test_naive_db_value_is_read_as_vietnam_time():
    assert clock.as_vn(datetime(2026, 12, 14, 21, 42, 5)).isoformat() == "2026-12-14T21:42:05+07:00"


def test_aware_value_is_converted_to_vietnam_time():
    utc = datetime(2026, 12, 14, 14, 42, 5, tzinfo=timezone.utc)
    assert clock.as_vn(utc).isoformat() == "2026-12-14T21:42:05+07:00"


def test_to_db_stores_vietnam_wall_time_and_refuses_naive_values():
    assert clock.to_db(datetime(2026, 12, 14, 14, 42, 5, tzinfo=timezone.utc)) == datetime(2026, 12, 14, 21, 42, 5)
    with pytest.raises(ValueError):
        clock.to_db(datetime(2026, 12, 14, 21, 42, 5))


def test_now_is_vietnam_wall_time_whole_seconds():
    utc = datetime.now(timezone.utc).replace(tzinfo=None)
    n = clock.now()
    assert n.tzinfo is None and n.microsecond == 0
    assert abs((n - utc) - timedelta(hours=7)) < timedelta(seconds=5)
    assert clock.now_vn().utcoffset() == timedelta(hours=7)


def test_api_datetime_serialises_with_offset_and_dates_stay_plain():
    class Out(BaseModel):
        at: ApiDateTime
        maybe: ApiDateTime | None = None
        day: date

    out = Out(at=datetime(2026, 12, 14, 21, 42, 5), day=date(2026, 12, 31)).model_dump(mode="json")
    assert out == {"at": "2026-12-14T21:42:05+07:00", "maybe": None, "day": "2026-12-31"}


def _app_models() -> list[type[BaseModel]]:
    for mod in pkgutil.walk_packages(app.__path__, "app."):
        importlib.import_module(mod.name)
    seen, stack = [], list(BaseModel.__subclasses__())
    while stack:
        cls = stack.pop()
        stack.extend(cls.__subclasses__())
        if cls.__module__.startswith("app.") and cls not in seen:
            seen.append(cls)
    return seen


def _mentions_datetime(annotation) -> bool:
    if annotation is datetime:
        return True
    return any(_mentions_datetime(a) for a in typing.get_args(annotation))


def test_every_datetime_field_of_every_app_model_uses_api_datetime():
    models = _app_models()
    assert any(m.__name__ == "ApplicationOut" for m in models)
    offenders = [f"{m.__module__}.{m.__name__}.{name}"
                 for m in models for name, field in m.model_fields.items()
                 if _mentions_datetime(field.annotation) and not is_api_datetime(field)]
    assert offenders == []
