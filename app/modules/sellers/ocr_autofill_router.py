"""Seller helper endpoint to OCR certificates, product labels, and expiry dates for auto-fill."""

from typing import Literal

from fastapi import APIRouter, Depends, File, Form, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.core.errors import AUTH_SELLER, VALIDATION, Invalid, error_responses
from app.models import AvoidItem, Seller
from app.modules.auth.deps import current_seller
from app.modules.sellers.label_scan import scan_label
from app.modules.sellers.ocr_autofill import extract_autofill
from app.shared import storage
from app.shared.storage import read_uploads

router = APIRouter(tags=["ocr autofill (backend-fix)"])


class OcrAutofillOut(BaseModel):
    doc_kind: Literal["CERTIFICATE", "PRODUCT_LABEL", "EXPIRY_DATE"]
    fields: dict = Field(description="Các trường gợi ý tự điền vào form (chỉ là gợi ý, người dùng cần kiểm tra lại).")
    raw_text: str = Field(description="Văn bản thô OCR đọc được.")
    engine_used: str
    warnings: list[str] = Field(default_factory=list)


@router.post("/ocr/autofill", response_model=OcrAutofillOut,
             responses=error_responses(*AUTH_SELLER, "BAD_FILE_TYPE", "BAD_FILE_SIZE", "BAD_IMAGE", VALIDATION))
def ocr_autofill(
    doc_kind: Literal["CERTIFICATE", "PRODUCT_LABEL", "EXPIRY_DATE"] = Form(
        ..., description="CERTIFICATE (GPKD/ATTP), PRODUCT_LABEL (bao bì sản phẩm), hoặc EXPIRY_DATE (hạn sử dụng)."
    ),
    file: UploadFile = File(..., description="Ảnh chụp rõ nét (JPG, PNG hoặc WEBP)."),
    seller: Seller = Depends(current_seller),
):
    """Chỉ người bán đã đăng nhập (cùng giới hạn kích thước/loại tệp như các ảnh tải lên khác). Quét ảnh giấy chứng nhận / bao bì / hạn sử dụng và trả dữ liệu gợi ý để frontend tự điền form."""
    upload = read_uploads([file])[0]
    storage.require_image(upload)
    return extract_autofill(upload, doc_kind)


MAX_SCAN_PHOTOS = 5


class ScannedValue(BaseModel):
    value: str
    confidence: float = Field(description="0-1, độ tin cậy trung bình của các từ đọc được")


class AvoidSuggestion(BaseModel):
    avoid_item_id: int
    item_name: str
    status: Literal["PRESENT", "MAY_CONTAIN", "ABSENT", "UNKNOWN"]
    evidence: list[str] = Field(description="Từ trên nhãn dẫn tới gợi ý; rỗng khi UNKNOWN")


class LabelScanOut(BaseModel):
    fields: dict[str, ScannedValue] = Field(description="Gợi ý cho các ô của form khai báo sản phẩm, cùng tên trường với phiên bản sản phẩm")
    unread: list[str] = Field(description="Các ô chưa đọc được (không có trên nhãn hoặc đọc không đủ chắc chắn)")
    avoid_items: list[AvoidSuggestion]
    engine_used: str
    notes: list[str]


@router.post("/ocr/label-scan", response_model=LabelScanOut,
             responses=error_responses(*AUTH_SELLER, "BAD_FILE_TYPE", "BAD_FILE_SIZE", "BAD_IMAGE", "TOO_MANY_FILES", VALIDATION))
def label_scan(files: list[UploadFile] = File(..., description="1-5 ảnh của cùng một nhãn: mặt trước, mặt thành phần..."),
               seller: Seller = Depends(current_seller), session: Session = Depends(get_session, scope="function")):
    """Chỉ người bán đã đăng nhập. Đọc ảnh nhãn và gợi ý giá trị cho form khai báo sản phẩm; gộp kết quả của nhiều ảnh.
    Không lưu ảnh, không lưu kết quả. ABSENT chỉ có khi nhãn ghi rõ "không chứa ..."."""
    if len(files) > MAX_SCAN_PHOTOS:
        raise Invalid("TOO_MANY_FILES", f"Chỉ quét tối đa {MAX_SCAN_PHOTOS} ảnh mỗi lần.", {"max_files": MAX_SCAN_PHOTOS})
    uploads = read_uploads(files)
    for upload in uploads:
        storage.require_image(upload)
    items = session.execute(select(AvoidItem.avoid_item_id, AvoidItem.item_name).where(AvoidItem.is_active.is_(True))
                            .order_by(AvoidItem.avoid_item_id)).all()
    return scan_label(uploads, [(i, n) for i, n in items])
