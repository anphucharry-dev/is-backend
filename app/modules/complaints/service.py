"""UC09 · Resolve a complaint (Decisions 2026-12-15 M6a; ERD §8).

The complaint row is locked FOR UPDATE before its status is read; submitting locks the SHOP_ORDER row so
two complaints for the same shop order and line cannot both pass the duplicate check."""

import json
import uuid
from datetime import datetime

from sqlalchemy import exists, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.core import clock
from app.core.config import get_settings
from app.core.errors import Conflict, Forbidden, Invalid, NotFound
from app.models import (
    AuditLog,
    Batch,
    Complaint,
    ComplaintEvidence,
    Measure,
    Order,
    OrderLine,
    ProductVersion,
    Refund,
    Seller,
    Shipment,
    ShopOrder,
    Staff,
    StockReservation,
)
from app.models.enums import (
    ComplaintStatus,
    EvidenceBy,
    FulfillmentType,
    IssueType,
    ShipmentStatus,
    ShopOrderStatus,
    Verification,
)
from app.modules.complaints import schemas
from app.modules.measures.service import LIVE as LIVE_MEASURE
from app.modules.orders import lifecycle
from app.modules.orders import service as orders
from app.modules.refunds import service as refunds
from app.shared import storage
from app.shared.audit import Actor, record
from app.shared.notify import notify
from app.shared.permissions import has_permission, permission_limit

MAX_FILES = 5
S = ComplaintStatus
UNFINISHED = {S.OPEN.value, S.NEED_EVIDENCE.value, S.AWAITING_SELLER.value, S.ESCALATED.value}
ANSWERABLE = {S.OPEN.value, S.AWAITING_SELLER.value}
_DEAD_SHIPMENT = {ShipmentStatus.CANCELLED.value, ShipmentStatus.FAILED.value}


def _not_found() -> NotFound:
    return NotFound("COMPLAINT_NOT_FOUND", "Không tìm thấy khiếu nại.")


def _status_conflict(status: str) -> Conflict:
    return Conflict("COMPLAINT_STATUS_CONFLICT", "Trạng thái hiện tại của khiếu nại không cho phép thao tác này.",
                    {"status": status})


def _lock(session: Session, complaint_id: int) -> Complaint:
    c = session.scalars(select(Complaint).where(Complaint.complaint_id == complaint_id).with_for_update()
                        .execution_options(populate_existing=True)).first()
    if c is None:
        raise _not_found()
    return c


# --- output ------------------------------------------------------------------------------------------------

def _evidence(session: Session, complaint_id: int, audience: str) -> list[schemas.EvidenceOut]:
    """The files the shop attached to its answer are as hidden from the buyer as the answer itself (#95, #99a)."""
    stmt = select(ComplaintEvidence).where(ComplaintEvidence.complaint_id == complaint_id).order_by(ComplaintEvidence.evidence_id)
    if audience == "BUYER":
        stmt = stmt.where(ComplaintEvidence.submitted_by != EvidenceBy.SELLER.value)
    rows = session.scalars(stmt)
    return [schemas.EvidenceOut(evidence_id=e.evidence_id, submitted_by=e.submitted_by, uploaded_at=e.uploaded_at) for e in rows]


_NOTE_ACTIONS = {"BUYER": ("REQUEST_EVIDENCE",), "SELLER": ("ASK_SELLER",),
                 "STAFF": ("REQUEST_EVIDENCE", "ASK_SELLER", "ESCALATE", "RESUME")}


def _notes(session: Session, complaint_id: int, audience: str) -> list[schemas.StaffNoteOut]:
    """Staff notes for one audience, newest first. The ERD has no column for them, so they are read from
    AUDIT_LOG; escalate and resume notes are internal and only staff see them."""
    rows = session.execute(select(AuditLog.reason, AuditLog.action, AuditLog.logged_at).where(
        AuditLog.entity_name == "COMPLAINT", AuditLog.entity_id == str(complaint_id),
        AuditLog.action.in_(_NOTE_ACTIONS[audience])).order_by(AuditLog.log_id.desc()))
    return [schemas.StaffNoteOut(note=r or "", action=a, logged_at=t) for r, a, t in rows]


def _refunds(session: Session, complaint_id: int) -> list[Refund]:
    return list(session.scalars(select(Refund).where(Refund.complaint_id == complaint_id).order_by(Refund.refund_id)))


def _common(session: Session, c: Complaint, audience: str) -> dict:
    return dict(complaint_id=c.complaint_id, tracking_code=c.tracking_code, shop_order_id=c.shop_order_id, line_id=c.line_id,
                issue_type=c.issue_type, description=c.description, status=c.status, verification=c.verification,
                resolution=c.resolution, submitted_at=c.submitted_at, resolved_at=c.resolved_at,
                evidence=_evidence(session, c.complaint_id, audience), staff_notes=_notes(session, c.complaint_id, audience))


def buyer_out(session: Session, c: Complaint) -> schemas.BuyerComplaintOut:
    return schemas.BuyerComplaintOut(**_common(session, c, "BUYER"), refunds=[orders.refund_out(r) for r in _refunds(session, c.complaint_id)])


def seller_agrees(session: Session, complaint_id: int) -> bool | None:
    """The shop's choice has no column: it is kept in AUDIT_LOG.new_value of the EXPLAIN action."""
    value = session.scalar(select(AuditLog.new_value).where(
        AuditLog.entity_name == "COMPLAINT", AuditLog.entity_id == str(complaint_id), AuditLog.action == "EXPLAIN")
        .order_by(AuditLog.log_id.desc()).limit(1))
    return json.loads(value).get("agrees") if value else None


def _answer(session: Session, c: Complaint) -> dict:
    """The shop's one answer."""
    return dict(seller_explanation=c.seller_explanation, seller_agrees=seller_agrees(session, c.complaint_id),
                can_answer=c.status in ANSWERABLE and c.seller_explanation is None)


def seller_out(session: Session, c: Complaint) -> schemas.SellerComplaintOut:
    return schemas.SellerComplaintOut(**_common(session, c, "SELLER"), **_answer(session, c),
                                      refunds=[orders.refund_out(r) for r in _refunds(session, c.complaint_id)])


def _case_order(session: Session, so: ShopOrder) -> schemas.CaseOrder:
    order = session.get(Order, so.order_id)
    batches: dict[int, list[schemas.CaseBatch]] = {}
    rows = session.execute(
        select(OrderLine, ProductVersion.product_id, ProductVersion.product_name)
        .join(ProductVersion, ProductVersion.version_id == OrderLine.version_id)
        .where(OrderLine.shop_order_id == so.shop_order_id).order_by(OrderLine.line_id)).all()
    for line_id, quantity, batch in session.execute(
            select(StockReservation.line_id, StockReservation.quantity, Batch).join(Batch, Batch.batch_id == StockReservation.batch_id)
            .where(StockReservation.line_id.in_([line.line_id for line, *_ in rows])).order_by(Batch.expiry_date, Batch.batch_id)):
        batches.setdefault(line_id, []).append(schemas.CaseBatch(
            batch_id=batch.batch_id, batch_code=batch.batch_code, expiry_date=batch.expiry_date, quantity=quantity, is_locked=batch.is_locked))
    fields = orders._shop_order_fields(session, so)
    return schemas.CaseOrder(
        order_id=order.order_id, placed_at=order.placed_at, payment_method=order.payment_method, fulfillment_type=so.fulfillment_type,
        goods_total=fields["goods_total"], delivery_fee=fields["delivery_fee"],
        lines=[schemas.CaseLine(line_id=line.line_id, product_id=product_id, product_name=name, quantity=line.quantity,
                                unit_price=int(line.unit_price), batches=batches.get(line.line_id, [])) for line, product_id, name in rows])


def product_names(session: Session, places: list[tuple[int, int | None]]) -> list[list[str]]:
    """For each (shop order, line or None): the product of that line, or without a line every product of the order. One query."""
    lines: dict[int, list[tuple[int, str]]] = {}
    for so, line, name in session.execute(
            select(OrderLine.shop_order_id, OrderLine.line_id, ProductVersion.product_name)
            .join(ProductVersion, ProductVersion.version_id == OrderLine.version_id)
            .where(OrderLine.shop_order_id.in_({so for so, _ in places})).order_by(OrderLine.line_id)):
        lines.setdefault(so, []).append((line, name))
    return [[name for i, name in lines.get(so, []) if line is None or i == line] for so, line in places]


def _live_measures(session: Session, products: dict[int, str]) -> list[schemas.CaseMeasure]:
    product_id = func.coalesce(Measure.product_id, Batch.product_id)
    rows = session.execute(select(Measure, product_id, Batch.batch_code).outerjoin(Batch, Batch.batch_id == Measure.batch_id)
                           .where(product_id.in_(products), Measure.status.in_(LIVE_MEASURE)).order_by(Measure.measure_id))
    return [schemas.CaseMeasure(measure_id=m.measure_id, action=m.action, status=m.status, product_name=products[p], batch_code=code)
            for m, p, code in rows]


def _history(session: Session, c: Complaint, found: list[Refund]) -> list[schemas.CaseEvent]:
    is_refund = AuditLog.entity_name == "REFUND"
    rows = session.execute(
        select(AuditLog, Staff.full_name, Seller.shop_name)
        .outerjoin(Staff, Staff.staff_id == AuditLog.staff_id).outerjoin(Seller, Seller.seller_id == AuditLog.seller_id)
        .where(or_((AuditLog.entity_name == "COMPLAINT") & (AuditLog.entity_id == str(c.complaint_id)),
                   is_refund & AuditLog.entity_id.in_([str(r.refund_id) for r in found]))).order_by(AuditLog.log_id))
    amounts = {str(r.refund_id): int(r.amount) for r in found}
    out = []
    for row, staff_name, shop_name in rows:
        new = json.loads(row.new_value) if row.new_value else {}
        refund = row.entity_name == "REFUND"
        out.append(schemas.CaseEvent(at=row.logged_at, actor=row.actor_type, actor_name=staff_name or shop_name, subject=row.entity_name,
                                     action=row.action, status=new.get("status"), note=row.reason,
                                     amount=amounts[row.entity_id] if refund else None))
    return out


def viewer(session: Session, staff_id: int) -> schemas.CaseViewer:
    decides = has_permission(session, staff_id, "REFUND_APPROVE")
    limit = permission_limit(session, staff_id, "REFUND_APPROVE") if decides else None
    return schemas.CaseViewer(
        staff_id=staff_id, can_handle=has_permission(session, staff_id, "COMPLAINT_HANDLE"), can_decide_refund=decides,
        refund_limit=None if limit is None else int(limit),
        can_settle_payout=get_settings().demo_mode and has_permission(session, staff_id, "PAYMENT_RECONCILE"))


def staff_out(session: Session, c: Complaint, staff_id: int) -> schemas.StaffComplaintOut:
    so = session.get(ShopOrder, c.shop_order_id)
    found = _refunds(session, c.complaint_id)
    collected = refunds.collected(session, so)
    product_id, holder = None, session.get(Staff, c.assigned_to) if c.assigned_to else None
    if c.line_id is not None:
        product_id = session.get(ProductVersion, session.get(OrderLine, c.line_id).version_id).product_id
    order = _case_order(session, so)
    return schemas.StaffComplaintOut(
        **_common(session, c, "STAFF"), **_answer(session, c), buyer_id=session.get(Order, so.order_id).buyer_id,
        seller_id=so.seller_id, assigned_to=c.assigned_to, shop_order_status=so.status, product_id=product_id,
        shop_name=session.get(Seller, so.seller_id).shop_name,
        assigned_name=holder.full_name if holder else None, assigned_active=holder.is_active if holder else None, order=order,
        history=_history(session, c, found), refunds=[refunds.staff_out(session, r) for r in found], collected=collected,
        live_measures=_live_measures(session, {x.product_id: x.product_name for x in order.lines if product_id in (None, x.product_id)}),
        refund_available=max(collected - refunds.committed(session, so.shop_order_id), 0), viewer=viewer(session, staff_id))


# --- buyer -------------------------------------------------------------------------------------------------

def _new_tracking_code(session: Session) -> str:
    while True:
        code = "KN" + uuid.uuid4().hex[:10].upper()
        if session.scalar(select(Complaint.complaint_id).where(Complaint.tracking_code == code)) is None:
            return code


def _eligible(session: Session, so: ShopOrder, issue_type: str) -> bool:
    """DELIVERED or COMPLETED; NOT_RECEIVED also while SHIPPING once the live shipment's promised_at has passed (#58).
    PICKUP: the buyer collected the goods in person (the seller checked the code), so NOT_RECEIVED is never allowed."""
    if issue_type == IssueType.NOT_RECEIVED.value and so.fulfillment_type == FulfillmentType.PICKUP.value:
        return False
    if so.status in (ShopOrderStatus.DELIVERED.value, ShopOrderStatus.COMPLETED.value):
        return True
    if so.status == ShopOrderStatus.SHIPPING.value and issue_type == IssueType.NOT_RECEIVED.value:
        promised = session.scalar(select(Shipment.promised_at).where(
            Shipment.shop_order_id == so.shop_order_id, Shipment.status.notin_(_DEAD_SHIPMENT))
            .order_by(Shipment.shipment_id.desc()))
        return promised is not None and clock.now() > promised
    return False


def _save_files(session: Session, c: Complaint, uploads: list[storage.IncomingFile], by: EvidenceBy, now: datetime) -> None:
    for upload in uploads:
        session.add(ComplaintEvidence(complaint_id=c.complaint_id, file_url=storage.save(upload, "complaints"),
                                      submitted_by=by.value, uploaded_at=now))
    session.flush()


def _too_many(uploads: list) -> None:
    if len(uploads) > MAX_FILES:
        raise Invalid("TOO_MANY_FILES", f"Mỗi lần gửi tối đa {MAX_FILES} tệp.", {"max_files": MAX_FILES})


def submit(session: Session, buyer_id: int, shop_order_id: int, line_id: int | None, issue_type: str, description: str,
           uploads: list[storage.IncomingFile]) -> schemas.BuyerComplaintOut:
    _too_many(uploads)
    found = session.get(ShopOrder, shop_order_id)
    if found is None or session.get(Order, found.order_id).buyer_id != buyer_id:
        raise NotFound("SHOP_ORDER_NOT_FOUND", "Không tìm thấy đơn của shop.")
    so = lifecycle.lock_shop_order(session, shop_order_id)
    if line_id is not None:
        line = session.get(OrderLine, line_id)
        if line is None or line.shop_order_id != shop_order_id:
            raise NotFound("ORDER_LINE_NOT_FOUND", "Không tìm thấy dòng hàng trong đơn này.")
    if not _eligible(session, so, issue_type):
        raise Conflict("COMPLAINT_NOT_ALLOWED", "Đơn ở trạng thái này chưa khiếu nại được.", {"status": so.status})
    same_line = Complaint.line_id.is_(None) if line_id is None else Complaint.line_id == line_id
    if session.scalar(select(exists().where(Complaint.shop_order_id == shop_order_id, same_line,
                                            Complaint.status.in_(UNFINISHED)))):
        raise Conflict("COMPLAINT_EXISTS", "Đơn (dòng hàng) này đã có một khiếu nại chưa kết thúc.")
    now = clock.now()
    # NOT_RECEIVED starts OPEN without files: no photo proves a missing parcel (#58).
    waits = not uploads and issue_type != IssueType.NOT_RECEIVED.value
    c = Complaint(shop_order_id=shop_order_id, line_id=line_id, tracking_code=_new_tracking_code(session), issue_type=issue_type,
                  description=description, status=(S.NEED_EVIDENCE if waits else S.OPEN).value,
                  verification=Verification.UNVERIFIED.value, submitted_at=now)
    session.add(c)
    session.flush()
    _save_files(session, c, uploads, EvidenceBy.BUYER, now)
    record(session, Actor.buyer(buyer_id), "COMPLAINT", c.complaint_id, "SUBMIT",
           new={"status": c.status, "shop_order_id": shop_order_id, "line_id": line_id, "issue_type": issue_type,
                "files": len(uploads)})
    notify("SELLER", so.seller_id, "COMPLAINT_SUBMITTED", {"complaint_id": c.complaint_id, "shop_order_id": shop_order_id})
    return buyer_out(session, c)


def _buyer_complaint(session: Session, buyer_id: int, complaint_id: int) -> Complaint:
    c = session.get(Complaint, complaint_id)
    if c is None or session.get(Order, session.get(ShopOrder, c.shop_order_id).order_id).buyer_id != buyer_id:
        raise _not_found()
    return c


def list_for_buyer(session: Session, buyer_id: int) -> list[schemas.BuyerComplaintOut]:
    rows = session.scalars(select(Complaint).join(ShopOrder, ShopOrder.shop_order_id == Complaint.shop_order_id)
                           .join(Order, Order.order_id == ShopOrder.order_id).where(Order.buyer_id == buyer_id)
                           .order_by(Complaint.complaint_id.desc()))
    return [buyer_out(session, c) for c in rows]


def get_for_buyer(session: Session, buyer_id: int, complaint_id: int) -> schemas.BuyerComplaintOut:
    return buyer_out(session, _buyer_complaint(session, buyer_id, complaint_id))


def add_buyer_evidence(session: Session, buyer_id: int, complaint_id: int,
                       uploads: list[storage.IncomingFile]) -> schemas.BuyerComplaintOut:
    _too_many(uploads)
    _buyer_complaint(session, buyer_id, complaint_id)
    c = _lock(session, complaint_id)
    if c.status not in UNFINISHED:
        raise _status_conflict(c.status)
    now = clock.now()
    _save_files(session, c, uploads, EvidenceBy.BUYER, now)
    old = c.status
    if c.status == S.NEED_EVIDENCE.value:
        c.status = S.OPEN.value
    record(session, Actor.buyer(buyer_id), "COMPLAINT", complaint_id, "EVIDENCE_ADD",
           old={"status": old}, new={"status": c.status, "files": len(uploads)})
    notify("STAFF", c.assigned_to, "COMPLAINT_EVIDENCE_ADDED", {"complaint_id": complaint_id})
    return buyer_out(session, c)


def _close(session: Session, c: Complaint, actor: Actor, action: str, reason: str, now: datetime) -> None:
    old = c.status
    c.status, c.resolution, c.resolved_at = S.CLOSED.value, reason, now
    session.flush()
    record(session, actor, "COMPLAINT", c.complaint_id, action, old={"status": old}, new={"status": c.status}, reason=reason)


def withdraw(session: Session, buyer_id: int, complaint_id: int) -> schemas.BuyerComplaintOut:
    _buyer_complaint(session, buyer_id, complaint_id)
    c = _lock(session, complaint_id)
    if c.status not in UNFINISHED:
        raise _status_conflict(c.status)
    _close(session, c, Actor.buyer(buyer_id), "WITHDRAW", "Người mua rút khiếu nại", clock.now())
    notify("STAFF", c.assigned_to, "COMPLAINT_WITHDRAWN", {"complaint_id": complaint_id})
    return buyer_out(session, c)


# --- seller ------------------------------------------------------------------------------------------------

def _seller_complaint(session: Session, seller_id: int, complaint_id: int) -> Complaint:
    c = session.get(Complaint, complaint_id)
    if c is None or session.get(ShopOrder, c.shop_order_id).seller_id != seller_id:
        raise _not_found()
    return c


def list_for_seller(session: Session, seller_id: int, status: str | None) -> list[schemas.SellerComplaintOut]:
    stmt = (select(Complaint).join(ShopOrder, ShopOrder.shop_order_id == Complaint.shop_order_id)
            .where(ShopOrder.seller_id == seller_id).order_by(Complaint.complaint_id.desc()))
    if status:
        stmt = stmt.where(Complaint.status == status)
    return [seller_out(session, c) for c in session.scalars(stmt)]


def get_for_seller(session: Session, seller_id: int, complaint_id: int) -> schemas.SellerComplaintOut:
    return seller_out(session, _seller_complaint(session, seller_id, complaint_id))


def _already_answered() -> Conflict:
    return Conflict("COMPLAINT_ALREADY_ANSWERED", "Cửa hàng đã trả lời khiếu nại này; mỗi khiếu nại chỉ trả lời một lần.")


def explain(session: Session, seller_id: int, complaint_id: int, explanation: str, agrees: bool,
            uploads: list[storage.IncomingFile]) -> schemas.SellerComplaintOut:
    """The shop answers once, asked or not (Decisions 2026-12-24). Agreeing changes nothing else: staff still decide."""
    _too_many(uploads)
    _seller_complaint(session, seller_id, complaint_id)
    c = _lock(session, complaint_id)
    if c.status not in ANSWERABLE:
        raise _status_conflict(c.status)
    if c.seller_explanation is not None:
        raise _already_answered()
    now, old = clock.now(), c.status
    c.seller_explanation, c.status = explanation, S.OPEN.value
    _save_files(session, c, uploads, EvidenceBy.SELLER, now)
    record(session, Actor.seller(seller_id), "COMPLAINT", complaint_id, "EXPLAIN",
           old={"status": old}, new={"status": c.status, "files": len(uploads), "agrees": agrees})
    notify("STAFF", c.assigned_to, "COMPLAINT_SELLER_EXPLAINED", {"complaint_id": complaint_id})
    return seller_out(session, c)


# --- staff -------------------------------------------------------------------------------------------------

def _has_refund(*where):
    return exists().where(Refund.complaint_id == Complaint.complaint_id, *where)


def require_case_reader(session: Session, staff_id: int, complaint_id: int) -> None:
    """COMPLAINT_HANDLE reads every case. A holder of REFUND_APPROVE alone (the Administrator) reads the cases that
    have a refund, because that is what they decide."""
    if has_permission(session, staff_id, "COMPLAINT_HANDLE"):
        return
    permission_limit(session, staff_id, "REFUND_APPROVE")  # 403 without it
    if session.scalar(select(Refund.refund_id).where(Refund.complaint_id == complaint_id).limit(1)) is None:
        raise Forbidden("PERMISSION_DENIED", "Bạn chỉ xem được khiếu nại đã có khoản hoàn tiền.", {"permission": "COMPLAINT_HANDLE"})


def needs_action(session: Session, staff_id: int):
    """The cases this staff member can move on now, as a WHERE clause; None without a permission. OPEN or ESCALATED and
    theirs or nobody's; or left by a colleague whose account is inactive; or with a refund they may decide."""
    parts = []
    if has_permission(session, staff_id, "COMPLAINT_HANDLE"):
        parts.append(Complaint.status.in_([S.OPEN.value, S.ESCALATED.value])
                     & or_(Complaint.assigned_to.is_(None), Complaint.assigned_to == staff_id))
        parts.append(Complaint.status.in_(UNFINISHED) & Complaint.assigned_to.in_(select(Staff.staff_id).where(Staff.is_active.is_(False))))
    if has_permission(session, staff_id, "REFUND_APPROVE"):
        parts.append(_has_refund(Refund.status.in_(refunds.decidable(permission_limit(session, staff_id, "REFUND_APPROVE")))))
    return or_(*parts) if parts else None


def queue(session: Session, staff_id: int, status: str | None, assigned: str, seller_id: int | None,
          product_id: int | None, todo: bool = False) -> list[schemas.StaffQueueItem]:
    last = aliased(Refund)
    newest = select(func.max(Refund.refund_id)).where(Refund.complaint_id == Complaint.complaint_id).correlate(Complaint).scalar_subquery()
    stmt = (select(Complaint, ShopOrder.seller_id, Seller.shop_name, Staff.full_name, Staff.is_active, last.status)
            .join(ShopOrder, ShopOrder.shop_order_id == Complaint.shop_order_id).join(Seller, Seller.seller_id == ShopOrder.seller_id)
            .outerjoin(Staff, Staff.staff_id == Complaint.assigned_to).outerjoin(last, last.refund_id == newest)
            .order_by(Complaint.complaint_id))
    if not has_permission(session, staff_id, "COMPLAINT_HANDLE"):
        stmt = stmt.where(_has_refund())
    if todo:
        stmt = stmt.where(needs_action(session, staff_id))
    if status:
        stmt = stmt.where(Complaint.status == status)
    if assigned == "ME":
        stmt = stmt.where(Complaint.assigned_to == staff_id)
    elif assigned == "NONE":
        stmt = stmt.where(Complaint.assigned_to.is_(None))
    if seller_id is not None:
        stmt = stmt.where(ShopOrder.seller_id == seller_id)
    if product_id is not None:
        stmt = stmt.where(exists().where(OrderLine.line_id == Complaint.line_id, OrderLine.version_id == ProductVersion.version_id,
                                         ProductVersion.product_id == product_id))
    rows = session.execute(stmt).all()
    names = product_names(session, [(c.shop_order_id, c.line_id) for c, *_ in rows])
    return [schemas.StaffQueueItem(complaint_id=c.complaint_id, tracking_code=c.tracking_code, shop_order_id=c.shop_order_id,
                                   seller_id=sid, issue_type=c.issue_type, status=c.status, verification=c.verification,
                                   assigned_to=c.assigned_to, submitted_at=c.submitted_at, shop_name=shop, assigned_name=name, assigned_active=active,
                                   seller_answered=c.seller_explanation is not None, refund_status=refund, product_names=products)
            for (c, sid, shop, name, active, refund), products in zip(rows, names, strict=True)]


def get_for_staff(session: Session, staff_id: int, complaint_id: int) -> schemas.StaffComplaintOut:
    c = session.get(Complaint, complaint_id)
    if c is None:
        raise _not_found()
    require_case_reader(session, staff_id, complaint_id)
    return staff_out(session, c, staff_id)


def claim(session: Session, staff_id: int, complaint_id: int) -> schemas.StaffComplaintOut:
    c = _lock(session, complaint_id)
    if c.status not in UNFINISHED:
        raise _status_conflict(c.status)
    if c.assigned_to is None:
        c.assigned_to = staff_id
        record(session, Actor.staff(staff_id), "COMPLAINT", complaint_id, "CLAIM", new={"assigned_to": staff_id})
    elif c.assigned_to != staff_id:
        if session.scalar(select(Staff.is_active).where(Staff.staff_id == c.assigned_to)):
            raise Conflict("COMPLAINT_ASSIGNED", "Khiếu nại đã được nhân viên khác nhận.")
        left_by, c.assigned_to = c.assigned_to, staff_id  # nobody else could ever move the case (#99c)
        record(session, Actor.staff(staff_id), "COMPLAINT", complaint_id, "TAKE_OVER", old={"assigned_to": left_by},
               new={"assigned_to": staff_id}, reason="Tài khoản của người phụ trách trước đã ngừng hoạt động")
    return staff_out(session, c, staff_id)


def _step(session: Session, staff_id: int, complaint_id: int, action: str, sources: set[str], target: str,
          reason: str | None, refuse=None, **fields) -> Complaint:
    """The assignee moves the complaint from one of `sources` to `target`; everyone else gets NOT_ASSIGNEE."""
    c = _lock(session, complaint_id)
    if c.assigned_to != staff_id:
        raise Conflict("NOT_ASSIGNEE", "Chỉ nhân viên đang phụ trách khiếu nại này mới thao tác được.")
    if c.status not in sources:
        raise _status_conflict(c.status)
    if refuse is not None and refuse(c):
        raise _already_answered()
    old = c.status
    c.status = target
    for name, value in fields.items():
        setattr(c, name, value)
    session.flush()
    record(session, Actor.staff(staff_id), "COMPLAINT", complaint_id, action, old={"status": old},
           new={"status": target, **fields}, reason=reason)
    return c


def _buyer_id(session: Session, c: Complaint) -> int:
    return session.get(Order, session.get(ShopOrder, c.shop_order_id).order_id).buyer_id


def request_evidence(session: Session, staff_id: int, complaint_id: int, note: str) -> schemas.StaffComplaintOut:
    c = _step(session, staff_id, complaint_id, "REQUEST_EVIDENCE", {S.OPEN.value}, S.NEED_EVIDENCE.value, note)
    notify("BUYER", _buyer_id(session, c), "COMPLAINT_NEED_EVIDENCE", {"complaint_id": complaint_id, "note": note})
    return staff_out(session, c, staff_id)


def ask_seller(session: Session, staff_id: int, complaint_id: int, note: str) -> schemas.StaffComplaintOut:
    c = _step(session, staff_id, complaint_id, "ASK_SELLER", {S.OPEN.value}, S.AWAITING_SELLER.value, note,
              refuse=lambda x: x.seller_explanation is not None)  # it could not answer again, so the case would only wait
    notify("SELLER", session.get(ShopOrder, c.shop_order_id).seller_id, "COMPLAINT_SELLER_ASKED",
           {"complaint_id": complaint_id, "note": note})
    return staff_out(session, c, staff_id)


def escalate(session: Session, staff_id: int, complaint_id: int, note: str) -> schemas.StaffComplaintOut:
    c = _step(session, staff_id, complaint_id, "ESCALATE", {S.OPEN.value}, S.ESCALATED.value, note)
    return staff_out(session, c, staff_id)


def resume(session: Session, staff_id: int, complaint_id: int, note: str) -> schemas.StaffComplaintOut:
    """The buyer or the seller never answered: the assignee puts the case back to OPEN."""
    c = _step(session, staff_id, complaint_id, "RESUME", {S.NEED_EVIDENCE.value, S.AWAITING_SELLER.value}, S.OPEN.value, note)
    return staff_out(session, c, staff_id)


def resolve(session: Session, staff_id: int, complaint_id: int, verification: str, resolution: str) -> schemas.StaffComplaintOut:
    c = _step(session, staff_id, complaint_id, "RESOLVE", {S.OPEN.value, S.ESCALATED.value}, S.RESOLVED.value, resolution,
              verification=verification, resolution=resolution, resolved_at=clock.now())
    notify("BUYER", _buyer_id(session, c), "COMPLAINT_RESOLVED", {"complaint_id": complaint_id, "verification": verification})
    notify("SELLER", session.get(ShopOrder, c.shop_order_id).seller_id, "COMPLAINT_RESOLVED", {"complaint_id": complaint_id})
    return staff_out(session, c, staff_id)


def close(session: Session, staff_id: int, complaint_id: int, reason: str) -> schemas.StaffComplaintOut:
    c = _step(session, staff_id, complaint_id, "CLOSE", UNFINISHED, S.CLOSED.value, reason, resolution=reason,
              resolved_at=clock.now())
    notify("BUYER", _buyer_id(session, c), "COMPLAINT_CLOSED", {"complaint_id": complaint_id})
    return staff_out(session, c, staff_id)


# --- evidence files ----------------------------------------------------------------------------------------

def evidence_path(session: Session, kind: str, account_id: int, evidence_id: int):
    """The stored file of an evidence row for its buyer or its shop; anyone else sees "not found"."""
    e = session.get(ComplaintEvidence, evidence_id)
    missing = NotFound("EVIDENCE_NOT_FOUND", "Không tìm thấy tệp bằng chứng.")
    if e is None:
        raise missing
    so = session.get(ShopOrder, session.get(Complaint, e.complaint_id).shop_order_id)
    if kind == "BUYER" and (session.get(Order, so.order_id).buyer_id != account_id or e.submitted_by == EvidenceBy.SELLER.value):
        raise missing  # the shop's own files: "not found", the same answer as for a stranger's file
    if kind == "SELLER" and so.seller_id != account_id:
        raise missing
    if kind == "STAFF":
        require_case_reader(session, account_id, e.complaint_id)
        record(session, Actor.staff(account_id), "COMPLAINT_EVIDENCE", evidence_id, "DOWNLOAD_FILE",
               new={"complaint_id": e.complaint_id})
    return storage.resolve(e.file_url)
