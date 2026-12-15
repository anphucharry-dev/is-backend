"""UC17 endpoints: review criteria (permission CRITERIA_MANAGE)."""

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.core.errors import AUTH_STAFF, VALIDATION, error_responses
from app.models import Staff
from app.modules.auth.deps import current_staff
from app.modules.criteria import schemas, service
from app.shared.permissions import require_permission

router = APIRouter(prefix="/staff/criteria", tags=["review criteria (UC17)"])
_S = Depends(get_session, scope="function")
_BASE = (*AUTH_STAFF, "PERMISSION_DENIED")
_REQ = (*_BASE, "UNKNOWN_CATEGORY", "DOCUMENT_TYPE_NOT_FOUND", "DOCUMENT_TYPE_NOT_FOR_PRODUCTS", VALIDATION)


def manager(staff: Staff = Depends(current_staff), session: Session = _S) -> Staff:
    require_permission(session, staff.staff_id, "CRITERIA_MANAGE")
    return staff


@router.get("/document-types", response_model=list[schemas.DocumentTypeOut], responses=error_responses(*_BASE))
def document_types(staff: Staff = Depends(manager), session: Session = _S):
    return service.document_types(session)


@router.post("/document-types", status_code=201, response_model=schemas.DocumentTypeOut,
             responses=error_responses(*_BASE, "DOCUMENT_TYPE_NAME_TAKEN", "DOCUMENT_TYPE_REQUIREMENT_INVALID", VALIDATION))
def create_document_type(body: schemas.DocumentTypeIn, staff: Staff = Depends(manager), session: Session = _S):
    return service.create_document_type(session, staff.staff_id, body)


@router.put("/document-types/{doc_type_id}", response_model=schemas.DocumentTypeOut,
            responses=error_responses(*_BASE, "DOCUMENT_TYPE_NOT_FOUND", "DOCUMENT_TYPE_NAME_TAKEN", "DOCUMENT_TYPE_REQUIREMENT_INVALID",
                                      "STALE_VERSION", VALIDATION))
def edit_document_type(doc_type_id: int, body: schemas.DocumentTypeEdit, staff: Staff = Depends(manager), session: Session = _S):
    """Chỉ áp dụng cho giấy nộp từ nay; giấy đã kiểm tra không bị sửa lại."""
    return service.edit_document_type(session, staff.staff_id, doc_type_id, body)


@router.get("/categories/{category_id}/required-documents", response_model=list[schemas.RequiredDocumentOut],
            responses=error_responses(*_BASE, "UNKNOWN_CATEGORY", VALIDATION))
def required_documents(category_id: int, staff: Staff = Depends(manager), session: Session = _S):
    return service.required_documents(session, category_id)


@router.put("/categories/{category_id}/required-documents/{doc_type_id}", response_model=schemas.RequiredDocumentOut,
            responses=error_responses(*_REQ, "STALE_VERSION"))
def set_required(category_id: int, doc_type_id: int, body: schemas.RequiredDocumentIn, staff: Staff = Depends(manager), session: Session = _S):
    """Đặt giấy tờ yêu cầu cho danh mục (expected_updated_at = null) hoặc đổi is_mandatory (gửi updated_at đã mở)."""
    return service.set_required(session, staff.staff_id, category_id, doc_type_id, body)


@router.post("/categories/{category_id}/required-documents/{doc_type_id}/remove", response_model=None, status_code=200,
             responses=error_responses(*_REQ, "REQUIRED_DOCUMENT_NOT_FOUND", "STALE_VERSION"))
def remove_required(category_id: int, doc_type_id: int, body: schemas.RequiredDocumentRemove, staff: Staff = Depends(manager),
                    session: Session = _S):
    service.remove_required(session, staff.staff_id, category_id, doc_type_id, body)
    return Response(status_code=200)


@router.get("/avoid-items", response_model=list[schemas.AvoidItemAdminOut], responses=error_responses(*_BASE))
def avoid_items(staff: Staff = Depends(manager), session: Session = _S):
    """Gồm cả nguyên liệu đã ngừng dùng."""
    return service.avoid_items(session)


@router.post("/avoid-items", status_code=201, response_model=schemas.AvoidItemAdminOut,
             responses=error_responses(*_BASE, "AVOID_ITEM_NAME_TAKEN", "IMPACT_CONFIRM_REQUIRED", VALIDATION))
def create_avoid_item(body: schemas.AvoidItemCreate, staff: Staff = Depends(manager), session: Session = _S):
    """409 IMPACT_CONFIRM_REQUIRED kèm số sản phẩm đã duyệt sẽ rời bộ lọc; gửi lại confirm_impact=true để tạo."""
    return service.create_avoid_item(session, staff.staff_id, body)


@router.put("/avoid-items/{avoid_item_id}", response_model=schemas.AvoidItemAdminOut,
            responses=error_responses(*_BASE, "AVOID_ITEM_NOT_FOUND", "AVOID_ITEM_NAME_TAKEN", "IMPACT_CONFIRM_REQUIRED", VALIDATION))
def edit_avoid_item(avoid_item_id: int, body: schemas.AvoidItemEdit, staff: Staff = Depends(manager), session: Session = _S):
    """Không có xóa: is_active=false là ngừng dùng. Bật is_animal_product / is_mandatory hoặc dùng lại cần confirm_impact."""
    return service.edit_avoid_item(session, staff.staff_id, avoid_item_id, body)
