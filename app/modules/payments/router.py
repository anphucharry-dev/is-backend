"""UC06 endpoints: create a charge (buyer), the gateway callback (public, signed) and the demo result
(DEMO_MODE only)."""

from fastapi import APIRouter, Depends, Header, Request
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.core.errors import AUTH_BUYER, VALIDATION, error_responses
from app.models import Buyer
from app.modules.auth.deps import current_buyer
from app.modules.payments import schemas, service

buyer_router = APIRouter(prefix="/buyers/me", tags=["payments (UC06) buyer"])
gateway_router = APIRouter(prefix="/payments", tags=["payments (UC06) gateway"])
demo_router = APIRouter(prefix="/demo", tags=["demo (DEMO_MODE only)"])
_S = Depends(get_session, scope="function")


@buyer_router.post("/orders/{order_id}/payments", status_code=201, response_model=schemas.PaymentOut,
                   responses=error_responses(*AUTH_BUYER, "ORDER_NOT_FOUND", "NOT_ONLINE_ORDER", "PAYMENT_EXISTS",
                                             "PAYMENT_WINDOW_CLOSED", "NOTHING_TO_PAY", VALIDATION))
def create_charge(order_id: int, buyer: Buyer = Depends(current_buyer), session: Session = _S):
    """Tạo giao dịch CHARGE cho đơn ONLINE (số tiền lấy từ đơn). Chỉ trong 30 phút sau khi đặt; được thử lại
    khi giao dịch trước thất bại."""
    return service.create_charge(session, buyer.buyer_id, order_id)


@gateway_router.post("/gateway/callback", response_model=schemas.PaymentOut,
                     openapi_extra={"requestBody": {"required": True, "content": {"application/json": {
                         "schema": schemas.CallbackIn.model_json_schema()}}}},
                     responses=error_responses("INVALID_SIGNATURE", "PAYMENT_NOT_FOUND", VALIDATION))
async def gateway_callback(request: Request, x_gateway_signature: str | None = Header(None), session: Session = _S):
    """Cổng thanh toán báo kết quả. Header X-Gateway-Signature = HMAC-SHA256(GATEWAY_SECRET, thân request).
    Cùng một câu trả lời gửi lại được ghi một lần."""
    data = service.parse_callback(await request.body(), x_gateway_signature)
    return await run_in_threadpool(service.handle_callback, session, data)  # row locks must not block the event loop


@demo_router.post("/payments/{txn_id}/result", response_model=schemas.PaymentOut,
                  responses=error_responses(*AUTH_BUYER, "PAYMENT_NOT_FOUND", "INVALID_SIGNATURE", VALIDATION))
def demo_payment_result(txn_id: int, body: schemas.DemoResultIn, buyer: Buyer = Depends(current_buyer), session: Session = _S):
    """DEMO: thay cho bước người mua thanh toán xong trên cổng mô phỏng (dữ liệu mô phỏng)."""
    return service.demo_result(session, buyer.buyer_id, txn_id, body.result)
