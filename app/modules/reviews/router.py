"""UC14 endpoints: the buyer reviews a line; the product's reviews are public."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.core.errors import AUTH_BUYER, VALIDATION, error_responses
from app.models import Buyer
from app.modules.auth.deps import current_buyer
from app.modules.reviews import schemas, service

buyer_router = APIRouter(prefix="/buyers/me", tags=["reviews (UC14) buyer"])
public_router = APIRouter(tags=["reviews (UC14) public"])
_S = Depends(get_session, scope="function")


@buyer_router.post("/order-lines/{line_id}/review", status_code=201, response_model=schemas.ReviewOut,
                   responses=error_responses(*AUTH_BUYER, "ORDER_LINE_NOT_FOUND", "SHOP_ORDER_NOT_COMPLETED", "REVIEW_EXISTS",
                                             VALIDATION))
def create_review(line_id: int, body: schemas.ReviewIn, buyer: Buyer = Depends(current_buyer), session: Session = _S):
    """Đánh giá sản phẩm của một dòng hàng thuộc đơn đã COMPLETED (mỗi dòng một đánh giá)."""
    return service.create(session, buyer.buyer_id, line_id, body)


@public_router.get("/products/{product_id}/reviews", response_model=schemas.ReviewPage,
                   responses=error_responses("PRODUCT_NOT_FOUND", VALIDATION))
def product_reviews(product_id: int, page: int = Query(1, ge=1), page_size: int = Query(10, ge=1, le=50),
                    session: Session = _S):
    """Đánh giá công khai của sản phẩm (tên người mua được che); chỉ tính đánh giá đang hiển thị."""
    return service.public_page(session, product_id, page, page_size)
