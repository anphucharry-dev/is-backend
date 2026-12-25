"""How many statements a call sends to the database: a list must not ask once more for every row."""

from sqlalchemy import event

from app.core.db import get_engine


def count_queries(call) -> int:
    seen = []

    def listen(*args) -> None:
        seen.append(args[2])

    event.listen(get_engine(), "before_cursor_execute", listen)
    try:
        call()
    finally:
        event.remove(get_engine(), "before_cursor_execute", listen)
    return len(seen)
