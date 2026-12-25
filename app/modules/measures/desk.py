"""UC16 · the staff pages: find what to act on, one step from a case to a measure, the list, and one measure with its
case and its orders. Buyers are never named here. Deciding stays in service.py."""

from sqlalchemy import and_, case, exists, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.core import clock
from app.core.errors import Conflict, Forbidden, Invalid, NotFound
from app.models import (
    AuditLog,
    Batch,
    Complaint,
    ComplaintEvidence,
    Measure,
    Order,
    OrderLine,
    Product,
    ProductVersion,
    Seller,
    ShopOrder,
    Staff,
    StockReservation,
    VersionDecision,
    VersionImage,
)
from app.models.enums import MeasureAction, ReservationStatus, ReviewStatus, SellingStatus, ShopOrderStatus, VersionDecisionType
from app.modules.complaints import service as complaints
from app.modules.measures import schemas, service
from app.modules.products import catalog
from app.shared import storage
from app.shared.audit import Actor, record
from app.shared.permissions import has_permission

M = service.M
TABS = {"pending": (M.PROPOSED.value, M.ESCALATED.value), "active": (M.APPLIED.value,), "ended": (M.REJECTED.value, M.LIFTED.value)}
MAX_ORDERS = 200
_GONE = (ShopOrderStatus.CANCELLED.value, ShopOrderStatus.REJECTED.value)
_DELIVERED = (ShopOrderStatus.DELIVERED.value, ShopOrderStatus.COMPLETED.value)
_TAKEN = (ReservationStatus.RESERVED.value, ReservationStatus.FULFILLED.value)


def _shown_version():
    """The version that names a product here: the newest one that is not a draft; a draft only when there is nothing else."""
    v = aliased(ProductVersion)
    return (select(v.version_id).where(v.product_id == Product.product_id)
            .order_by(v.review_status == ReviewStatus.DRAFT.value, v.version_no.desc()).limit(1).correlate(Product).scalar_subquery())


def _photo():
    """The product photo, else the front label, as in the catalogue."""
    return (select(VersionImage.image_id).where(VersionImage.version_id == ProductVersion.version_id, VersionImage.face.in_(("OTHER", "FRONT")))
            .order_by(VersionImage.face == "FRONT", VersionImage.image_id).limit(1).correlate(ProductVersion).scalar_subquery())


def _image():
    """The photo only while the product is on sale: any other opens for PRODUCT_REVIEW alone (#30), so these readers would get
    a broken picture. This only saves the page a refused request; whether the file opens is decided where it is served."""
    stock = aliased(Batch)
    in_stock = exists().where(stock.product_id == Product.product_id, stock.is_locked.is_(False), stock.expiry_date >= clock.today(),
                              stock.quantity_on_hand > 0).correlate(Product)
    public = and_(ProductVersion.review_status == ReviewStatus.APPROVED.value, Seller.selling_status == SellingStatus.ACTIVE.value,
                  Product.seller_hidden.is_(False), Product.staff_hidden.is_(False), in_stock)
    return case((public, _photo()))


def _products_of_order(shop_order_id: int):
    v = aliased(ProductVersion)
    return select(v.product_id).join(OrderLine, OrderLine.version_id == v.version_id).where(OrderLine.shop_order_id == shop_order_id)


def _in_order(session: Session, shop_order_id: int, product_id: int) -> bool:
    return session.scalar(select(Product.product_id).where(
        Product.product_id == product_id, Product.product_id.in_(_products_of_order(shop_order_id)))) is not None


# --- choosing what to act on ----------------------------------------------------------------------------------

def _live(session: Session, column, ids: list[int]) -> dict[int, int]:
    rows = session.execute(select(column, Measure.measure_id).where(column.in_(ids), Measure.status.in_(service.LIVE)))
    return {target: measure_id for target, measure_id in rows}


def _open_orders(session: Session, column, join, ids: list[int], *where) -> dict[int, int]:
    """The open orders the confirmation names, by product or by batch: what _orders() counts for one measure."""
    rows = session.execute(select(column, func.count(OrderLine.shop_order_id.distinct())).select_from(OrderLine).join(*join)
                           .join(ShopOrder, ShopOrder.shop_order_id == OrderLine.shop_order_id)
                           .where(column.in_(ids), ShopOrder.status.in_(service.IN_FLIGHT), *where).group_by(column))
    return {target: n for target, n in rows}


def targets(session: Session, staff_id: int, q: str | None, complaint_id: int | None, page: int, page_size: int) -> schemas.TargetPage:
    if q is None and complaint_id is None:
        raise Invalid("VALIDATION_ERROR", "Dữ liệu chưa hợp lệ, vui lòng sửa các trường được nêu.",
                      [{"field": "q", "message": "Cần từ khóa hoặc khiếu nại."}])
    c = session.get(Complaint, complaint_id) if complaint_id is not None else None
    if complaint_id is not None and c is None:
        raise NotFound("COMPLAINT_NOT_FOUND", "Không tìm thấy khiếu nại.")
    where, order = [ProductVersion.review_status != ReviewStatus.DRAFT.value], [ProductVersion.product_name, Product.product_id]
    if c is not None:
        where.append(Product.product_id.in_(_products_of_order(c.shop_order_id)))
        if c.line_id is not None:
            blamed = (select(ProductVersion.product_id).join(OrderLine, OrderLine.version_id == ProductVersion.version_id)
                      .where(OrderLine.line_id == c.line_id))
            order.insert(0, case((Product.product_id == session.scalar(blamed), 0), else_=1))
    if q is not None:
        like = f"%{catalog.like_escape(q)}%"
        where.append(or_(catalog.ci(ProductVersion.product_name).like(like, escape="\\"), ProductVersion.barcode == q,
                         catalog.ci(Seller.shop_name).like(like, escape="\\")))
    found = (select(Product, ProductVersion.product_name, ProductVersion.barcode, Seller.shop_name, _image()).select_from(Product)
             .join(ProductVersion, ProductVersion.version_id == _shown_version()).join(Seller, Seller.seller_id == Product.seller_id).where(*where))
    total = session.scalar(select(func.count()).select_from(found.subquery()))
    rows = session.execute(found.order_by(*order).limit(page_size).offset((page - 1) * page_size)).all()

    ids = [p.product_id for p, *_ in rows]
    batches = list(session.scalars(select(Batch).where(Batch.product_id.in_(ids)).order_by(Batch.expiry_date, Batch.batch_id)))
    on_product, on_batch = _live(session, Measure.product_id, ids), _live(session, Measure.batch_id, [b.batch_id for b in batches])
    of_product = _open_orders(session, ProductVersion.product_id, (ProductVersion, ProductVersion.version_id == OrderLine.version_id), ids)
    of_batch = _open_orders(session, StockReservation.batch_id, (StockReservation, StockReservation.line_id == OrderLine.line_id),
                            [b.batch_id for b in batches], StockReservation.status.in_(_TAKEN))
    received = set(session.scalars(select(StockReservation.batch_id).join(OrderLine, OrderLine.line_id == StockReservation.line_id).where(
        OrderLine.shop_order_id == c.shop_order_id, StockReservation.status.in_(_TAKEN)))) if c is not None else set()
    decides = has_permission(session, staff_id, "MEASURE_DECIDE")
    hide_now = decides and has_permission(session, staff_id, service.ESCALATED_PERMISSION)
    lock_now = hide_now or (decides and c is not None and service.is_confirmed(c))  # every product listed is in the case's order
    return schemas.TargetPage(total=total, page=page, page_size=page_size, items=[
        schemas.TargetOut(
            product_id=p.product_id, product_name=name, barcode=barcode, seller_id=p.seller_id, shop_name=shop, image_id=image,
            staff_hidden=p.staff_hidden, live_measure_id=on_product.get(p.product_id),
            open_orders=of_product.get(p.product_id, 0), hide_now=hide_now, in_case=c is not None,
            batches=[schemas.TargetBatchOut(batch_id=b.batch_id, batch_code=b.batch_code, expiry_date=b.expiry_date,
                                            quantity_on_hand=b.quantity_on_hand, is_locked=b.is_locked, live_measure_id=on_batch.get(b.batch_id),
                                            open_orders=of_batch.get(b.batch_id, 0), lock_now=lock_now, in_case=b.batch_id in received)
                     for b in batches if b.product_id == p.product_id]) for p, name, barcode, shop, image in rows])


def submit(session: Session, staff_id: int, body: schemas.ProposeIn) -> schemas.MeasureDetailOut:
    """Propose, and decide at once as far as this person may: the two existing steps in one transaction."""
    c = session.get(Complaint, body.complaint_id) if body.complaint_id is not None else None
    batch = session.get(Batch, body.batch_id) if body.batch_id is not None else None
    product = session.get(Product, batch.product_id if batch else body.product_id) if batch or body.product_id is not None else None
    if c is not None and product is not None and not _in_order(session, c.shop_order_id, product.product_id):
        raise Conflict("CASE_PRODUCT_MISMATCH", "Sản phẩm này không có trong đơn hàng của khiếu nại.")
    m = service.propose(session, staff_id, body)
    if has_permission(session, staff_id, "MEASURE_DECIDE"):
        service.apply(session, staff_id, m.measure_id)
    return detail(session, staff_id, m.measure_id)


# --- the list ---------------------------------------------------------------------------------------------------

def _rows(session: Session, stmt_of) -> list[dict]:
    proposer, decider = aliased(Staff), aliased(Staff)
    stmt = (select(Measure, Product.product_id, ProductVersion.product_name, Product.seller_id, Seller.shop_name, Batch.batch_code, _image(),
                   Complaint.tracking_code, proposer.full_name, decider.full_name).select_from(Measure)
            .outerjoin(Batch, Batch.batch_id == Measure.batch_id)
            .join(Product, Product.product_id == func.coalesce(Measure.product_id, Batch.product_id))
            .join(ProductVersion, ProductVersion.version_id == _shown_version()).join(Seller, Seller.seller_id == Product.seller_id)
            .outerjoin(Complaint, Complaint.complaint_id == Measure.complaint_id)
            .join(proposer, proposer.staff_id == Measure.proposed_by).outerjoin(decider, decider.staff_id == Measure.decided_by))
    return [dict(measure_id=m.measure_id, action=m.action, status=m.status, product_id=product_id, product_name=name, seller_id=seller_id,
                 shop_name=shop, batch_id=m.batch_id, batch_code=code, image_id=image, complaint_id=m.complaint_id, tracking_code=tracking,
                 reason=m.reason, proposed_by_name=by, proposed_at=m.proposed_at, decided_by_name=decided, decided_at=m.decided_at,
                 lifted_at=m.lifted_at)
            for m, product_id, name, seller_id, shop, code, image, tracking, by, decided in session.execute(stmt_of(stmt))]


def board(session: Session, tab: str, page: int, page_size: int) -> schemas.BoardPage:
    """Waiting: the oldest first. The other tabs: the newest first."""
    per_status = dict(session.execute(select(Measure.status, func.count()).group_by(Measure.status)).all())
    counts = {name: sum(per_status.get(s, 0) for s in statuses) for name, statuses in TABS.items()}
    order = Measure.measure_id if tab == "pending" else func.coalesce(Measure.lifted_at, Measure.decided_at).desc()
    items = _rows(session, lambda s: s.where(Measure.status.in_(TABS[tab])).order_by(order, Measure.measure_id.desc())
                  .limit(page_size).offset((page - 1) * page_size))
    return schemas.BoardPage(items=[schemas.BoardItemOut(**i) for i in items], total=counts[tab], page=page, page_size=page_size,
                             counts=schemas.BoardCounts(**counts))


def waiting_complaints(session: Session, page: int, page_size: int) -> schemas.WaitingComplaintPage:
    """Found right, and no measure yet: the oldest conclusion first."""
    where = service.waiting_complaints()
    rows = session.execute(select(Complaint, Seller.shop_name).join(ShopOrder, ShopOrder.shop_order_id == Complaint.shop_order_id)
                           .join(Seller, Seller.seller_id == ShopOrder.seller_id).where(where)
                           .order_by(Complaint.resolved_at, Complaint.complaint_id).limit(page_size).offset((page - 1) * page_size)).all()
    names = complaints.product_names(session, [(c.shop_order_id, c.line_id) for c, _ in rows])
    return schemas.WaitingComplaintPage(
        total=session.scalar(select(func.count()).select_from(Complaint).where(where)), page=page, page_size=page_size,
        items=[schemas.WaitingComplaintOut(complaint_id=c.complaint_id, tracking_code=c.tracking_code, issue_type=c.issue_type,
                                           product_names=products, shop_name=shop, resolution=c.resolution, resolved_at=c.resolved_at)
               for (c, shop), products in zip(rows, names, strict=True)])


# --- one measure --------------------------------------------------------------------------------------------------

def _case_of(session: Session, m: Measure) -> Complaint | None:
    """The case behind a measure, only when the product is in its order: an unrelated case must not open its files here."""
    c = session.get(Complaint, m.complaint_id) if m.complaint_id is not None else None
    return c if c is not None and _in_order(session, c.shop_order_id, service.product_of(session, m).product_id) else None


def _case_out(session: Session, c: Complaint, staff_id: int) -> schemas.MeasureCaseOut:
    try:
        complaints.require_case_reader(session, staff_id, c.complaint_id)
        can_open = True
    except Forbidden:
        can_open = False
    files = session.scalars(select(ComplaintEvidence).where(ComplaintEvidence.complaint_id == c.complaint_id).order_by(ComplaintEvidence.evidence_id))
    return schemas.MeasureCaseOut(
        complaint_id=c.complaint_id, tracking_code=c.tracking_code, issue_type=c.issue_type, status=c.status, verification=c.verification,
        description=c.description, resolution=c.resolution, seller_explanation=c.seller_explanation,
        seller_agrees=complaints.seller_agrees(session, c.complaint_id), can_open=can_open,
        evidence=[schemas.MeasureEvidenceOut(evidence_id=e.evidence_id, submitted_by=e.submitted_by, uploaded_at=e.uploaded_at) for e in files])


def _orders(session: Session, m: Measure) -> dict:
    """Every order with the product (or from the batch) that was not cancelled or refused; the counts are over all of them."""
    if m.action == MeasureAction.HIDE_PRODUCT.value:
        quantity = OrderLine.quantity
        joined = lambda s: s.join(ProductVersion, ProductVersion.version_id == OrderLine.version_id).where(ProductVersion.product_id == m.product_id)  # noqa: E731
    else:
        quantity = StockReservation.quantity
        joined = lambda s: s.join(StockReservation, StockReservation.line_id == OrderLine.line_id).where(  # noqa: E731
            StockReservation.batch_id == m.batch_id, StockReservation.status.in_(_TAKEN))
    of = lambda *cols: joined(select(*cols).select_from(ShopOrder).join(  # noqa: E731
        OrderLine, OrderLine.shop_order_id == ShopOrder.shop_order_id)).where(ShopOrder.status.notin_(_GONE))
    counts = dict(session.execute(of(ShopOrder.status, func.count(ShopOrder.shop_order_id.distinct())).group_by(ShopOrder.status)).all())
    is_open = ShopOrder.status.in_(service.IN_FLIGHT)
    rows = session.execute(of(ShopOrder.shop_order_id, ShopOrder.status, func.sum(quantity), Order.placed_at)
                           .join(Order, Order.order_id == ShopOrder.order_id)
                           .group_by(ShopOrder.shop_order_id, ShopOrder.status, Order.placed_at)
                           .order_by(is_open.desc(), ShopOrder.shop_order_id.desc()).limit(MAX_ORDERS))
    return dict(orders=[schemas.MeasureOrderOut(shop_order_id=i, status=s, quantity=int(n), placed_at=at, open=s in service.IN_FLIGHT)
                        for i, s, n, at in rows],
                open_orders=sum(n for s, n in counts.items() if s in service.IN_FLIGHT),
                delivered_orders=sum(n for s, n in counts.items() if s in _DELIVERED))


def _actions(session: Session, m: Measure, staff_id: int) -> schemas.MeasureActionsOut:
    """The same rules as apply(), reject() and lift(). Support may "apply" a proposal beyond its authority: that passes it on."""
    decides, beyond = has_permission(session, staff_id, "MEASURE_DECIDE"), has_permission(session, staff_id, service.ESCALATED_PERMISSION)
    waiting = decides and (m.status == M.PROPOSED.value or (m.status == M.ESCALATED.value and beyond))
    return schemas.MeasureActionsOut(apply=waiting, reject=waiting, lift=decides and m.status == M.APPLIED.value and (
        beyond or m.action == MeasureAction.LOCK_BATCH.value))


def _get(session: Session, measure_id: int) -> Measure:
    m = session.get(Measure, measure_id)
    if m is None:
        raise service.not_found()
    return m


def detail(session: Session, staff_id: int, measure_id: int) -> schemas.MeasureDetailOut:
    m = _get(session, measure_id)
    [item] = _rows(session, lambda s: s.where(Measure.measure_id == measure_id))
    said = {action: (reason, name) for action, reason, name in session.execute(
        select(AuditLog.action, AuditLog.reason, Staff.full_name).outerjoin(Staff, Staff.staff_id == AuditLog.staff_id)
        .where(AuditLog.entity_name == "MEASURE", AuditLog.entity_id == str(measure_id), AuditLog.action.in_(("REJECT", "LIFT"))))}
    c = _case_of(session, m)
    lift_reason, lifted_by = said.get("LIFT", (None, None))
    return schemas.MeasureDetailOut(
        **item, decision_reason=said.get("REJECT", (None, None))[0], lift_reason=lift_reason, lifted_by_name=lifted_by,
        case=_case_out(session, c, staff_id) if c else None, **_orders(session, m), actions=_actions(session, m, staff_id))


def photo_path(session: Session, measure_id: int):
    """The photo of the product of this measure, also while it is hidden: who decides must see what it is about.
    From the newest version that was approved, which buyers saw: a version still in review is not for these readers."""
    product = service.product_of(session, _get(session, measure_id))
    approved = exists().where(VersionDecision.version_id == ProductVersion.version_id, VersionDecision.decision_type == VersionDecisionType.APPROVE.value)
    image_id = session.scalar(select(_photo()).select_from(ProductVersion).where(ProductVersion.product_id == product.product_id, approved)
                              .order_by(ProductVersion.version_no.desc()).limit(1))
    if image_id is None:
        raise NotFound("IMAGE_NOT_FOUND", "Không tìm thấy ảnh nhãn.")
    return storage.resolve(session.get(VersionImage, image_id).file_url)


def evidence_path(session: Session, staff_id: int, measure_id: int, evidence_id: int):
    """A file of the case shown with this measure, for whoever decides it (UC16); every opening is written down."""
    c, e = _case_of(session, _get(session, measure_id)), session.get(ComplaintEvidence, evidence_id)
    if c is None or e is None or e.complaint_id != c.complaint_id:
        raise NotFound("EVIDENCE_NOT_FOUND", "Không tìm thấy tệp bằng chứng.")
    record(session, Actor.staff(staff_id), "COMPLAINT_EVIDENCE", evidence_id, "DOWNLOAD_FILE", new={"complaint_id": c.complaint_id})
    return storage.resolve(e.file_url)
