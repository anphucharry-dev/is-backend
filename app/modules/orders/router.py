"""UC12 (cart and per-shop quotes) and UC05 (place an order) endpoints."""

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.core.errors import AUTH_BUYER, AUTH_SELLER, VALIDATION, error_responses
from app.models import Buyer, Seller
from app.modules.auth.deps import current_buyer, current_seller
from app.modules.orders import fulfilment, schemas, service

buyer_router = APIRouter(prefix="/buyers/me", tags=["cart and orders (UC12, UC05) buyer"])
seller_router = APIRouter(prefix="/sellers/me", tags=["orders (UC05, UC07) seller"])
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
                   responses=error_responses(*AUTH_BUYER, "ADDRESS_NOT_FOUND", "CART_EMPTY", "SHOP_NOT_IN_CART", VALIDATION))
def request_quotes(body: schemas.QuoteIn, buyer: Buyer = Depends(current_buyer), session: Session = _S):
    """Lấy phí giao hàng cho từng shop trong giỏ tới địa chỉ đã chọn (hết hạn sau 30 phút); mỗi shop giao tận nơi
    hoặc nhận tại cửa hàng theo `shops`."""
    return service.request_quotes(session, buyer.buyer_id, body.address_id, body.fulfillment_type, body.shops)


@buyer_router.post("/orders", status_code=201, response_model=schemas.OrderOut,
                   responses={200: {"description": "Cùng request_key đã tạo đơn trước đó: trả lại đơn đó",
                                    "model": schemas.OrderOut},
                              **error_responses(*AUTH_BUYER, "ADDRESS_NOT_FOUND", "CART_EMPTY", "SHOP_NOT_IN_CART", "CART_HAS_UNAVAILABLE_ITEMS",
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


# --- M5b: UC07 seller side, UC13 cancellation, receipt (Decisions 2026-12-15 M5b) ---------------------

@seller_router.post("/shop-orders/{shop_order_id}/accept", response_model=schemas.SellerShopOrderOut,
                    responses=error_responses(*AUTH_SELLER, "SHOP_ORDER_NOT_FOUND", "SHOP_ORDER_STATUS_CONFLICT",
                                              "PAYMENT_NOT_CONFIRMED", VALIDATION))
def accept_shop_order(shop_order_id: int, seller: Seller = Depends(current_seller), session: Session = _S):
    """Nhận đơn PLACED. Đơn ONLINE chỉ nhận được sau khi thanh toán thành công."""
    return fulfilment.accept(session, seller.seller_id, shop_order_id)


@seller_router.post("/shop-orders/{shop_order_id}/reject", response_model=schemas.SellerShopOrderOut,
                    responses=error_responses(*AUTH_SELLER, "SHOP_ORDER_NOT_FOUND", "SHOP_ORDER_STATUS_CONFLICT", VALIDATION))
def reject_shop_order(shop_order_id: int, body: schemas.ReasonIn, seller: Seller = Depends(current_seller),
                      session: Session = _S):
    """Từ chối đơn PLACED (bắt buộc lý do): nhả hàng đã giữ; đơn đã thanh toán thì mở yêu cầu hoàn tiền."""
    return fulfilment.reject(session, seller.seller_id, shop_order_id, body.reason)


@seller_router.post("/shop-orders/{shop_order_id}/pickup-confirm", response_model=schemas.SellerShopOrderOut,
                    responses=error_responses(*AUTH_SELLER, "SHOP_ORDER_NOT_FOUND", "NOT_PICKUP_ORDER", "SHOP_ORDER_STATUS_CONFLICT",
                                              "PAYMENT_NOT_CONFIRMED", "PICKUP_CODE_INVALID", VALIDATION))
def pickup_confirm(shop_order_id: int, body: schemas.PickupConfirmIn, seller: Seller = Depends(current_seller),
                   session: Session = _S):
    """Đơn nhận tại cửa hàng (PICKUP) đã nhận: nhập mã nhận hàng người mua đưa ra. ACCEPTED → DELIVERED (không qua SHIPPING).
    Đơn COD coi như đã thu tiền tại thời điểm này."""
    return fulfilment.pickup_confirm(session, seller.seller_id, shop_order_id, body.code)


@seller_router.post("/shop-orders/{shop_order_id}/shipments", status_code=201, response_model=schemas.ShipmentOut,
                    responses={200: {"description": "Cùng request_ref đã tạo vận đơn trước đó: trả lại vận đơn đó",
                                     "model": schemas.ShipmentOut},
                               **error_responses(*AUTH_SELLER, "SHOP_ORDER_NOT_FOUND", "SHOP_ORDER_STATUS_CONFLICT",
                                                 "SHIPMENT_EXISTS", "PICKUP_NO_SHIPMENT", "REQUEST_KEY_TAKEN", VALIDATION)})
def request_shipment(shop_order_id: int, body: schemas.ShipmentIn, response: Response,
                     seller: Seller = Depends(current_seller), session: Session = _S):
    """Yêu cầu vận đơn cho đơn đã nhận. Mỗi đơn chỉ một vận đơn còn hiệu lực; gửi thất bại thì yêu cầu lại."""
    shipment, created = fulfilment.request_shipment(session, seller.seller_id, shop_order_id, body.request_ref)
    if not created:
        response.status_code = 200
    return shipment


@seller_router.post("/shipments/{shipment_id}/events", response_model=schemas.ShipmentOut,
                    responses=error_responses(*AUTH_SELLER, "SHIPMENT_NOT_FOUND", "MILESTONE_EXISTS", "INVALID_MILESTONE",
                                              "INVALID_EVENT_TIME", VALIDATION))
def seller_event(shipment_id: int, body: schemas.SellerEventIn, seller: Seller = Depends(current_seller),
                 session: Session = _S):
    """Shop tự ghi mốc đã lấy hàng (nguồn SELLER); đơn chuyển sang SHIPPING."""
    return fulfilment.record_event(session, seller.seller_id, shipment_id, body.milestone, body.event_time, "SELLER")


@buyer_router.post("/shop-orders/{shop_order_id}/cancel", response_model=schemas.ShopOrderOut,
                   responses=error_responses(*AUTH_BUYER, "SHOP_ORDER_NOT_FOUND", "CANCEL_NOT_ALLOWED", VALIDATION))
def cancel_shop_order(shop_order_id: int, body: schemas.ReasonIn, buyer: Buyer = Depends(current_buyer),
                      session: Session = _S):
    """Hủy đơn của một shop: PLACED, hoặc ACCEPTED chưa có vận đơn thì hủy ngay; đã có vận đơn thì chờ đối tác
    (CANCEL_PENDING); từ SHIPPING trở đi không hủy được."""
    return fulfilment.cancel_by_buyer(session, buyer.buyer_id, shop_order_id, body.reason)


@buyer_router.post("/shop-orders/{shop_order_id}/confirm-receipt", response_model=schemas.ShopOrderOut,
                   responses=error_responses(*AUTH_BUYER, "SHOP_ORDER_NOT_FOUND", "SHOP_ORDER_STATUS_CONFLICT", VALIDATION))
def confirm_receipt(shop_order_id: int, buyer: Buyer = Depends(current_buyer), session: Session = _S):
    """Người mua xác nhận đã nhận hàng: DELIVERED → COMPLETED (nếu không, hệ thống tự hoàn tất sau 3 ngày)."""
    return fulfilment.confirm_receipt(session, buyer.buyer_id, shop_order_id)


demo_router = APIRouter(prefix="/demo", tags=["demo (DEMO_MODE only)"])


@demo_router.post("/shipments/{shipment_id}/events", response_model=schemas.ShipmentOut,
                  responses=error_responses(*AUTH_SELLER, "SHIPMENT_NOT_FOUND", "MILESTONE_EXISTS", "INVALID_MILESTONE",
                                            "INVALID_EVENT_TIME", VALIDATION))
def demo_shipment_event(shipment_id: int, body: schemas.DemoEventIn, seller: Seller = Depends(current_seller),
                        session: Session = _S):
    """DEMO: thêm mốc giao hàng thay đối tác (nguồn SIMULATED, dữ liệu mô phỏng)."""
    return fulfilment.record_event(session, seller.seller_id, shipment_id, body.milestone, body.event_time, "SIMULATED")


@demo_router.post("/shipments/{shipment_id}/cancellation", response_model=schemas.ShipmentOut,
                  responses=error_responses(*AUTH_SELLER, "SHIPMENT_NOT_FOUND", "SHOP_ORDER_STATUS_CONFLICT", VALIDATION))
def demo_shipment_cancellation(shipment_id: int, body: schemas.CancellationAnswerIn,
                               seller: Seller = Depends(current_seller), session: Session = _S):
    """DEMO: đối tác đồng ý (CONFIRM) hoặc từ chối (REFUSE) hủy vận đơn (dữ liệu mô phỏng)."""
    return fulfilment.partner_cancellation(session, seller.seller_id, shipment_id, body.answer)
