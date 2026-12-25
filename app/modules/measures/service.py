"""UC16 · Hide a product or lock a batch (ERD §8; Decisions 2026-12-15 M6b: #63, #68–#70, #73).

Lock order: MEASURE row, then the PRODUCT or BATCH row it changes. Applying or lifting sets
PRODUCT.staff_hidden / BATCH.is_locked in the same transaction. Locking a batch does not touch reservations
that already exist (#73): orders placed before the lock can still be fulfilled."""

from sqlalchemy import BigInteger, and_, cast, exists, func, select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.errors import Conflict, Forbidden, NotFound
from app.models import (
    AuditLog,
    Batch,
    Complaint,
    Measure,
    Order,
    OrderLine,
    Product,
    ProductVersion,
    ShopOrder,
    StockReservation,
)
from app.models.enums import (
    ComplaintStatus,
    MeasureAction,
    MeasureStatus,
    ReservationStatus,
    ShopOrderStatus,
    Verification,
)
from app.modules.measures import schemas
from app.shared.audit import Actor, record
from app.shared.notify import notify
from app.shared.permissions import has_permission

M = MeasureStatus
LIVE = {M.PROPOSED.value, M.ESCALATED.value, M.APPLIED.value}
IN_FLIGHT = {ShopOrderStatus.PLACED.value, ShopOrderStatus.ACCEPTED.value, ShopOrderStatus.CANCEL_PENDING.value,
             ShopOrderStatus.SHIPPING.value}


def not_found() -> NotFound:
    return NotFound("MEASURE_NOT_FOUND", "Không tìm thấy biện pháp.")


def _conflict(status: str) -> Conflict:
    return Conflict("MEASURE_STATUS_CONFLICT", "Trạng thái hiện tại của biện pháp không cho phép thao tác này.", {"status": status})


ESCALATED_PERMISSION = "MEASURE_ESCALATED"


def _beyond_support() -> Forbidden:
    return Forbidden("PERMISSION_DENIED", "Biện pháp này vượt thẩm quyền của nhân viên hỗ trợ; cần quyền quyết định vụ việc vượt quyền.",
                     {"permission": ESCALATED_PERMISSION})


def out(m: Measure) -> schemas.MeasureOut:
    return schemas.MeasureOut(measure_id=m.measure_id, complaint_id=m.complaint_id, action=m.action, product_id=m.product_id,
                              batch_id=m.batch_id, proposed_by=m.proposed_by, decided_by=m.decided_by, status=m.status,
                              reason=m.reason, proposed_at=m.proposed_at, decided_at=m.decided_at, lifted_at=m.lifted_at)


def _lock(session: Session, measure_id: int) -> Measure:
    m = session.scalars(select(Measure).where(Measure.measure_id == measure_id).with_for_update()
                        .execution_options(populate_existing=True)).first()
    if m is None:
        raise not_found()
    return m


def _lock_target(session: Session, m: Measure) -> Product | Batch:
    stmt = (select(Product).where(Product.product_id == m.product_id) if m.action == MeasureAction.HIDE_PRODUCT.value
            else select(Batch).where(Batch.batch_id == m.batch_id))
    return session.scalars(stmt.with_for_update().execution_options(populate_existing=True)).first()


def product_of(session: Session, m: Measure) -> Product:
    return session.get(Product, m.product_id if m.product_id is not None else session.get(Batch, m.batch_id).product_id)


# --- reading ------------------------------------------------------------------------------------------------

def list_all(session: Session, status: str | None) -> list[schemas.MeasureOut]:
    stmt = select(Measure).order_by(Measure.measure_id)
    if status:
        stmt = stmt.where(Measure.status == status)
    return [out(m) for m in session.scalars(stmt)]


def get(session: Session, measure_id: int) -> schemas.MeasureOut:
    m = session.get(Measure, measure_id)
    if m is None:
        raise not_found()
    return out(m)


def for_seller(session: Session, seller_id: int) -> list[schemas.MeasureOut]:
    on_product = select(Product.product_id).where(Product.seller_id == seller_id)
    on_batch = select(Batch.batch_id).join(Product, Product.product_id == Batch.product_id).where(Product.seller_id == seller_id)
    rows = session.scalars(select(Measure).where(Measure.product_id.in_(on_product) | Measure.batch_id.in_(on_batch))
                           .order_by(Measure.measure_id))
    return [out(m) for m in rows]


def _affected(session: Session, m: Measure) -> list[schemas.AffectedOrderOut]:
    if m.action == MeasureAction.HIDE_PRODUCT.value:
        stmt = (select(ShopOrder, func.sum(OrderLine.quantity))
                .join(OrderLine, OrderLine.shop_order_id == ShopOrder.shop_order_id)
                .join(ProductVersion, ProductVersion.version_id == OrderLine.version_id)
                .where(ProductVersion.product_id == m.product_id, ShopOrder.status.in_(IN_FLIGHT))
                .group_by(ShopOrder.shop_order_id))
    else:
        stmt = (select(ShopOrder, func.sum(StockReservation.quantity))
                .join(OrderLine, OrderLine.shop_order_id == ShopOrder.shop_order_id)
                .join(StockReservation, StockReservation.line_id == OrderLine.line_id)
                .where(StockReservation.batch_id == m.batch_id, StockReservation.status == ReservationStatus.RESERVED.value)
                .group_by(ShopOrder.shop_order_id))
    return [schemas.AffectedOrderOut(shop_order_id=so.shop_order_id, order_id=so.order_id, seller_id=so.seller_id,
                                     buyer_id=session.get(Order, so.order_id).buyer_id, status=so.status, quantity=int(qty))
            for so, qty in session.execute(stmt.order_by(ShopOrder.shop_order_id))]


def affected_orders(session: Session, measure_id: int) -> list[schemas.AffectedOrderOut]:
    m = session.get(Measure, measure_id)
    if m is None:
        raise not_found()
    return _affected(session, m)


# --- proposing and deciding ---------------------------------------------------------------------------------

def propose(session: Session, staff_id: int, body: schemas.ProposeIn) -> schemas.MeasureOut:
    if body.action == MeasureAction.HIDE_PRODUCT.value:
        if session.get(Product, body.product_id) is None:
            raise NotFound("PRODUCT_NOT_FOUND", "Không tìm thấy sản phẩm.")
    elif session.get(Batch, body.batch_id) is None:
        raise NotFound("BATCH_NOT_FOUND", "Không tìm thấy lô hàng.")
    if body.complaint_id is not None and session.get(Complaint, body.complaint_id) is None:
        raise NotFound("COMPLAINT_NOT_FOUND", "Không tìm thấy khiếu nại.")
    target = Measure(action=body.action, product_id=body.product_id, batch_id=body.batch_id)
    _lock_target(session, target)  # serialises two proposals for the same product or batch
    where = Measure.product_id == body.product_id if body.product_id is not None else Measure.batch_id == body.batch_id
    if session.scalar(select(Measure.measure_id).where(where, Measure.status.in_(LIVE))) is not None:
        raise Conflict("MEASURE_EXISTS", "Sản phẩm hoặc lô này đã có một biện pháp đang hiệu lực hoặc chờ quyết định.")
    m = Measure(complaint_id=body.complaint_id, action=body.action, product_id=body.product_id, batch_id=body.batch_id,
                proposed_by=staff_id, status=M.PROPOSED.value, reason=body.reason, proposed_at=clock.now())
    session.add(m)
    session.flush()
    record(session, Actor.staff(staff_id), "MEASURE", m.measure_id, "PROPOSE",
           new={"action": m.action, "product_id": m.product_id, "batch_id": m.batch_id, "complaint_id": m.complaint_id},
           reason=body.reason)
    return out(m)


def is_confirmed(c: Complaint) -> bool:
    return c.status == ComplaintStatus.RESOLVED.value and c.verification == Verification.CONFIRMED.value


def waiting_complaints():
    """Complaints found right for which nobody has proposed a measure or written down that none is needed, as a WHERE clause.
    The second answer lives in AUDIT_LOG only."""
    settled = select(cast(AuditLog.entity_id, BigInteger)).where(AuditLog.entity_name == "COMPLAINT", AuditLog.action == "NO_MEASURE")
    return and_(Complaint.status == ComplaintStatus.RESOLVED.value, Complaint.verification == Verification.CONFIRMED.value,
                ~exists().where(Measure.complaint_id == Complaint.complaint_id), Complaint.complaint_id.not_in(settled))


def no_measure(session: Session, staff_id: int, complaint_id: int, reason: str) -> None:
    """A confirmed complaint needs no measure. The complaint does not change, and a measure can still be proposed later."""
    if session.scalar(select(Complaint).where(Complaint.complaint_id == complaint_id).with_for_update()) is None:
        raise NotFound("COMPLAINT_NOT_FOUND", "Không tìm thấy khiếu nại.")
    if session.scalar(select(Complaint.complaint_id).where(Complaint.complaint_id == complaint_id, waiting_complaints())) is None:
        raise Conflict("COMPLAINT_NOT_WAITING", "Khiếu nại này không còn chờ biện pháp: đã có đề xuất, đã ghi là không cần, "
                       "hoặc chưa được kết luận là đúng.")
    record(session, Actor.staff(staff_id), "COMPLAINT", complaint_id, "NO_MEASURE", reason=reason)


def _backed_by_confirmed_complaint(session: Session, m: Measure) -> bool:
    """#70: the complaint is RESOLVED as CONFIRMED and the batch is of a product in that complaint's shop order."""
    if m.action != MeasureAction.LOCK_BATCH.value or m.complaint_id is None:
        return False
    c = session.get(Complaint, m.complaint_id)
    if not is_confirmed(c):
        return False
    in_order = select(ProductVersion.product_id).join(OrderLine, OrderLine.version_id == ProductVersion.version_id) \
        .where(OrderLine.shop_order_id == c.shop_order_id)
    return session.scalar(select(Batch.batch_id).where(Batch.batch_id == m.batch_id, Batch.product_id.in_(in_order))) is not None


def _notify_parties(session: Session, m: Measure, event: str) -> None:
    notify("SELLER", product_of(session, m).seller_id, event, {"measure_id": m.measure_id, "action": m.action})
    for a in _affected(session, m):
        notify("BUYER", a.buyer_id, event, {"measure_id": m.measure_id, "shop_order_id": a.shop_order_id})


def apply(session: Session, staff_id: int, measure_id: int) -> schemas.MeasureOut:
    m = _lock(session, measure_id)
    admin = has_permission(session, staff_id, ESCALATED_PERMISSION)
    if m.status == M.ESCALATED.value:
        if not admin:
            raise _beyond_support()
    elif m.status == M.PROPOSED.value:
        if not admin and not _backed_by_confirmed_complaint(session, m):  # HIDE_PRODUCT never is (#63)
            m.status = M.ESCALATED.value
            session.flush()
            record(session, Actor.staff(staff_id), "MEASURE", measure_id, "ESCALATE", old={"status": M.PROPOSED.value},
                   new={"status": m.status}, reason="Vượt thẩm quyền của nhân viên hỗ trợ")
            return out(m)
    else:
        raise _conflict(m.status)
    target = _lock_target(session, m)
    old = m.status
    if m.action == MeasureAction.HIDE_PRODUCT.value:
        target.staff_hidden = True
    else:
        target.is_locked, target.updated_at = True, clock.now()
    m.status, m.decided_by, m.decided_at = M.APPLIED.value, staff_id, clock.now()
    session.flush()
    record(session, Actor.staff(staff_id), "MEASURE", measure_id, "APPLY", old={"status": old}, new={"status": m.status})
    _notify_parties(session, m, "MEASURE_APPLIED")
    return out(m)


def reject(session: Session, staff_id: int, measure_id: int, reason: str) -> schemas.MeasureOut:
    m = _lock(session, measure_id)
    if m.status not in (M.PROPOSED.value, M.ESCALATED.value):
        raise _conflict(m.status)
    if m.status == M.ESCALATED.value and not has_permission(session, staff_id, ESCALATED_PERMISSION):
        raise _beyond_support()
    old = m.status
    m.status, m.decided_by, m.decided_at = M.REJECTED.value, staff_id, clock.now()
    session.flush()
    record(session, Actor.staff(staff_id), "MEASURE", measure_id, "REJECT", old={"status": old}, new={"status": m.status},
           reason=reason)
    return out(m)


def lift(session: Session, staff_id: int, measure_id: int, reason: str) -> schemas.MeasureOut:
    m = _lock(session, measure_id)
    if m.status != M.APPLIED.value:
        raise _conflict(m.status)
    if m.action == MeasureAction.HIDE_PRODUCT.value and not has_permission(session, staff_id, ESCALATED_PERMISSION):
        raise _beyond_support()  # #69
    target = _lock_target(session, m)
    if m.action == MeasureAction.HIDE_PRODUCT.value:
        target.staff_hidden = False
    else:
        target.is_locked, target.updated_at = False, clock.now()
    m.status, m.lifted_at = M.LIFTED.value, clock.now()
    session.flush()
    record(session, Actor.staff(staff_id), "MEASURE", measure_id, "LIFT", old={"status": M.APPLIED.value},
           new={"status": m.status}, reason=reason)
    _notify_parties(session, m, "MEASURE_LIFTED")
    return out(m)
