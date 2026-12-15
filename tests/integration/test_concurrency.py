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


# --- M2: product versions (at most one DRAFT, one PENDING, one decision per version) ------------

def _slow(monkeypatch, name):
    """Sleep inside clock.<name>() so that, without the product row lock, parallel requests would
    all pass their read-then-write check (same trick as the moderator test above)."""
    real = getattr(clock, name)

    def slow():
        time.sleep(0.3)
        return real()

    monkeypatch.setattr(clock, name, slow)


def _product_setup(client, session, fake_ocr):
    from tests.product_factories import active_seller, product_reference, submitted_version

    ref = product_reference(session)
    seller_id, h = active_seller(client, session, ref)
    product_id, version_id = submitted_version(client, h, ref, fake_ocr)
    return ref, seller_id, h, product_id, version_id


def test_parallel_new_drafts_leave_exactly_one_draft(client, session, fake_ocr, monkeypatch):
    from app.models import ProductVersion, Seller
    from app.modules.products import service as product_service

    _, seller_id, _, product_id, _ = _product_setup(client, session, fake_ocr)
    _slow(monkeypatch, "now")
    results = _run_together(4, lambda s, i: product_service.open_draft(s, s.get(Seller, seller_id), product_id))

    session.expire_all()
    drafts = session.scalars(select(ProductVersion).where(ProductVersion.product_id == product_id,
                                                          ProductVersion.review_status == "DRAFT")).all()
    assert len(drafts) == 1
    assert sorted(type(r).__name__ for r in results).count("Conflict") == 3


def test_parallel_submissions_leave_exactly_one_pending_version(client, session, fake_ocr, monkeypatch):
    """Two DRAFTs cannot exist through the API (see above); they are written directly here to
    race two submissions of the same product."""
    from app.models import ProductVersion, Seller, VersionAvoidStatus, VersionImage
    from app.modules.products import service as product_service

    _, seller_id, h, product_id, v1 = _product_setup(client, session, fake_ocr)
    base = session.get(ProductVersion, v1)
    drafts = []
    for no in (2, 3):
        d = ProductVersion(product_id=product_id, version_no=no, review_status="DRAFT", submitted_at=None, conflict_flag=False,
                           **{f: getattr(base, f) for f in product_service.CONTENT_FIELDS})
        session.add(d)
        session.flush()
        for s in session.scalars(select(VersionAvoidStatus).where(VersionAvoidStatus.version_id == v1)).all():
            session.add(VersionAvoidStatus(version_id=d.version_id, avoid_item_id=s.avoid_item_id, status=s.status, label_conflict=False))
        for img in session.scalars(select(VersionImage).where(VersionImage.version_id == v1)).all():
            session.add(VersionImage(version_id=d.version_id, face=img.face, file_url=img.file_url, uploaded_at=img.uploaded_at))
        drafts.append(d.version_id)
    session.commit()

    _slow(monkeypatch, "now")
    _run_together(2, lambda s, i: product_service.submit(s, s.get(Seller, seller_id), drafts[i]))

    session.expire_all()
    pending = session.scalars(select(ProductVersion.version_no).where(ProductVersion.product_id == product_id,
                                                                      ProductVersion.review_status == "PENDING")).all()
    assert len(pending) == 1


def test_two_moderators_deciding_the_same_version_only_one_wins(client, session, fake_ocr, monkeypatch):
    from app.models import VersionDecision
    from app.modules.products import review
    from app.modules.products.schemas import VersionDecisionIn

    *_, version_id = _product_setup(client, session, fake_ocr)
    mods = [create_staff(session, f"mod-p{i}@san.vn", ["Moderator"]) for i in range(2)]
    _slow(monkeypatch, "today")
    decision = VersionDecisionIn(decision="APPROVE", reason="Đạt")
    results = _run_together(2, lambda s, i: review.decide(s, Actor.staff(mods[i]), version_id, decision))

    errors = [r for r in results if isinstance(r, AppError)]
    assert len(errors) == 1 and errors[0].code == "VERSION_NOT_PENDING"
    assert session.scalar(select(func.count()).select_from(VersionDecision)) == 1
