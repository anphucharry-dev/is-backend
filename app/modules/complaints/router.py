"""UC09 endpoints: the buyer's complaints, the shop's explanations, the support queue and evidence files."""

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.core.errors import AUTH_BUYER, AUTH_SELLER, AUTH_STAFF, VALIDATION, error_responses
from app.core.security import AccountKind
from app.models import Buyer, Seller, Staff
from app.modules.auth.deps import account_of, current_buyer, current_seller, current_staff
from app.modules.complaints import schemas, service
from app.shared.permissions import has_permission, require_permission
from app.shared.storage import read_uploads

buyer_router = APIRouter(prefix="/buyers/me", tags=["complaints (UC09) buyer"])
seller_router = APIRouter(prefix="/sellers/me", tags=["complaints (UC09) seller"])
staff_router = APIRouter(prefix="/staff", tags=["complaints (UC09) support"])
file_router = APIRouter(tags=["complaints (UC09) files"])
_S = Depends(get_session, scope="function")
_FILES = "Tệp bằng chứng (PDF, JPG, PNG, WEBP; tối đa 5 tệp mỗi lần)."


def _form(model, **fields):
    try:
        return model(**fields)
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from exc


def handler(staff: Staff = Depends(current_staff), session: Session = _S) -> Staff:
    """Support staff: COMPLAINT_HANDLE is checked inside the request's transaction."""
    require_permission(session, staff.staff_id, "COMPLAINT_HANDLE")
    return staff


def reader(staff: Staff = Depends(current_staff), session: Session = _S) -> Staff:
    """Reading: COMPLAINT_HANDLE, or REFUND_APPROVE for the cases that have a refund (service.require_case_reader)."""
    if not has_permission(session, staff.staff_id, "REFUND_APPROVE"):
        require_permission(session, staff.staff_id, "COMPLAINT_HANDLE")
    return staff


# --- buyer -------------------------------------------------------------------------------------------------

@buyer_router.post("/complaints", status_code=201, response_model=schemas.BuyerComplaintOut,
                   responses=error_responses(*AUTH_BUYER, "SHOP_ORDER_NOT_FOUND", "ORDER_LINE_NOT_FOUND", "COMPLAINT_NOT_ALLOWED",
                                             "COMPLAINT_EXISTS", "TOO_MANY_FILES", "BAD_FILE_TYPE", "BAD_FILE_SIZE", VALIDATION))
def submit(shop_order_id: int = Form(...), line_id: int | None = Form(None), issue_type: str = Form(...),
           description: str = Form(...), files: list[UploadFile] | None = File(None, description=_FILES),
           buyer: Buyer = Depends(current_buyer), session: Session = _S):
    """Gửi khiếu nại (multipart). Đơn phải DELIVERED hoặc COMPLETED; NOT_RECEIVED còn gửi được khi đơn đang SHIPPING
    và đã quá ngày hẹn giao. Không kèm tệp (trừ NOT_RECEIVED) thì trạng thái là NEED_EVIDENCE."""
    body = _form(schemas.ComplaintIn, shop_order_id=shop_order_id, line_id=line_id, issue_type=issue_type,
                 description=description)
    return service.submit(session, buyer.buyer_id, body.shop_order_id, body.line_id, body.issue_type, body.description,
                          read_uploads(files))


@buyer_router.get("/complaints", response_model=list[schemas.BuyerComplaintOut], responses=error_responses(*AUTH_BUYER))
def my_complaints(buyer: Buyer = Depends(current_buyer), session: Session = _S):
    return service.list_for_buyer(session, buyer.buyer_id)


@buyer_router.get("/complaints/{complaint_id}", response_model=schemas.BuyerComplaintOut,
                  responses=error_responses(*AUTH_BUYER, "COMPLAINT_NOT_FOUND", VALIDATION))
def my_complaint(complaint_id: int, buyer: Buyer = Depends(current_buyer), session: Session = _S):
    return service.get_for_buyer(session, buyer.buyer_id, complaint_id)


@buyer_router.post("/complaints/{complaint_id}/evidence", response_model=schemas.BuyerComplaintOut,
                   responses=error_responses(*AUTH_BUYER, "COMPLAINT_NOT_FOUND", "COMPLAINT_STATUS_CONFLICT", "TOO_MANY_FILES",
                                             "BAD_FILE_TYPE", "BAD_FILE_SIZE", VALIDATION))
def add_evidence(complaint_id: int, files: list[UploadFile] = File(..., description=_FILES),
                 buyer: Buyer = Depends(current_buyer), session: Session = _S):
    """Bổ sung bằng chứng; khiếu nại đang NEED_EVIDENCE chuyển về OPEN."""
    return service.add_buyer_evidence(session, buyer.buyer_id, complaint_id, read_uploads(files))


@buyer_router.post("/complaints/{complaint_id}/withdraw", response_model=schemas.BuyerComplaintOut,
                   responses=error_responses(*AUTH_BUYER, "COMPLAINT_NOT_FOUND", "COMPLAINT_STATUS_CONFLICT", VALIDATION))
def withdraw(complaint_id: int, buyer: Buyer = Depends(current_buyer), session: Session = _S):
    """Rút khiếu nại chưa kết thúc (→ CLOSED)."""
    return service.withdraw(session, buyer.buyer_id, complaint_id)


# --- seller ------------------------------------------------------------------------------------------------

@seller_router.get("/complaints", response_model=list[schemas.SellerComplaintOut],
                   responses=error_responses(*AUTH_SELLER, VALIDATION))
def shop_complaints(status: schemas.StatusName | None = None, seller: Seller = Depends(current_seller), session: Session = _S):
    """Khiếu nại về đơn của shop (không có thông tin liên hệ của người mua)."""
    return service.list_for_seller(session, seller.seller_id, status)


@seller_router.get("/complaints/{complaint_id}", response_model=schemas.SellerComplaintOut,
                   responses=error_responses(*AUTH_SELLER, "COMPLAINT_NOT_FOUND", VALIDATION))
def shop_complaint(complaint_id: int, seller: Seller = Depends(current_seller), session: Session = _S):
    return service.get_for_seller(session, seller.seller_id, complaint_id)


@seller_router.post("/complaints/{complaint_id}/explanation", response_model=schemas.SellerComplaintOut,
                    responses=error_responses(*AUTH_SELLER, "COMPLAINT_NOT_FOUND", "COMPLAINT_STATUS_CONFLICT",
                                              "COMPLAINT_ALREADY_ANSWERED", "TOO_MANY_FILES", "BAD_FILE_TYPE", "BAD_FILE_SIZE", VALIDATION))
def explain(complaint_id: int, explanation: str = Form(...),
            agrees: bool = Form(..., description="true: đồng ý với khiếu nại, false: không đồng ý"),
            files: list[UploadFile] | None = File(None, description=_FILES),
            seller: Seller = Depends(current_seller), session: Session = _S):
    """Shop trả lời một lần khi khiếu nại OPEN hoặc AWAITING_SELLER (→ OPEN): đồng ý hay không, giải thích, có thể kèm tệp.
    Đồng ý không tự hoàn tiền; nhân viên vẫn là người quyết định."""
    body = _form(schemas.ExplanationIn, explanation=explanation, agrees=agrees)
    return service.explain(session, seller.seller_id, complaint_id, body.explanation, body.agrees, read_uploads(files))


# --- staff -------------------------------------------------------------------------------------------------

_STAFF = (*AUTH_STAFF, "PERMISSION_DENIED")
_ACT = (*_STAFF, "COMPLAINT_NOT_FOUND", "NOT_ASSIGNEE", "COMPLAINT_STATUS_CONFLICT", VALIDATION)


@staff_router.get("/complaints", response_model=list[schemas.StaffQueueItem], responses=error_responses(*_STAFF, VALIDATION))
def queue(status: schemas.StatusName | None = None, assigned: str = Query("ALL", pattern="^(ALL|ME|NONE)$"),
          seller_id: int | None = None, product_id: int | None = None,
          todo: bool = Query(False, description="Chỉ những vụ người gọi xử lý được ngay (cùng số với badge)"),
          staff: Staff = Depends(reader), session: Session = _S):
    """Hàng đợi khiếu nại; lọc theo trạng thái, người phụ trách (ALL/ME/NONE), shop hoặc sản phẩm. Người chỉ có
    REFUND_APPROVE thấy những vụ đã có khoản hoàn."""
    return service.queue(session, staff.staff_id, status, assigned, seller_id, product_id, todo)


@staff_router.get("/complaints/{complaint_id}", response_model=schemas.StaffComplaintOut,
                  responses=error_responses(*_STAFF, "COMPLAINT_NOT_FOUND", VALIDATION))
def detail(complaint_id: int, staff: Staff = Depends(reader), session: Session = _S):
    return service.get_for_staff(session, staff.staff_id, complaint_id)


@staff_router.post("/complaints/{complaint_id}/claim", response_model=schemas.StaffComplaintOut,
                   responses=error_responses(*_STAFF, "COMPLAINT_NOT_FOUND", "COMPLAINT_ASSIGNED", "COMPLAINT_STATUS_CONFLICT",
                                             VALIDATION))
def claim(complaint_id: int, staff: Staff = Depends(handler), session: Session = _S):
    """Nhận xử lý khiếu nại chưa có người phụ trách, hoặc nhận thay khi tài khoản người phụ trách đã ngừng hoạt động (ghi nhật ký). Các thao tác khác chỉ người phụ trách mới làm được."""
    return service.claim(session, staff.staff_id, complaint_id)


@staff_router.post("/complaints/{complaint_id}/request-evidence", response_model=schemas.StaffComplaintOut,
                   responses=error_responses(*_ACT))
def request_evidence(complaint_id: int, body: schemas.NoteIn, staff: Staff = Depends(handler), session: Session = _S):
    """OPEN → NEED_EVIDENCE: yêu cầu người mua bổ sung bằng chứng."""
    return service.request_evidence(session, staff.staff_id, complaint_id, body.note)


@staff_router.post("/complaints/{complaint_id}/ask-seller", response_model=schemas.StaffComplaintOut,
                   responses=error_responses(*_ACT, "COMPLAINT_ALREADY_ANSWERED"))
def ask_seller(complaint_id: int, body: schemas.NoteIn, staff: Staff = Depends(handler), session: Session = _S):
    """OPEN → AWAITING_SELLER: nhờ shop giải trình; không hỏi lại khi shop đã trả lời."""
    return service.ask_seller(session, staff.staff_id, complaint_id, body.note)


@staff_router.post("/complaints/{complaint_id}/escalate", response_model=schemas.StaffComplaintOut,
                   responses=error_responses(*_ACT))
def escalate(complaint_id: int, body: schemas.NoteIn, staff: Staff = Depends(handler), session: Session = _S):
    """OPEN → ESCALATED: vượt thẩm quyền, chờ quyết định của quản trị viên."""
    return service.escalate(session, staff.staff_id, complaint_id, body.note)


@staff_router.post("/complaints/{complaint_id}/resume", response_model=schemas.StaffComplaintOut,
                   responses=error_responses(*_ACT))
def resume(complaint_id: int, body: schemas.NoteIn, staff: Staff = Depends(handler), session: Session = _S):
    """NEED_EVIDENCE hoặc AWAITING_SELLER → OPEN khi người mua hoặc shop không phản hồi."""
    return service.resume(session, staff.staff_id, complaint_id, body.note)


@staff_router.post("/complaints/{complaint_id}/resolve", response_model=schemas.StaffComplaintOut,
                   responses=error_responses(*_ACT))
def resolve(complaint_id: int, body: schemas.ResolveIn, staff: Staff = Depends(handler), session: Session = _S):
    """OPEN hoặc ESCALATED → RESOLVED, ghi kết quả xác minh (CONFIRMED / NOT_CONFIRMED) và hướng giải quyết."""
    return service.resolve(session, staff.staff_id, complaint_id, body.verification, body.resolution)


@staff_router.post("/complaints/{complaint_id}/close", response_model=schemas.StaffComplaintOut,
                   responses=error_responses(*_ACT))
def close(complaint_id: int, body: schemas.CloseIn, staff: Staff = Depends(handler), session: Session = _S):
    """Đóng khiếu nại chưa kết thúc (→ CLOSED) kèm lý do."""
    return service.close(session, staff.staff_id, complaint_id, body.reason)


# --- evidence files ----------------------------------------------------------------------------------------

@file_router.get("/complaint-evidence/{evidence_id}/file", response_class=FileResponse,
                 responses={200: {"description": "Nội dung tệp; Content-Type đúng loại tệp đã nộp."},
                            **error_responses(*AUTH_BUYER, "ACCOUNT_INACTIVE", "PERMISSION_DENIED", "EVIDENCE_NOT_FOUND",
                                             "FILE_NOT_FOUND", VALIDATION)})
def evidence_file(evidence_id: int,
                  account: tuple[AccountKind, Buyer | Seller | Staff] = Depends(
                      account_of(AccountKind.BUYER, AccountKind.SELLER, AccountKind.STAFF)),
                  session: Session = _S):
    """Chỉ người mua của khiếu nại, shop của đơn và nhân viên đọc được khiếu nại này tải được."""
    kind, who = account
    if kind is AccountKind.STAFF:
        reader(who, session)
    account_id = {AccountKind.BUYER: lambda: who.buyer_id, AccountKind.SELLER: lambda: who.seller_id,
                  AccountKind.STAFF: lambda: who.staff_id}[kind]()
    path, media_type = service.evidence_path(session, kind.value, account_id, evidence_id)
    return FileResponse(path, media_type=media_type, filename=f"evidence-{evidence_id}{path.suffix}",
                        content_disposition_type="inline",
                        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})
