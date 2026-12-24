"""Shortest and longest free texts people type. frontend/src/lib/limits.ts holds the same numbers
(tests/integration/test_text_limits.py compares them), so a page never accepts what the server refuses."""

from typing import Annotated, NamedTuple

from pydantic import BeforeValidator, StringConstraints


class Limit(NamedTuple):
    min: int
    max: int


COMPLAINT = Limit(10, 1000)        # the buyer's description
EXPLANATION = Limit(10, 1000)      # the shop's answer to a complaint
RESOLUTION = Limit(10, 1000)       # the staff decision on a complaint
ORDER_REASON = Limit(3, 255)       # buyer cancels, shop rejects
STAFF_REASON = Limit(3, 500)       # seller and product decisions, a refused paper, complaint notes and closing
REFUND_REASON = Limit(3, 255)      # opening or rejecting a refund
PASSWORD = Limit(8, 72)
PICKUP_CODE = Limit(4, 40)


def _newlines(value):
    """A browser sends the line breaks of a multipart form as CR LF: counted, and stored, as one character."""
    return value.replace("\r\n", "\n") if isinstance(value, str) else value


def limited(limit: Limit):
    # The constraints come first: pydantic then strips the text before it measures it.
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=limit.min, max_length=limit.max),
                     BeforeValidator(_newlines)]
