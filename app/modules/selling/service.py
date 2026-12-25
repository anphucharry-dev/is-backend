"""UC18 · suspend and restore selling rights, and the automatic suspension (Decisions 2026-12-15 M7: #78, #79).

Lock order: SELLER row first (as in decide_application), then its DOCUMENT rows. A permanent SUSPEND needs SELLER_SUSPEND
and is allowed from ACTIVE or TEMP_SUSPENDED. RESTORE of a TEMP_SUSPENDED seller needs SELLER_RESTORE (the moderator),
RESTORE of a SUSPENDED one needs SELLER_SUSPEND (the administrator); both need every mandatory document VALID and
unexpired. Checking a replacement document never restores a seller by itself."""

from datetime import date, datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.errors import Conflict, NotFound
from app.models import Document, DocumentType, Seller, SellerApplication, SellerDecision, ShopOrder, Staff
from app.models.enums import CheckStatus, SellerDecisionType, SellingStatus
from app.modules.finance.service import IN_PROGRESS
from app.modules.products import catalog
from app.modules.sellers import rules
from app.modules.selling import schemas
from app.shared.audit import Actor, record
from app.shared.notify import notify
from app.shared.permissions import has_permission, require_permission

SUSPEND_PERMISSION = "SELLER_SUSPEND"
RESTORE_PERMISSION = "SELLER_RESTORE"
S = SellingStatus


def _lock_seller(session: Session, seller_id: int) -> Seller:
    seller = session.scalars(select(Seller).where(Seller.seller_id == seller_id).with_for_update()
                             .execution_options(populate_existing=True)).first()
    if seller is None:
        raise NotFound("SELLER_NOT_FOUND", "Không tìm thấy nhà bán.")
    return seller


def _missing(session: Session, seller: Seller, today: date) -> list[DocumentType]:
    if seller.business_type is None:
        return []
    return rules.missing_for_approval(session, seller.seller_id, seller.business_type, today)


def _row(session: Session, seller: Seller, today: date) -> schemas.SellerRow:
    return schemas.SellerRow(seller_id=seller.seller_id, shop_name=seller.shop_name, business_type=seller.business_type,
                             selling_status=seller.selling_status, eligible_for_restore=not _missing(session, seller, today))


def _actions(session: Session, seller: Seller, staff_id: int) -> schemas.SellerActionsOut:
    """The same rules as suspend() and restore(), without the papers."""
    may_suspend, may_restore = (has_permission(session, staff_id, p) for p in (SUSPEND_PERMISSION, RESTORE_PERMISSION))
    status = seller.selling_status
    return schemas.SellerActionsOut(
        suspend=may_suspend and status in (S.ACTIVE.value, S.TEMP_SUSPENDED.value),
        restore=(may_restore and status == S.TEMP_SUSPENDED.value) or (may_suspend and status == S.SUSPENDED.value))


def _newest_application(column):
    """This column of the newest application of the Seller in the statement around it."""
    return (select(column).where(SellerApplication.seller_id == Seller.seller_id).order_by(SellerApplication.round_no.desc()).limit(1)
            .correlate(Seller).scalar_subquery())


def _detail(session: Session, seller: Seller, today: date, staff_id: int) -> schemas.SellerRightsOut:
    mandatory = {t.doc_type_id for t in rules.mandatory_seller_doc_types(session, seller.business_type)} if seller.business_type else set()
    docs = session.execute(select(Document, DocumentType.type_name, DocumentType.applies_to).join(DocumentType, DocumentType.doc_type_id == Document.doc_type_id)
                           .where(Document.seller_id == seller.seller_id).order_by(Document.document_id)).all()
    decisions = session.execute(select(SellerDecision, Staff.full_name).outerjoin(Staff, Staff.staff_id == SellerDecision.staff_id)
                                .where(SellerDecision.seller_id == seller.seller_id).order_by(SellerDecision.decision_id)).all()
    needs = rules.document_needs(session, seller.seller_id, seller.business_type, today) if seller.business_type else []
    application = session.execute(select(_newest_application(SellerApplication.application_id), _newest_application(SellerApplication.status))
                                  .select_from(Seller).where(Seller.seller_id == seller.seller_id)).one()
    open_orders = session.scalar(select(func.count()).select_from(ShopOrder).where(
        ShopOrder.seller_id == seller.seller_id, ShopOrder.status.in_(IN_PROGRESS)))
    return schemas.SellerRightsOut(
        **_row(session, seller, today).model_dump(), application_id=application[0], application_status=application[1], legal_name=seller.legal_name, email=seller.email,
        registered_at=seller.registered_at, categories=[c.category_name for c in rules.granted_categories(session, seller.seller_id)],
        products_on_sale=catalog.count_on_sale(session, seller, today), open_orders=open_orders, actions=_actions(session, seller, staff_id),
        decisions=[schemas.DecisionOut(decision_id=d.decision_id, decision_type=d.decision_type, staff_id=d.staff_id, staff_name=name,
                                       trigger_document_id=d.trigger_document_id, reason=d.reason, valid_until=d.valid_until,
                                       decided_at=d.decided_at) for d, name in decisions],
        documents=[schemas.DocumentOut(document_id=d.document_id, doc_type_id=d.doc_type_id, type_name=name, check_status=d.check_status,
                                       expiry_date=d.expiry_date, is_mandatory=d.doc_type_id in mandatory, applies_to=applies_to) for d, name, applies_to in docs],
        missing_documents=[schemas.MissingOut(doc_type_id=t.doc_type_id, type_name=t.type_name, state=state) for t, state in needs])


def may_read(session: Session, staff_id: int) -> bool:
    return has_permission(session, staff_id, SUSPEND_PERMISSION) or has_permission(session, staff_id, RESTORE_PERMISSION)


def list_sellers(session: Session, today: date, status: str | None) -> list[schemas.SellerRow]:
    stmt = select(Seller).order_by(Seller.seller_id)
    if status:
        stmt = stmt.where(Seller.selling_status == status)
    return [_row(session, s, today) for s in session.scalars(stmt)]


def search(session: Session, q: str | None, status: str | None, page: int, page_size: int) -> schemas.SellerPage:
    where = [Seller.selling_status == status] if status else []
    if q:
        like = f"%{catalog.like_escape(q)}%"
        where.append(or_(catalog.ci(Seller.shop_name).like(like, escape="\\"), catalog.ci(Seller.email).like(like, escape="\\")))
    rows = session.execute(select(Seller, _newest_application(SellerApplication.status)).where(*where).order_by(Seller.shop_name, Seller.seller_id)
                           .limit(page_size).offset((page - 1) * page_size))
    return schemas.SellerPage(
        items=[schemas.SellerFoundOut(seller_id=s.seller_id, shop_name=s.shop_name, email=s.email, business_type=s.business_type,
                                      selling_status=s.selling_status, application_status=application) for s, application in rows],
        total=session.scalar(select(func.count()).select_from(Seller).where(*where)), page=page, page_size=page_size)


def detail(session: Session, today: date, staff_id: int, seller_id: int) -> schemas.SellerRightsOut:
    seller = session.get(Seller, seller_id)
    if seller is None:
        raise NotFound("SELLER_NOT_FOUND", "Không tìm thấy nhà bán.")
    return _detail(session, seller, today, staff_id)


def _status_conflict(status: str) -> Conflict:
    return Conflict("SELLER_STATUS_CONFLICT", "Trạng thái bán hiện tại của nhà bán không cho phép thao tác này.", {"selling_status": status})


def _change(session: Session, actor: Actor, seller: Seller, to: SellingStatus, decision: SellerDecisionType, reason: str,
            now: datetime, *, trigger_document_id: int | None = None, valid_until: date | None = None) -> None:
    old = seller.selling_status
    seller.selling_status = to.value
    session.add(SellerDecision(seller_id=seller.seller_id, application_id=None, staff_id=actor.id, trigger_document_id=trigger_document_id,
                               decision_type=decision.value, reason=reason, valid_until=valid_until, decided_at=now))
    session.flush()
    record(session, actor, "SELLER", seller.seller_id, "STATUS_CHANGE", old={"selling_status": old},
           new={"selling_status": to.value, "decision": decision.value}, reason=reason)


def suspend(session: Session, staff_id: int, seller_id: int, reason: str) -> schemas.SellerRightsOut:
    require_permission(session, staff_id, SUSPEND_PERMISSION)
    seller = _lock_seller(session, seller_id)
    if seller.selling_status not in (S.ACTIVE.value, S.TEMP_SUSPENDED.value):
        raise _status_conflict(seller.selling_status)
    _change(session, Actor.staff(staff_id), seller, S.SUSPENDED, SellerDecisionType.SUSPEND, reason, clock.now())
    notify("SELLER", seller_id, "SELLING_SUSPENDED", {"reason": reason})
    return _detail(session, seller, clock.today(), staff_id)


def restore(session: Session, staff_id: int, seller_id: int, reason: str) -> schemas.SellerRightsOut:
    if not may_read(session, staff_id):
        require_permission(session, staff_id, RESTORE_PERMISSION)
    seller = _lock_seller(session, seller_id)
    if seller.selling_status == S.TEMP_SUSPENDED.value:
        require_permission(session, staff_id, RESTORE_PERMISSION)
    elif seller.selling_status == S.SUSPENDED.value:
        require_permission(session, staff_id, SUSPEND_PERMISSION)  # a permanent suspension is undone by the administrator only
    else:
        raise _status_conflict(seller.selling_status)
    today = clock.today()
    missing = _missing(session, seller, today)
    if missing:
        raise Conflict("RESTORE_NOT_ELIGIBLE", "Nhà bán chưa đủ giấy tờ bắt buộc hợp lệ, còn hạn để khôi phục.",
                       {"missing_documents": [{"doc_type_id": t.doc_type_id, "type_name": t.type_name} for t in missing]})
    until = rules.valid_until(session, seller_id, seller.business_type, today)
    _change(session, Actor.staff(staff_id), seller, S.ACTIVE, SellerDecisionType.RESTORE, reason, clock.now(), valid_until=until)
    notify("SELLER", seller_id, "SELLING_RESTORED", {"reason": reason, "valid_until": until})
    return _detail(session, seller, today, staff_id)


def expire_documents_of(session: Session, seller_id: int, today: date, now: datetime) -> int:
    """The daily job for one seller: VALID documents past expiry_date become EXPIRED (audit by SYSTEM); when a mandatory
    type is no longer covered, an ACTIVE seller becomes TEMP_SUSPENDED with an AUTO_SUSPEND decision naming that document.
    Returns the number of documents expired. Safe to repeat: it only looks at what is still VALID after the lock."""
    seller = _lock_seller(session, seller_id)
    docs = list(session.scalars(select(Document).where(
        Document.seller_id == seller_id, Document.check_status == CheckStatus.VALID.value, Document.expiry_date < today)
        .order_by(Document.document_id).with_for_update().execution_options(populate_existing=True)))
    for d in docs:
        d.check_status = CheckStatus.EXPIRED.value
        record(session, Actor.system(), "DOCUMENT", d.document_id, "EXPIRE", old={"check_status": CheckStatus.VALID.value},
               new={"check_status": CheckStatus.EXPIRED.value, "expiry_date": d.expiry_date}, reason="Giấy tờ đã quá ngày hết hạn")
    session.flush()
    if docs and seller.selling_status == S.ACTIVE.value:
        uncovered = {t.doc_type_id: t for t in _missing(session, seller, today)}
        trigger = next((d for d in docs if d.doc_type_id in uncovered), None)
        if trigger is not None:
            reason = f"Giấy tờ bắt buộc “{uncovered[trigger.doc_type_id].type_name}” đã hết hạn ngày {trigger.expiry_date}"
            _change(session, Actor.system(), seller, S.TEMP_SUSPENDED, SellerDecisionType.AUTO_SUSPEND, reason, now,
                    trigger_document_id=trigger.document_id)
            notify("SELLER", seller_id, "SELLING_AUTO_SUSPENDED", {"document_id": trigger.document_id, "reason": reason})
            notify("STAFF", None, "SELLER_AUTO_SUSPENDED", {"seller_id": seller_id, "document_id": trigger.document_id})
    return len(docs)
