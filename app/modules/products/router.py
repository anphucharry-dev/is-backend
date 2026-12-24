"""UC02 (product versions and review), UC03 (search, public product page) and UC04 (price and batches) endpoints."""

from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import FileResponse, Response
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.core.errors import AUTH_SELLER, AUTH_STAFF, VALIDATION, NotFound, Unauthorized, error_responses
from app.core.security import AccountKind
from app.models import Product, ProductVersion, Seller, Staff, VersionImage
from app.modules.auth.deps import current_seller, current_staff, optional_account_of
from app.modules.products import catalog, review, schemas, service
from app.modules.sellers.router import _parse
from app.modules.sellers.schemas import DocumentOut
from app.shared import storage
from app.shared.audit import Actor
from app.shared.permissions import require_permission
from app.shared.storage import read_uploads

seller_router = APIRouter(prefix="/sellers/me", tags=["products (UC02, UC04) seller"])
staff_router = APIRouter(prefix="/staff", tags=["products (UC02) moderator"])
public_router = APIRouter(tags=["products (UC02) shared"])
catalog_router = APIRouter(tags=["catalog (UC03) public"])

_S = Depends(get_session, scope="function")
_WRITE = (*AUTH_SELLER, "SELLER_SUSPENDED")
_DRAFT = (*_WRITE, "VERSION_NOT_FOUND", "VERSION_NOT_DRAFT")
_REVIEW = (*AUTH_STAFF, "PERMISSION_DENIED")


# --- shared -----------------------------------------------------------------------------------

@public_router.get("/avoid-items", response_model=list[schemas.AvoidItemOut])
def avoid_items(session: Session = _S):
    """Nguyên liệu cần tránh đang dùng (công khai): nhà bán khai báo theo danh sách này (UC02),
    người mua lọc theo nó (UC03)."""
    return service.list_avoid_items(session)


_IMAGE_CONTENT = {"content": {t: {"schema": {"type": "string", "format": "binary"}} for t in storage.IMAGE_TYPES},
                  "description": "Ảnh nhãn; Content-Type đúng loại ảnh đã tải."}


@public_router.get("/product-images/{image_id}/file", response_class=Response,
                   responses={200: _IMAGE_CONTENT, **error_responses(
                       "NOT_AUTHENTICATED", "INVALID_TOKEN", "WRONG_ACCOUNT_KIND", "ACCOUNT_INACTIVE", "PERMISSION_DENIED",
                       "IMAGE_NOT_FOUND", "FILE_NOT_FOUND", VALIDATION)})
def image_file(image_id: int,
               account: tuple[AccountKind, Seller | Staff] | None = Depends(optional_account_of(AccountKind.SELLER, AccountKind.STAFF)),
               session: Session = _S):
    """Ảnh nhãn. Ảnh của phiên bản đang bán thì ai cũng xem được, không cần đăng nhập (UC03).
    Ảnh khác: nhà bán chủ sản phẩm, hoặc nhân viên có quyền PRODUCT_REVIEW (#30)."""
    image = session.get(VersionImage, image_id)
    public = image is not None and catalog.image_is_public(session, image)
    if not public:
        if account is None:
            raise Unauthorized("NOT_AUTHENTICATED", "Bạn cần đăng nhập.")
        kind, who = account
        if kind is AccountKind.STAFF:
            require_permission(session, who.staff_id, review.PERMISSION)
        owner = None
        if image is not None:
            owner = session.get(Product, session.get(ProductVersion, image.version_id).product_id).seller_id
        if image is None or (kind is AccountKind.SELLER and owner != who.seller_id):
            raise NotFound("IMAGE_NOT_FOUND", "Không tìm thấy ảnh nhãn.")
    path, media_type = storage.resolve(image.file_url)
    cache = "public, max-age=300" if public else "private, no-store"
    return FileResponse(path, media_type=media_type, filename=f"label-{image_id}{path.suffix}", content_disposition_type="inline",
                        headers={"Cache-Control": cache, "X-Content-Type-Options": "nosniff"})


# --- buyer-facing catalog (UC03, public) -------------------------------------------------------

@catalog_router.get("/products/search", response_model=schemas.CatalogPage,
                    responses=error_responses("UNKNOWN_AVOID_ITEM", VALIDATION))
def search_products(q: str | None = Query(None, max_length=100, description="Từ khóa: tên, thương hiệu, nhà sản xuất (không phân biệt hoa thường, dấu)."),
                    barcode: str | None = Query(None, max_length=20, description="Mã vạch, khớp chính xác."),
                    category_id: int | None = None,
                    diet: Literal["VEGAN", "NON_VEGAN"] | None = Query(None, description="VEGAN: thuần chay; NON_VEGAN: chay (gồm cả thuần chay)."),
                    avoid: list[int] = Query([], description="avoid_item_id cần tránh; chỉ sản phẩm khai ABSENT mới qua."),
                    sort: Literal["relevance", "price_asc", "price_desc", "best_selling"] = Query("relevance", description="best_selling: bán nhiều nhất (đơn DELIVERED/COMPLETED), hòa thì mới nhất."),
                    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
                    session: Session = _S):
    """Tìm sản phẩm đang bán được (UC03). Thứ tự luôn kết thúc bằng product_id nên phân trang ổn định."""
    return catalog.search(session, q=q, barcode=barcode, category_id=category_id, diet=diet, avoid=avoid,
                          sort=sort, page=page, page_size=page_size)


@catalog_router.get("/products/{product_id}", response_model=schemas.CatalogDetail,
                    responses=error_responses("PRODUCT_NOT_FOUND", VALIDATION))
def product_page(product_id: int, session: Session = _S):
    """Trang sản phẩm công khai; sản phẩm không mua được trả 404 (UC03)."""
    return catalog.detail(session, product_id)


# --- seller: products and drafts (UC02) -------------------------------------------------------

@seller_router.post("/products", status_code=201, response_model=schemas.ProductDetailOut,
                    responses=error_responses(*_WRITE, "UNKNOWN_CATEGORY", "UNKNOWN_AVOID_ITEM", VALIDATION))
def create_product(body: schemas.ProductCreateIn, seller: Seller = Depends(current_seller), session: Session = _S):
    """Tạo sản phẩm (một quy cách) cùng phiên bản 1 ở trạng thái DRAFT."""
    return service.create_product(session, seller, body)


@seller_router.get("/products", response_model=list[schemas.ProductOut], responses=error_responses(*AUTH_SELLER))
def list_products(seller: Seller = Depends(current_seller), session: Session = _S):
    return service.list_products(session, seller)


@seller_router.get("/products/{product_id}", response_model=schemas.ProductDetailOut,
                   responses=error_responses(*AUTH_SELLER, "PRODUCT_NOT_FOUND", VALIDATION))
def get_product(product_id: int, seller: Seller = Depends(current_seller), session: Session = _S):
    return service.get_product(session, seller, product_id)


@seller_router.patch("/products/{product_id}", response_model=schemas.ProductDetailOut,
                     responses=error_responses(*_WRITE, "PRODUCT_NOT_FOUND", "UNKNOWN_CATEGORY", "CATEGORY_LOCKED_APPROVED",
                                               "CATEGORY_LOCKED_PENDING", "CATEGORY_NOT_GRANTED", VALIDATION))
def update_product(product_id: int, body: schemas.ProductPatchIn, seller: Seller = Depends(current_seller), session: Session = _S):
    """UC04: đổi giá (không cần duyệt lại) và tự ẩn / hiện sản phẩm. Ngành hàng chỉ đổi được trước lần duyệt đầu tiên."""
    return service.update_product(session, seller, product_id, body)


@seller_router.get("/price-guide", response_model=schemas.PriceGuideOut, responses=error_responses(*AUTH_SELLER, VALIDATION))
def price_guide(category_id: int, product_id: int | None = Query(None, description="Sản phẩm đang đặt giá, không tính vào giá thường gặp"),
                seller: Seller = Depends(current_seller), session: Session = _S):
    """Giá thường gặp của ngành hàng và mức giá sẽ bị cảnh báo cao bất thường."""
    return service.price_guide(session, category_id, product_id)


@seller_router.post("/products/{product_id}/versions", status_code=201, response_model=schemas.VersionOut,
                    responses=error_responses(*_WRITE, "PRODUCT_NOT_FOUND", "DRAFT_EXISTS", VALIDATION))
def open_draft(product_id: int, seller: Seller = Depends(current_seller), session: Session = _S):
    """Mở bản nháp mới (version_no + 1) chép từ phiên bản gần nhất, kể cả ảnh, khai báo và giấy tờ."""
    return service.open_draft(session, seller, product_id)


@seller_router.post("/versions/{version_id}/withdraw", status_code=201, response_model=schemas.VersionOut,
                    responses=error_responses(*_WRITE, "VERSION_NOT_FOUND", "VERSION_NOT_WITHDRAWABLE", "DRAFT_EXISTS", VALIDATION))
def withdraw(version_id: int, seller: Seller = Depends(current_seller), session: Session = _S):
    """Rút lại để sửa: phiên bản đang chờ duyệt (PENDING) thành SUPERSEDED, trả về bản nháp mới chép từ nó."""
    return service.withdraw(session, seller, version_id)


@seller_router.get("/versions/{version_id}", response_model=schemas.VersionOut,
                   responses=error_responses(*AUTH_SELLER, "VERSION_NOT_FOUND", VALIDATION))
def get_version(version_id: int, seller: Seller = Depends(current_seller), session: Session = _S):
    return service.get_version(session, seller, version_id)


@seller_router.patch("/versions/{version_id}", response_model=schemas.VersionOut,
                     responses=error_responses(*_DRAFT, "UNKNOWN_AVOID_ITEM", VALIDATION))
def update_draft(version_id: int, body: schemas.VersionPatchIn, seller: Seller = Depends(current_seller), session: Session = _S):
    return service.update_draft(session, seller, version_id, body)


@seller_router.post("/versions/{version_id}/field-checks", response_model=list[schemas.FieldIssueOut],
                    responses=error_responses(*AUTH_SELLER, "VERSION_NOT_FOUND", VALIDATION))
def check_fields(version_id: int, body: schemas.FieldCheckIn, seller: Seller = Depends(current_seller), session: Session = _S):
    """Kiểm tra các giá trị đang gõ, chưa lưu. Không ghi gì vào hệ thống."""
    return service.check_fields(session, seller, version_id, body)


@seller_router.post("/versions/{version_id}/images", status_code=201, response_model=schemas.VersionOut,
                    responses=error_responses(*_DRAFT, "BAD_FILE_TYPE", "BAD_FILE_SIZE", VALIDATION))
def add_image(version_id: int, face: Literal["FRONT", "INGREDIENTS", "BARCODE", "OTHER"] = Form(...),
              file: UploadFile = File(...), seller: Seller = Depends(current_seller), session: Session = _S):
    """Tải một ảnh nhãn (multipart: `face` + `file`). Hệ thống đọc OCR ngay và cập nhật cảnh báo mâu thuẫn."""
    upload = read_uploads([file])[0]
    return service.add_image(session, seller, version_id, face, upload)


@seller_router.delete("/versions/{version_id}/images/{image_id}", response_model=schemas.VersionOut,
                      responses=error_responses(*_DRAFT, "IMAGE_NOT_FOUND", VALIDATION))
def remove_image(version_id: int, image_id: int, seller: Seller = Depends(current_seller), session: Session = _S):
    return service.remove_image(session, seller, version_id, image_id)


@seller_router.post("/product-documents", status_code=201, response_model=DocumentOut,
                    responses=error_responses(*_WRITE, "UNKNOWN_DOCUMENT_TYPE", "WRONG_DOCUMENT_KIND", "EXPIRY_REQUIRED",
                                              "EXPIRY_BEFORE_ISSUE", "BAD_FILE_TYPE", "BAD_FILE_SIZE", VALIDATION))
def upload_product_document(data: str = Form(...), file: UploadFile = File(...), seller: Seller = Depends(current_seller),
                            session: Session = _S):
    """Tải giấy tờ sản phẩm (multipart: `data` JSON + `file`). Một giấy gắn được vào nhiều phiên bản."""
    body = _parse(schemas.ProductDocumentIn, data)
    upload = read_uploads([file])[0]
    return service.upload_product_document(session, seller, body, upload)


@seller_router.put("/versions/{version_id}/documents", response_model=schemas.VersionOut,
                   responses=error_responses(*_DRAFT, "DOCUMENT_NOT_FOUND", "WRONG_DOCUMENT_KIND", VALIDATION))
def link_documents(version_id: int, body: schemas.VersionDocumentsIn, seller: Seller = Depends(current_seller),
                   session: Session = _S):
    """Thay toàn bộ danh sách giấy tờ gắn với bản nháp."""
    return service.link_documents(session, seller, version_id, body)


@seller_router.post("/versions/{version_id}/submit", response_model=schemas.VersionOut,
                    responses=error_responses(*_DRAFT, "SELLER_NOT_ACTIVE", "CATEGORY_NOT_GRANTED", "MISSING_LABEL_PHOTOS",
                                              "MISSING_AVOID_DECLARATIONS", VALIDATION))
def submit(version_id: int, seller: Seller = Depends(current_seller), session: Session = _S):
    """Nộp bản nháp (DRAFT → PENDING). Thiếu giấy tờ bắt buộc vẫn nộp được; `missing_document_types` liệt kê giấy còn thiếu."""
    return service.submit(session, seller, version_id)


# --- seller: batches (UC04) -------------------------------------------------------------------

@seller_router.post("/products/{product_id}/batches", status_code=201, response_model=schemas.BatchOut,
                    responses=error_responses(*_WRITE, "PRODUCT_NOT_FOUND", "BATCH_CODE_TAKEN", VALIDATION))
def create_batch(product_id: int, body: schemas.BatchCreateIn, seller: Seller = Depends(current_seller), session: Session = _S):
    return service.create_batch(session, seller, product_id, body)


@seller_router.patch("/batches/{batch_id}", response_model=schemas.BatchOut,
                     responses=error_responses(*_WRITE, "BATCH_NOT_FOUND", "BATCH_IN_USE", "BATCH_CODE_TAKEN", "QUANTITY_BELOW_RESERVED",
                                               "BATCH_QUANTITY_CHANGED", VALIDATION))
def update_batch(batch_id: int, body: schemas.BatchPatchIn, seller: Seller = Depends(current_seller), session: Session = _S):
    """Sửa số lượng tồn; mã lô và hạn dùng chỉ sửa được khi chưa có giữ hàng hay đơn hàng nào dùng lô này."""
    return service.update_batch(session, seller, batch_id, body)


# --- moderator (UC02, AD01) -------------------------------------------------------------------

@staff_router.get("/product-versions", response_model=list[schemas.ReviewQueueItem],
                  responses=error_responses(*_REVIEW, VALIDATION))
def review_queue(status: Literal["PENDING", "NEED_MORE", "APPROVED", "REJECTED", "SUPERSEDED"] = "PENDING",
                 staff: Staff = Depends(current_staff), session: Session = _S):
    return review.queue(session, Actor.staff(staff.staff_id), status)


@staff_router.get("/product-versions/{version_id}", response_model=schemas.ReviewDetail,
                  responses=error_responses(*_REVIEW, "VERSION_NOT_FOUND", VALIDATION))
def review_detail(version_id: int, staff: Staff = Depends(current_staff), session: Session = _S):
    return review.detail(session, Actor.staff(staff.staff_id), version_id)


@staff_router.post("/product-versions/{version_id}/decision", response_model=schemas.ReviewDetail,
                   responses=error_responses(*_REVIEW, "VERSION_NOT_FOUND", "VERSION_NOT_PENDING", "VERSION_WITHDRAWN", "SELLER_NOT_ACTIVE",
                                             "CATEGORY_NOT_GRANTED", "MISSING_MANDATORY_DOCUMENTS", "VEGAN_ANIMAL_PRESENT",
                                             "UNKNOWN_NOTE_FIELD", VALIDATION))
def review_decide(version_id: int, body: schemas.VersionDecisionIn, staff: Staff = Depends(current_staff), session: Session = _S):
    return review.decide(session, Actor.staff(staff.staff_id), version_id, body)
