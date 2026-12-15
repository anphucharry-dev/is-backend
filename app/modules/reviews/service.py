"""UC14 · Review a purchased product (Decisions 2026-12-15 M6a #57)."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.errors import Conflict, NotFound
from app.models import Buyer, Order, OrderLine, Product, ProductReview, ProductVersion, ShopOrder
from app.models.enums import ShopOrderStatus
from app.modules.orders import lifecycle
from app.modules.reviews import schemas
from app.shared.audit import Actor, record


def create(session: Session, buyer_id: int, line_id: int, data: schemas.ReviewIn) -> schemas.ReviewOut:
    line = session.get(OrderLine, line_id)
    so = session.get(ShopOrder, line.shop_order_id) if line is not None else None
    if line is None or session.get(Order, so.order_id).buyer_id != buyer_id:
        raise NotFound("ORDER_LINE_NOT_FOUND", "Không tìm thấy dòng hàng.")
    # The shop order row is locked first, so two requests for the same line cannot both pass the checks.
    so = lifecycle.lock_shop_order(session, so.shop_order_id)
    if so.status != ShopOrderStatus.COMPLETED.value:
        raise Conflict("SHOP_ORDER_NOT_COMPLETED", "Chỉ đánh giá được sản phẩm của đơn đã hoàn tất.", {"status": so.status})
    if session.scalar(select(ProductReview.review_id).where(ProductReview.line_id == line_id)) is not None:
        raise Conflict("REVIEW_EXISTS", "Dòng hàng này đã được đánh giá.")
    review = ProductReview(line_id=line_id, rating=data.rating, comment=data.comment or None, is_visible=True,
                           created_at=clock.now())
    session.add(review)
    session.flush()
    product_id = session.get(ProductVersion, line.version_id).product_id
    record(session, Actor.buyer(buyer_id), "PRODUCT_REVIEW", review.review_id, "CREATE",
           new={"line_id": line_id, "product_id": product_id, "rating": review.rating})
    return schemas.ReviewOut(review_id=review.review_id, line_id=line_id, product_id=product_id, rating=review.rating,
                             comment=review.comment, created_at=review.created_at)


def _visible_for_product(product_id: int):
    return (select(ProductReview).join(OrderLine, OrderLine.line_id == ProductReview.line_id)
            .join(ProductVersion, ProductVersion.version_id == OrderLine.version_id)
            .where(ProductVersion.product_id == product_id, ProductReview.is_visible.is_(True)))


def summary(session: Session, product_id: int) -> tuple[float | None, int]:
    """(average, count) over the visible reviews of a product."""
    visible = _visible_for_product(product_id).subquery()
    average, count = session.execute(select(func.avg(visible.c.rating), func.count(visible.c.review_id))).one()
    return (round(float(average), 1) if average is not None else None), int(count)


def mask(full_name: str) -> str:
    return (full_name.strip()[:1] or "?") + "***"


def public_page(session: Session, product_id: int, page: int, page_size: int) -> schemas.ReviewPage:
    product = session.get(Product, product_id)
    if product is None or product.seller_hidden or product.staff_hidden:
        raise NotFound("PRODUCT_NOT_FOUND", "Không tìm thấy sản phẩm.")
    average, count = summary(session, product_id)
    visible = _visible_for_product(product_id).subquery()
    rows = session.execute(
        select(visible.c.review_id, visible.c.rating, visible.c.comment, visible.c.created_at, Buyer.full_name)
        .join(OrderLine, OrderLine.line_id == visible.c.line_id)
        .join(ShopOrder, ShopOrder.shop_order_id == OrderLine.shop_order_id)
        .join(Order, Order.order_id == ShopOrder.order_id)
        .join(Buyer, Buyer.buyer_id == Order.buyer_id)
        .order_by(visible.c.created_at.desc(), visible.c.review_id.desc())
        .limit(page_size).offset((page - 1) * page_size)).all()
    return schemas.ReviewPage(
        average=average, count=count, page=page, page_size=page_size,
        items=[schemas.PublicReviewOut(review_id=r, rating=rt, comment=c, reviewer=mask(n), created_at=at)
               for r, rt, c, at, n in rows])
