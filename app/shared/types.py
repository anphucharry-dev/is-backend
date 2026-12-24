"""Reusable types for request and response schemas."""

from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, EmailStr, StringConstraints
from pydantic.fields import FieldInfo

from app.core import clock
from app.shared import limits

Phone = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^(0|\+84)\d{9,10}$", max_length=15)]
Password = Annotated[str, StringConstraints(min_length=limits.PASSWORD.min, max_length=limits.PASSWORD.max)]


def _lower(v: str) -> str:
    return v.lower()


Email = Annotated[EmailStr, StringConstraints(max_length=100), AfterValidator(_lower)]


def text(max_length: int, min_length: int = 1):
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=min_length, max_length=max_length)]


# Every datetime field of every schema uses this (tests/unit/test_datetime_convention.py checks it).
# A stored value (naive, Vietnam wall-clock) becomes aware Vietnam time, so it serialises as
# 2026-12-14T21:42:05+07:00. See app/core/clock.py for the whole convention.
_as_vn = AfterValidator(clock.as_vn)
ApiDateTime = Annotated[datetime, _as_vn]


def is_api_datetime(field: FieldInfo) -> bool:
    return any(m is _as_vn for m in field.metadata) or any(
        any(m is _as_vn for m in getattr(arg, "__metadata__", ())) for arg in getattr(field.annotation, "__args__", ()))
