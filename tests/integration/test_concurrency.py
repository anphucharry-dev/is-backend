"""README fixed fact: at most one PENDING seller_application per seller, guarded with
SELECT ... FOR UPDATE because MySQL has no partial unique index. Also: two moderators
deciding the same round at once, only one wins."""

import threading
import time

from sqlalchemy import func, select

from app.core import clock
from app.core.db import new_session
from app.core.errors import AppError
from app.models import SellerApplication, SellerDecision
from app.modules.sellers import schemas, service
from app.modules.staff import service as staff_service
from app.shared.audit import Actor
from tests.factories import (
    application_payload,
    create_staff,
    register_seller,
    seed_roles,
    seller_reference_data,
)


def _run_together(n, fn):
    barrier = threading.Barrier(n)
    results: list[object] = [None] * n

    def worker(i):
        s = new_session()
        try:
            barrier.wait()
            results[i] = fn(s, i)
            s.commit()
        except AppError as exc:
            s.rollback()
            results[i] = exc
        finally:
            s.close()

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results


def test_parallel_submissions_leave_exactly_one_pending_round(client, session):
    ref = seller_reference_data(session)
    seller_id = register_seller(client, ref).json()["seller_id"]
    payload = schemas.ApplicationIn(**application_payload(ref))

    _run_together(5, lambda s, i: service.submit_round(s, seller_id, payload, [], []))

    session.expire_all()
    rows = session.scalars(select(SellerApplication).where(SellerApplication.seller_id == seller_id)).all()
    assert sorted(a.round_no for a in rows) == [1, 2, 3, 4, 5, 6]
    assert [a.round_no for a in rows if a.status == "PENDING"] == [6]


def test_two_moderators_deciding_the_same_round_only_one_wins(client, session, monkeypatch):
    # decide_application calls clock.today() right after its PENDING check. Sleeping there widens the
    # read-then-write window so that, without the row lock, both moderators would pass the check.
    real_today = clock.today

    def slow_today():
        time.sleep(0.3)
        return real_today()

    ref = seller_reference_data(session)
    seed_roles(session)
    mods = [create_staff(session, f"mod{i}@san.vn", ["Moderator"]) for i in range(2)]
    application_id = register_seller(client, ref).json()["application_id"]
    decision = schemas.DecisionIn(decision="REJECT", reason="Không đạt")
    monkeypatch.setattr(clock, "today", slow_today)

    results = _run_together(2, lambda s, i: staff_service.decide_application(s, Actor.staff(mods[i]), application_id, decision))

    errors = [r for r in results if isinstance(r, AppError)]
    assert len(errors) == 1 and errors[0].code == "APPLICATION_NOT_PENDING"
    assert session.scalar(select(func.count()).select_from(SellerDecision)) == 1
