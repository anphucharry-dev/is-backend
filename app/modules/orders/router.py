"""UC12 (cart and per-shop quotes) and UC05 (place an order) endpoints."""

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.core.errors import AUTH_BUYER, AUTH_SELLER, VALIDATION, error_responses
from app.models import Buyer, Seller
from app.modules.auth.deps import current_buyer, current_seller
from app.modules.orders import schemas, service

buyer_router = APIRouter(prefix="/buyers/me", tags=["cart and orders (UC12, UC05) buyer"])
seller_router = APIRouter(prefix="/sellers/me", tags=["orders (UC05) seller"])
_S = Depends(get_session, scope="function")


@buyer_router.get("/cart", response_model=schemas.CartOut, responses=error_responses(*AUTH_BUYER))
def get_cart(buyer: Buyer = Depends(current_buyer), session: Session = _S):
    """Giỏ hàng chia theo shop, kèm cờ dòng đổi giá, hết mua được hoặc thiếu hàng."""
    return service.get_cart(session, buyer.buyer_id)


@buyer_router.put("/cart/items/{product_id}", response_model=schemas.CartOut,
                  responses=error_responses(*AUTH_BUYER, "PRODUCT_NOT_FOUND", "PRODUCT_NOT_PURCHASABLE", "INSUFFICIENT_STOCK",
                                            VALIDATION))
def put_item(product_id: int, body: schemas.CartItemIn, buyer: Buyer = Depends(current_buyer), session: Session = _S):
    """Thêm sản phẩm hoặc đổi số lượng. Chỉ sản phẩm đang mua được, số lượng không vượt phần còn bán."""
    return service.put_item(session, buyer.buyer_id, product_id, body.quantity)


@buyer_router.delete("/cart/items/{product_id}", response_model=schemas.CartOut,
                     responses=error_responses(*AUTH_BUYER, "CART_ITEM_NOT_FOUND", VALIDATION))
def remove_item(product_id: int, buyer: Buyer = Depends(current_buyer), session: Session = _S):
    return service.remove_item(session, buyer.buyer_id, product_id)


@buyer_router.post("/cart/confirm-prices", response_model=schemas.CartOut, responses=error_responses(*AUTH_BUYER))
def confirm_prices(buyer: Buyer = Depends(current_buyer), session: Session = _S):
    """Người mua đồng ý giá hiện tại (sau PRICE_CHANGED). Sau đó cần lấy lại phí giao hàng."""
    return service.confirm_prices(session, buyer.buyer_id)


@buyer_router.post("/quotes", response_model=schemas.QuoteSetOut,
                   responses=error_responses(*AUTH_BUYER, "ADDRESS_NOT_FOUND", "CART_EMPTY", VALIDATION))
def request_quotes(body: schemas.QuoteIn, buyer: Buyer = Depends(current_buyer), session: Session = _S):
    """Lấy phí giao hàng cho từng shop trong giỏ tới địa chỉ đã chọn (hết hạn sau 30 phút)."""
    return service.request_quotes(session, buyer.buyer_id, body.address_id)


@buyer_router.post("/orders", status_code=201, response_model=schemas.OrderOut,
                   responses={200: {"description": "Cùng request_key đã tạo đơn trước đó: trả lại đơn đó",
                                    "model": schemas.OrderOut},
                              **error_responses(*AUTH_BUYER, "ADDRESS_NOT_FOUND", "CART_EMPTY", "CART_HAS_UNAVAILABLE_ITEMS",
                                                "PRICE_CHANGED", "QUOTE_REQUIRED", "INSUFFICIENT_STOCK", "REQUEST_KEY_TAKEN",
                                                VALIDATION)})
def place_order(body: schemas.OrderIn, response: Response, buyer: Buyer = Depends(current_buyer), session: Session = _S):
    """Đặt hàng: mỗi shop một đơn (mã đơn = shop_order_id), giữ hàng ngay trong cùng giao dịch."""
    order, created = service.place_order(session, buyer.buyer_id, body)
    if not created:
        response.status_code = 200
    return order


@buyer_router.get("/orders", response_model=list[schemas.OrderOut], responses=error_responses(*AUTH_BUYER))
def list_orders(buyer: Buyer = Depends(current_buyer), session: Session = _S):
    return service.list_orders(session, buyer.buyer_id)


@buyer_router.get("/orders/{order_id}", response_model=schemas.OrderOut,
                  responses=error_responses(*AUTH_BUYER, "ORDER_NOT_FOUND", VALIDATION))
def get_order(order_id: int, buyer: Buyer = Depends(current_buyer), session: Session = _S):
    return service.get_order(session, buyer.buyer_id, order_id)


@seller_router.get("/orders", response_model=list[schemas.SellerShopOrderOut], responses=error_responses(*AUTH_SELLER))
def seller_orders(seller: Seller = Depends(current_seller), session: Session = _S):
    """Đơn của shop (chỉ xem; nhận hoặc từ chối đơn có ở M5)."""
    return service.seller_orders(session, seller.seller_id)
