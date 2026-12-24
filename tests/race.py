"""Two real transactions whose order of arrival is fixed: the second one starts while the first has done its work but
has not committed yet. That is the moment a missing lock shows: the second would read the old state and go on."""

import threading
import time
from dataclasses import dataclass

from app.core.db import new_session
from app.core.errors import AppError


@dataclass
class Outcome:
    first: object
    second: object  # its return value, or the exception (an AppError is a refusal, anything else would be a 500)
    waited: bool  # the second was still waiting when the first committed


def _guarded(fn, out: list, start: threading.Event | None = None) -> None:
    s = new_session()
    try:
        if start is not None:
            start.wait()
        out.append(fn(s))
        s.commit()
    except Exception as exc:  # noqa: BLE001 - a deadlock or a programming error must reach the assertion, not vanish in a thread
        s.rollback()
        out[:] = [exc]
    finally:
        s.close()


def in_order(first, second, pause: float = 1.0) -> Outcome:
    s1, out = new_session(), []
    t = threading.Thread(target=_guarded, args=(second, out))
    try:
        result = first(s1)
        t.start()
        t.join(pause)
        waited = t.is_alive()
        s1.commit()
    except BaseException:
        s1.rollback()
        raise
    finally:
        s1.close()
        if t.ident is not None:
            t.join(60)
    assert out, "the second transaction never finished"
    return Outcome(result, out[0], waited)


def all_at_once(*jobs) -> list[object]:
    """Every job in its own transaction, started together; results in the order of the jobs."""
    start, outs = threading.Event(), [[] for _ in jobs]
    threads = [threading.Thread(target=_guarded, args=(job, out, start)) for job, out in zip(jobs, outs, strict=True)]
    for t in threads:
        t.start()
    time.sleep(0.1)
    start.set()
    for t in threads:
        t.join(90)
    assert all(outs), "a transaction never finished"
    return [o[0] for o in outs]


def refusal(result) -> str | None:
    """The error code of a refusal; None for a success. Anything else is what the person would see as a 500."""
    if isinstance(result, AppError):
        return result.code
    assert not isinstance(result, Exception), f"a 500 for the person: {type(result).__name__}: {result}"
    return None
