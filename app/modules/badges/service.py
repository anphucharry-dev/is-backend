"""Numbers on the tabs of the seller and staff areas: only what that person has to act on now. Reads only."""

from datetime import date, timedelta

from pydantic import BaseModel, Field
from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.models import (
    Complaint,
    Document,
    DocumentType,
    Order,
    PaymentTxn,
    Product,
    ProductVersion,
    SellerApplication,
    ShopOrder,
)
from app.models.enums import (
    ApplicationStatus,
    AppliesTo,
    CheckStatus,
    FulfillmentType,
    PaymentMethod,
    ResultStatus,
    ReviewStatus,
    ShopOrderStatus,
    TxnType,
)
from app.modules.complaints.service import ANSWERABLE, needs_action
from app.modules.reports.service import EXPIRY_WINDOW_DAYS
from app.shared.permissions import has_permission


class PaperOut(BaseModel):
    type_name: str
    expiry_date: date
    expired: bool


class SellerBadgesOut(BaseModel):
    orders: int = Field(description="Đơn cần nhận (đơn online: đã thanh toán) hoặc đã nhận mà chưa giao cho đơn vị vận chuyển")
    products: int = Field(description="Sản phẩm có phiên bản mới nhất cần bổ sung hoặc bị từ chối")
    complaints: int = Field(description="Khiếu nại cửa hàng còn trả lời được (OPEN hoặc AWAITING_SELLER, chưa trả lời)")
    overview: int = Field(description="Hồ sơ cần bổ sung (1) + số giấy tờ trong `papers`")
    papers: list[PaperOut] = Field(description="Giấy tờ của cửa hàng đã hết hạn hoặc hết hạn trong 30 ngày, chưa có bản mới hơn")


class StaffBadgesOut(BaseModel):
    """null: the caller does not hold the permission of that tab."""
    applications: int | None = Field(description="Hồ sơ chờ duyệt (SELLER_REVIEW)")
    product_versions: int | None = Field(description="Phiên bản chờ duyệt (PRODUCT_REVIEW)")
    complaints: int | None = Field(description="Khiếu nại người này xử lý được ngay (COMPLAINT_HANDLE) hoặc có khoản hoàn họ quyết định được (REFUND_APPROVE)")


def _count(session: Session, column, *where) -> int:
    return session.scalar(select(func.count(column)).where(*where)) or 0


def _orders(session: Session, seller_id: int) -> int:
    paid = exists().where(PaymentTxn.order_id == Order.order_id, PaymentTxn.txn_type == TxnType.CHARGE.value,
                          PaymentTxn.result_status == ResultStatus.SUCCESS.value)
    to_accept = and_(ShopOrder.status == ShopOrderStatus.PLACED.value, or_(Order.payment_method != PaymentMethod.ONLINE.value, paid))
    # A PICKUP order that is accepted waits for the buyer to come, not for the shop.
    to_ship = and_(ShopOrder.status == ShopOrderStatus.ACCEPTED.value,
                   or_(ShopOrder.fulfillment_type.is_(None), ShopOrder.fulfillment_type != FulfillmentType.PICKUP.value))
    return session.scalar(select(func.count()).select_from(ShopOrder).join(Order, Order.order_id == ShopOrder.order_id)
                          .where(ShopOrder.seller_id == seller_id, or_(to_accept, to_ship))) or 0


def _products(session: Session, seller_id: int) -> int:
    newer = aliased(ProductVersion)
    return session.scalar(
        select(func.count()).select_from(ProductVersion).join(Product, Product.product_id == ProductVersion.product_id)
        .where(Product.seller_id == seller_id, ProductVersion.review_status.in_([ReviewStatus.NEED_MORE.value, ReviewStatus.REJECTED.value]),
               ~exists().where(newer.product_id == ProductVersion.product_id, newer.version_no > ProductVersion.version_no))) or 0


def _complaints(session: Session, seller_id: int) -> int:
    return session.scalar(select(func.count()).select_from(Complaint)
                          .join(ShopOrder, ShopOrder.shop_order_id == Complaint.shop_order_id)
                          .where(ShopOrder.seller_id == seller_id, Complaint.status.in_(ANSWERABLE),
                                 Complaint.seller_explanation.is_(None))) or 0


def _papers(session: Session, seller_id: int, today: date) -> list[PaperOut]:
    """Per paper type the copy that lasts longest counts, checked or still waiting to be checked."""
    in_force = Document.check_status.in_([CheckStatus.VALID.value, CheckStatus.UNCHECKED.value, CheckStatus.EXPIRED.value])
    rows = session.execute(
        select(DocumentType.type_name, func.max(Document.expiry_date)).join(DocumentType, DocumentType.doc_type_id == Document.doc_type_id)
        .where(Document.seller_id == seller_id, DocumentType.applies_to == AppliesTo.SELLER.value, in_force)
        .group_by(DocumentType.doc_type_id, DocumentType.type_name)
        .having(func.sum(Document.expiry_date.is_(None)) == 0, func.max(Document.expiry_date) <= today + timedelta(days=EXPIRY_WINDOW_DAYS))
        .order_by(func.max(Document.expiry_date), DocumentType.doc_type_id))
    return [PaperOut(type_name=name, expiry_date=until, expired=until < today) for name, until in rows]


def _application_needs_more(session: Session, seller_id: int) -> bool:
    return session.scalar(select(SellerApplication.status).where(SellerApplication.seller_id == seller_id)
                          .order_by(SellerApplication.round_no.desc()).limit(1)) == ApplicationStatus.NEED_MORE.value


def for_seller(session: Session, seller_id: int, today: date) -> SellerBadgesOut:
    papers = _papers(session, seller_id, today)
    return SellerBadgesOut(orders=_orders(session, seller_id), products=_products(session, seller_id),
                           complaints=_complaints(session, seller_id),
                           overview=int(_application_needs_more(session, seller_id)) + len(papers), papers=papers)


def for_staff(session: Session, staff_id: int) -> StaffBadgesOut:
    def when(permission: str, column, *where) -> int | None:
        return _count(session, column, *where) if has_permission(session, staff_id, permission) else None
    cases = needs_action(session, staff_id)
    return StaffBadgesOut(
        applications=when("SELLER_REVIEW", SellerApplication.application_id, SellerApplication.status == ApplicationStatus.PENDING.value),
        product_versions=when("PRODUCT_REVIEW", ProductVersion.version_id, ProductVersion.review_status == ReviewStatus.PENDING.value),
        complaints=None if cases is None else _count(session, Complaint.complaint_id, cases))
