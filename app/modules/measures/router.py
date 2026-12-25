"""UC16 endpoints: propose, decide and lift measures (staff) and the shop's read-only view."""

from typing import Literal

from fastapi import APIRouter, Depends, Query, Response
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.core.errors import AUTH_SELLER, AUTH_STAFF, VALIDATION, Forbidden, error_responses
from app.models import Seller, Staff
from app.modules.auth.deps import current_seller, current_staff
from app.modules.measures import desk, schemas, service
from app.shared.permissions import has_permission, require_permission
from app.shared.types import text

staff_router = APIRouter(prefix="/staff", tags=["problem products (UC16) support"])
seller_router = APIRouter(prefix="/sellers/me", tags=["problem products (UC16) seller"])
_S = Depends(get_session, scope="function")
_STATUS = Query(None, pattern="^(PROPOSED|ESCALATED|APPLIED|REJECTED|LIFTED)$")
_PAGE, _PAGE_SIZE = Query(1, ge=1), Query(20, ge=1, le=50)
_DECIDE = ("PERMISSION_DENIED", "MEASURE_NOT_FOUND", "MEASURE_STATUS_CONFLICT")


def proposer(staff: Staff = Depends(current_staff), session: Session = _S) -> Staff:
    require_permission(session, staff.staff_id, "MEASURE_PROPOSE")
    return staff


def decider(staff: Staff = Depends(current_staff), session: Session = _S) -> Staff:
    require_permission(session, staff.staff_id, "MEASURE_DECIDE")
    return staff


def reader(staff: Staff = Depends(current_staff), session: Session = _S) -> Staff:
    if not (has_permission(session, staff.staff_id, "MEASURE_PROPOSE") or has_permission(session, staff.staff_id, "MEASURE_DECIDE")):
        raise Forbidden("PERMISSION_DENIED", "Bạn không có quyền thực hiện thao tác này.", {"permission": "MEASURE_PROPOSE"})
    return staff


@staff_router.post("/measures", status_code=201, response_model=schemas.MeasureOut,
                   responses=error_responses(*AUTH_STAFF, "PERMISSION_DENIED", "PRODUCT_NOT_FOUND", "BATCH_NOT_FOUND",
                                             "COMPLAINT_NOT_FOUND", "MEASURE_EXISTS", VALIDATION))
def propose(body: schemas.ProposeIn, staff: Staff = Depends(proposer), session: Session = _S):
    """Đề xuất ẩn sản phẩm (HIDE_PRODUCT) hoặc khóa lô (LOCK_BATCH), kèm khiếu nại làm căn cứ nếu có."""
    return service.propose(session, staff.staff_id, body)


@staff_router.get("/measures", response_model=list[schemas.MeasureOut],
                  responses=error_responses(*AUTH_STAFF, "PERMISSION_DENIED", VALIDATION))
def queue(status: str | None = _STATUS, staff: Staff = Depends(reader), session: Session = _S):
    return service.list_all(session, status)


@staff_router.get("/measures/targets", response_model=schemas.TargetPage,
                  responses=error_responses(*AUTH_STAFF, "PERMISSION_DENIED", "COMPLAINT_NOT_FOUND", VALIDATION))
def targets(q: text(100, 2) | None = Query(None, description="Tên sản phẩm, mã vạch hoặc tên cửa hàng"),
            complaint_id: int | None = Query(None, description="Các sản phẩm trong đơn của khiếu nại này; cần q hoặc complaint_id"),
            page: int = _PAGE, page_size: int = _PAGE_SIZE, staff: Staff = Depends(proposer), session: Session = _S):
    """Chọn sản phẩm hoặc lô để đề xuất biện pháp, và cho biết bước của người đang xem có hiệu lực ngay không."""
    return desk.targets(session, staff.staff_id, q, complaint_id, page, page_size)


@staff_router.get("/measures/board", response_model=schemas.BoardPage,
                  responses=error_responses(*AUTH_STAFF, "PERMISSION_DENIED", VALIDATION))
def board(tab: Literal["pending", "active", "ended"], page: int = _PAGE, page_size: int = _PAGE_SIZE,
          staff: Staff = Depends(reader), session: Session = _S):
    """Danh sách biện pháp: chờ quyết định, đang áp dụng, đã kết thúc."""
    return desk.board(session, tab, page, page_size)


@staff_router.get("/measures/waiting-complaints", response_model=schemas.WaitingComplaintPage,
                  responses=error_responses(*AUTH_STAFF, "PERMISSION_DENIED", VALIDATION))
def waiting_complaints(page: int = _PAGE, page_size: int = _PAGE_SIZE, staff: Staff = Depends(proposer), session: Session = _S):
    """Khiếu nại đã kết luận là đúng mà chưa ai đề xuất biện pháp hoặc ghi là không cần; kết luận cũ nhất trước."""
    return desk.waiting_complaints(session, page, page_size)


@staff_router.post("/complaints/{complaint_id}/no-measure", status_code=204,
                   responses=error_responses(*AUTH_STAFF, "PERMISSION_DENIED", "COMPLAINT_NOT_FOUND", "COMPLAINT_NOT_WAITING", VALIDATION))
def no_measure(complaint_id: int, body: schemas.ReasonIn, staff: Staff = Depends(proposer), session: Session = _S):
    """Ghi rằng khiếu nại đúng này không cần biện pháp với sản phẩm. Khiếu nại giữ nguyên; sau này vẫn đề xuất được."""
    service.no_measure(session, staff.staff_id, complaint_id, body.reason)
    return Response(status_code=204)


@staff_router.post("/measures/submit", status_code=201, response_model=schemas.MeasureDetailOut,
                   responses=error_responses(*AUTH_STAFF, "PERMISSION_DENIED", "PRODUCT_NOT_FOUND", "BATCH_NOT_FOUND",
                                             "COMPLAINT_NOT_FOUND", "CASE_PRODUCT_MISMATCH", "MEASURE_EXISTS", VALIDATION))
def submit(body: schemas.ProposeIn, staff: Staff = Depends(proposer), session: Session = _S):
    """Đề xuất và, nếu người gửi có quyền quyết định, áp dụng hoặc chuyển lên quản trị viên trong cùng một lần."""
    return desk.submit(session, staff.staff_id, body)


@staff_router.get("/measures/{measure_id}/detail", response_model=schemas.MeasureDetailOut,
                  responses=error_responses(*AUTH_STAFF, "PERMISSION_DENIED", "MEASURE_NOT_FOUND", VALIDATION))
def full_detail(measure_id: int, staff: Staff = Depends(reader), session: Session = _S):
    """Một biện pháp kèm khiếu nại làm căn cứ và các đơn liên quan, không nêu tên người mua."""
    return desk.detail(session, staff.staff_id, measure_id)


@staff_router.get("/measures/{measure_id}/photo", response_class=FileResponse,
                  responses={200: {"description": "Ảnh sản phẩm; Content-Type đúng loại ảnh đã tải."},
                             **error_responses(*AUTH_STAFF, "PERMISSION_DENIED", "MEASURE_NOT_FOUND", "IMAGE_NOT_FOUND",
                                               "FILE_NOT_FOUND", VALIDATION)})
def photo(measure_id: int, staff: Staff = Depends(reader), session: Session = _S):
    """Ảnh của đúng sản phẩm trong biện pháp này, kể cả khi sản phẩm đang bị ẩn."""
    path, media_type = desk.photo_path(session, measure_id)
    return FileResponse(path, media_type=media_type, filename=f"measure-{measure_id}{path.suffix}", content_disposition_type="inline",
                        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@staff_router.get("/measures/{measure_id}/evidence/{evidence_id}/file", response_class=FileResponse,
                  responses={200: {"description": "Nội dung tệp; Content-Type đúng loại tệp đã nộp."},
                             **error_responses(*AUTH_STAFF, "PERMISSION_DENIED", "MEASURE_NOT_FOUND", "EVIDENCE_NOT_FOUND",
                                               "FILE_NOT_FOUND", VALIDATION)})
def evidence_file(measure_id: int, evidence_id: int, staff: Staff = Depends(reader), session: Session = _S):
    """Bằng chứng của khiếu nại làm căn cứ cho biện pháp này. Mỗi lần mở đều được ghi nhật ký."""
    path, media_type = desk.evidence_path(session, staff.staff_id, measure_id, evidence_id)
    return FileResponse(path, media_type=media_type, filename=f"evidence-{evidence_id}{path.suffix}", content_disposition_type="inline",
                        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@staff_router.get("/measures/{measure_id}", response_model=schemas.MeasureOut,
                  responses=error_responses(*AUTH_STAFF, "PERMISSION_DENIED", "MEASURE_NOT_FOUND", VALIDATION))
def detail(measure_id: int, staff: Staff = Depends(reader), session: Session = _S):
    return service.get(session, measure_id)


@staff_router.get("/measures/{measure_id}/affected-orders", response_model=list[schemas.AffectedOrderOut],
                  responses=error_responses(*AUTH_STAFF, "PERMISSION_DENIED", "MEASURE_NOT_FOUND", VALIDATION))
def affected(measure_id: int, staff: Staff = Depends(reader), session: Session = _S):
    """Đơn shop đang xử lý bị ảnh hưởng. Biện pháp không tự hủy đơn hay chặn đơn đã giữ hàng (open-issues #73)."""
    return service.affected_orders(session, measure_id)


@staff_router.post("/measures/{measure_id}/apply", response_model=schemas.MeasureOut,
                   responses=error_responses(*AUTH_STAFF, *_DECIDE, VALIDATION))
def apply(measure_id: int, staff: Staff = Depends(decider), session: Session = _S):
    """Áp dụng. LOCK_BATCH có khiếu nại CONFIRMED về đúng sản phẩm thì nhân viên hỗ trợ áp dụng được; mọi trường hợp khác
    (kể cả HIDE_PRODUCT) chuyển ESCALATED (trả 200) cho quản trị viên."""
    return service.apply(session, staff.staff_id, measure_id)


@staff_router.post("/measures/{measure_id}/reject", response_model=schemas.MeasureOut,
                   responses=error_responses(*AUTH_STAFF, *_DECIDE, VALIDATION))
def reject(measure_id: int, body: schemas.ReasonIn, staff: Staff = Depends(decider), session: Session = _S):
    return service.reject(session, staff.staff_id, measure_id, body.reason)


@staff_router.post("/measures/{measure_id}/lift", response_model=schemas.MeasureOut,
                   responses=error_responses(*AUTH_STAFF, *_DECIDE, VALIDATION))
def lift(measure_id: int, body: schemas.ReasonIn, staff: Staff = Depends(decider), session: Session = _S):
    """Gỡ biện pháp đã áp dụng. Chỉ quản trị viên gỡ được HIDE_PRODUCT."""
    return service.lift(session, staff.staff_id, measure_id, body.reason)


@seller_router.get("/measures", response_model=list[schemas.MeasureOut], responses=error_responses(*AUTH_SELLER))
def my_measures(seller: Seller = Depends(current_seller), session: Session = _S):
    """Các biện pháp trên sản phẩm và lô của shop (chỉ xem)."""
    return service.for_seller(session, seller.seller_id)
