"""UC06 endpoints: create a charge (buyer), the gateway callback (public, signed) and the demo result
(DEMO_MODE only)."""

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.core.errors import AUTH_BUYER, AUTH_STAFF, VALIDATION, error_responses
from app.models import Buyer, Staff
from app.modules.auth.deps import current_buyer, current_staff
from app.modules.payments import desk, schemas, service
from app.shared.permissions import require_permission

buyer_router = APIRouter(prefix="/buyers/me", tags=["payments (UC06) buyer"])
gateway_router = APIRouter(prefix="/payments", tags=["payments (UC06) gateway"])
staff_router = APIRouter(prefix="/staff", tags=["payment reconciliation (#49) support"])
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


def refund_staff(staff: Staff = Depends(current_staff), session: Session = _S) -> Staff:
    require_permission(session, staff.staff_id, "PAYMENT_RECONCILE")
    return staff


@staff_router.get("/payments", response_model=list[schemas.StaffPaymentOut],
                  responses=error_responses(*AUTH_STAFF, "PERMISSION_DENIED", VALIDATION))
def payments_to_check(result_status: str = Query("NEEDS_CHECK", pattern="^(PENDING|SUCCESS|FAILED|NEEDS_CHECK)$"),
                      staff: Staff = Depends(refund_staff), session: Session = _S):
    """Giao dịch cần đối soát (mặc định NEEDS_CHECK), cả CHARGE và REFUND."""
    return service.list_for_staff(session, result_status)


@staff_router.get("/payments/board", response_model=schemas.PaymentBoard,
                  responses=error_responses(*AUTH_STAFF, "PERMISSION_DENIED", VALIDATION))
def board(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=50), staff: Staff = Depends(refund_staff), session: Session = _S):
    """Giao dịch cần đối soát kèm lý do, và điều sẽ xảy ra với đơn hoặc khoản hoàn khi chốt theo từng cách."""
    return desk.board(session, page, page_size)


@staff_router.post("/payments/{txn_id}/reconcile", response_model=schemas.StaffPaymentOut,
                   responses=error_responses(*AUTH_STAFF, "PERMISSION_DENIED", "PAYMENT_NOT_FOUND", "PAYMENT_NOT_RECONCILABLE",
                                             "DUPLICATE_PAYMENT", VALIDATION))
def reconcile(txn_id: int, body: schemas.ReconcileIn, staff: Staff = Depends(refund_staff), session: Session = _S):
    """Chốt một giao dịch NEEDS_CHECK một lần: CONFIRM_SUCCESS đi đúng đường SUCCESS của callback (hạn 30 phút tính theo
    lúc tiền đến, thanh toán muộn thì hủy đơn và mở hoàn tiền); MARK_FAILED đánh dấu thất bại."""
    return service.reconcile(session, staff.staff_id, txn_id, body.decision, body.note)


@demo_router.post("/refund-transactions/{txn_id}/result", response_model=schemas.PaymentOut,
                  responses=error_responses(*AUTH_STAFF, "PERMISSION_DENIED", "PAYMENT_NOT_FOUND", "INVALID_SIGNATURE", VALIDATION))
def demo_refund_result(txn_id: int, body: schemas.DemoResultIn, staff: Staff = Depends(refund_staff), session: Session = _S):
    """DEMO: cổng mô phỏng trả kết quả chuyển tiền hoàn (cùng đường callback có chữ ký)."""
    return service.demo_refund_result(session, txn_id, body.result)
