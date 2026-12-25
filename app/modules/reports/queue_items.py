"""The oldest cases of a work queue as the start page names them. One query per queue. Buyers are never named."""

from datetime import date, datetime, time, timedelta

from sqlalchemy import Date, case, cast, func, select
from sqlalchemy.orm import Session

from app.models import (
    Batch,
    Complaint,
    Document,
    DocumentType,
    Measure,
    OrderLine,
    PaymentTxn,
    Product,
    ProductVersion,
    Refund,
    Seller,
    SellerApplication,
    SellerDecision,
    ShopOrder,
    VersionDocument,
)
from app.models.enums import MeasureAction, ReviewStatus, SellerDecisionType, TxnType
from app.modules.reports.schemas import TodoItemOut, TodoTargetOut

EXPIRY_WINDOW_DAYS = 30


def _money(amount) -> str:
    return f"{int(amount):,}đ".replace(",", ".")


def _item(id_: int, title: str, detail: str | None, since: datetime, kind: str, target_id: int | None = None,
          status: str | None = None) -> TodoItemOut:
    return TodoItemOut(id=id_, title=title, detail=detail, since=since, status=status, target=TodoTargetOut(kind=kind, id=target_id or id_))


def _applications(where, _today):
    since = SellerApplication.submitted_at
    stmt = select(SellerApplication.application_id, Seller.shop_name, SellerApplication.round_no, since, SellerApplication.status) \
        .join(Seller, Seller.seller_id == SellerApplication.seller_id).where(where).order_by(since, SellerApplication.application_id)
    return stmt, lambda i, shop, round_no, at, status: _item(i, shop, f"Hồ sơ nộp lần {round_no}", at, "application", status=status)


def _papers():
    """Where a paper is read: the newest submitted version it belongs to, else the shop's newest application."""
    version = (select(func.max(ProductVersion.version_id)).join(VersionDocument, VersionDocument.version_id == ProductVersion.version_id)
               .where(VersionDocument.document_id == Document.document_id, ProductVersion.review_status != ReviewStatus.DRAFT.value)
               .correlate(Document).scalar_subquery())
    application = (select(SellerApplication.application_id).where(SellerApplication.seller_id == Document.seller_id)
                   .order_by(SellerApplication.round_no.desc()).limit(1).correlate(Document).scalar_subquery())
    return (select(Document.document_id, DocumentType.type_name, Seller.shop_name, Document.seller_id, version, application, Document.check_status)
            .join(DocumentType, DocumentType.doc_type_id == Document.doc_type_id).join(Seller, Seller.seller_id == Document.seller_id))


def _paper(id_, name, detail, since, seller_id, version_id, application_id, status) -> TodoItemOut:
    kind, target = ("version", version_id) if version_id else ("application", application_id) if application_id else ("seller", seller_id)
    return _item(id_, name, detail, since, kind, target, status)


def _unchecked(where, _today):
    stmt = _papers().add_columns(Document.uploaded_at).where(where).order_by(Document.uploaded_at, Document.document_id)
    return stmt, lambda i, name, shop, seller, version, application, status, at: _paper(
        i, name, shop, at, seller, version, application, status)


def _expiring(where, today: date):
    """The nearest of the two dates decides; the paper joined the queue 30 days before it."""
    never = date(9999, 12, 31)
    near = lambda c: case((c.between(today, today + timedelta(days=EXPIRY_WINDOW_DAYS)), c), else_=never)  # noqa: E731
    due = cast(func.least(near(Document.expiry_date), near(Document.review_due_date)), Date)
    stmt = _papers().add_columns(due, Document.expiry_date).where(where).order_by(due, Document.document_id)

    def make(i, name, shop, seller, version, application, status, on, expiry):
        what = "hết hạn" if on == expiry else "đến hạn xem lại"
        since = datetime.combine(on - timedelta(days=EXPIRY_WINDOW_DAYS), time.min)
        return _paper(i, name, f"{shop} · {what} ngày {on:%d/%m/%Y}", since, seller, version, application, status)
    return stmt, make


def _versions(where, _today):
    since = ProductVersion.submitted_at
    stmt = select(ProductVersion.version_id, ProductVersion.product_name, Seller.shop_name, since, ProductVersion.review_status) \
        .join(Product, Product.product_id == ProductVersion.product_id).join(Seller, Seller.seller_id == Product.seller_id) \
        .where(where).order_by(since, ProductVersion.version_id)
    return stmt, lambda i, name, shop, at, status: _item(i, name, shop, at, "version", status=status)


def _sellers(where, _today):
    suspended = (select(func.max(SellerDecision.decided_at)).where(
        SellerDecision.seller_id == Seller.seller_id, SellerDecision.decision_type == SellerDecisionType.AUTO_SUSPEND.value)
        .correlate(Seller).scalar_subquery())
    since = func.coalesce(suspended, Seller.registered_at)
    stmt = select(Seller.seller_id, Seller.shop_name, since, Seller.selling_status).where(where).order_by(since, Seller.seller_id)
    return stmt, lambda i, shop, at, status: _item(i, shop, "Đã đủ giấy tờ để khôi phục", at, "seller", status=status)


def _complaints(where, _today, since=Complaint.submitted_at):
    stmt = select(Complaint.complaint_id, Complaint.tracking_code, Seller.shop_name, ProductVersion.product_name, since, Complaint.status) \
        .join(ShopOrder, ShopOrder.shop_order_id == Complaint.shop_order_id).join(Seller, Seller.seller_id == ShopOrder.seller_id) \
        .outerjoin(OrderLine, OrderLine.line_id == Complaint.line_id).outerjoin(ProductVersion, ProductVersion.version_id == OrderLine.version_id) \
        .where(where).order_by(since, Complaint.complaint_id)
    return stmt, lambda i, code, shop, product, at, status: _item(
        i, product or f"Cả đơn của {shop}", f"{shop} · {code}" if product else code, at, "complaint", status=status)


def _without_measure(where, today):
    return _complaints(where, today, Complaint.resolved_at)


def _refunds(where, _today):
    since = Refund.opened_at
    stmt = select(Refund.refund_id, Seller.shop_name, Refund.amount, Refund.shop_order_id, since, Refund.status) \
        .join(ShopOrder, ShopOrder.shop_order_id == Refund.shop_order_id).join(Seller, Seller.seller_id == ShopOrder.seller_id) \
        .where(where).order_by(since, Refund.refund_id)
    return stmt, lambda i, shop, amount, so, at, status: _item(i, f"Hoàn {_money(amount)}", f"{shop} · đơn #{so}", at, "refund", status=status)


def latest_name():
    """The newest name of the Product in the statement around it; a draft counts only when there is nothing else."""
    return (select(ProductVersion.product_name).where(ProductVersion.product_id == Product.product_id)
            .order_by(ProductVersion.review_status == ReviewStatus.DRAFT.value, ProductVersion.version_no.desc()).limit(1)
            .correlate(Product).scalar_subquery())


def _measures(where, _today):
    since = Measure.proposed_at
    product_id = func.coalesce(Measure.product_id, Batch.product_id)
    stmt = select(Measure.measure_id, Measure.action, latest_name(), Seller.shop_name, Batch.batch_code, since, Measure.status).select_from(Measure) \
        .outerjoin(Batch, Batch.batch_id == Measure.batch_id).join(Product, Product.product_id == product_id) \
        .join(Seller, Seller.seller_id == Product.seller_id).where(where).order_by(since, Measure.measure_id)

    def make(i, action, product, shop, batch, at, status):
        what = "Ẩn cả sản phẩm" if action == MeasureAction.HIDE_PRODUCT.value else f"Khóa lô {batch}"
        return _item(i, product, f"{what} · {shop}", at, "measure", status=status)
    return stmt, make


def _payments(where, _today):
    since = func.coalesce(PaymentTxn.confirmed_at, PaymentTxn.requested_at)
    stmt = select(PaymentTxn.txn_id, PaymentTxn.txn_type, PaymentTxn.amount, PaymentTxn.order_id, since, PaymentTxn.result_status) \
        .where(where).order_by(since, PaymentTxn.txn_id)
    return stmt, lambda i, kind, amount, order, at, status: _item(
        i, f"{'Thanh toán' if kind == TxnType.CHARGE.value else 'Chuyển tiền hoàn'} {_money(amount)}", f"Đơn hàng #{order}", at, "payment", status=status)


_BUILD = {
    "applications_pending": _applications, "documents_unchecked": _unchecked, "documents_expiring": _expiring,
    "product_versions_pending": _versions, "sellers_temp_suspended": _sellers, "complaints_open": _complaints,
    "complaints_without_measure": _without_measure, "refunds_to_decide": _refunds, "measures_to_decide": _measures, "payments_needs_check": _payments,
}


def oldest(session: Session, queue: str, where, today: date, limit: int) -> list[TodoItemOut]:
    stmt, make = _BUILD[queue](where, today)
    return [make(*row) for row in session.execute(stmt.limit(limit))]
