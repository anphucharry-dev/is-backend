"""Request and response models of UC02 (product versions) and UC04 (price and batches)."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.sellers.schemas import CategoryRef, DocTypeRef, DocumentNeed, DocumentOut
from app.shared import limits
from app.shared.limits import limited
from app.shared.types import ApiDateTime, text

DietTypeIn = Literal["VEGAN", "VEGETARIAN"]
FaceIn = Literal["FRONT", "INGREDIENTS", "BARCODE", "OTHER"]
Price = Annotated[int, Field(gt=0, lt=10**12, description="VND, số nguyên > 0")]
Quantity = Annotated[int, Field(ge=0, le=2_000_000_000)]
Barcode = Annotated[str, Field(pattern=r"^\d{8,14}$", max_length=20)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AvoidStatusIn(_Strict):
    avoid_item_id: int
    status: Literal["PRESENT", "MAY_CONTAIN", "ABSENT", "UNKNOWN"]


def _unique_items(v: list[AvoidStatusIn] | None) -> list[AvoidStatusIn] | None:
    if v is not None:
        ids = [a.avoid_item_id for a in v]
        if len(ids) != len(set(ids)):
            raise ValueError("each avoid_item_id may appear only once")
    return v


class VersionContentIn(_Strict):
    """Label content of a version (UC02 step 1–2). Every field is required when creating."""
    product_name: text(150)
    brand: text(100) | None = None
    manufacturer: text(150)
    origin: text(100)
    barcode: Barcode | None = None
    pack_size: text(50)
    ingredients_text: text(5000)
    warnings_text: text(500) | None = None
    storage_instructions: text(255)
    diet_type: DietTypeIn
    avoid_statuses: list[AvoidStatusIn] = Field(default_factory=list)

    _unique = field_validator("avoid_statuses")(_unique_items)


class VersionPatchIn(_Strict):
    """Change a DRAFT. Fields left out stay as they are. avoid_statuses replaces the status of the
    items it lists and leaves the others."""
    product_name: text(150) | None = None
    brand: text(100) | None = None
    manufacturer: text(150) | None = None
    origin: text(100) | None = None
    barcode: Barcode | None = None
    pack_size: text(50) | None = None
    ingredients_text: text(5000) | None = None
    warnings_text: text(500) | None = None
    storage_instructions: text(255) | None = None
    diet_type: DietTypeIn | None = None
    avoid_statuses: list[AvoidStatusIn] | None = None

    _unique = field_validator("avoid_statuses")(_unique_items)

    @model_validator(mode="after")
    def _required_not_cleared(self):
        cleared = [f for f in REQUIRED_CONTENT if f in self.model_fields_set and getattr(self, f) is None]
        if cleared:
            raise ValueError(f"these fields cannot be empty: {', '.join(cleared)}")
        return self


REQUIRED_CONTENT = ("product_name", "manufacturer", "origin", "pack_size", "ingredients_text", "storage_instructions",
                    "diet_type")


class ProductCreateIn(_Strict):
    category_id: int
    current_price: Price
    version: VersionContentIn


class ProductPatchIn(_Strict):
    current_price: Price | None = None
    seller_hidden: bool | None = None
    category_id: int | None = Field(None, description="Chỉ đổi được khi sản phẩm chưa từng được duyệt và không có phiên bản chờ duyệt")


class VersionDocumentsIn(_Strict):
    document_ids: list[int] = Field(max_length=50)


class ProductDocumentIn(_Strict):
    doc_type_id: int
    document_no: text(50) | None = None
    issuer: text(150)
    issue_date: date
    expiry_date: date | None = None
    review_due_date: date | None = None


class BatchCreateIn(_Strict):
    batch_code: text(50)
    expiry_date: date
    quantity_on_hand: Quantity


class BatchPatchIn(_Strict):
    """batch_code and expiry_date only while no reservation or order line uses the batch."""
    batch_code: text(50) | None = None
    quantity_on_hand: Quantity | None = None
    expiry_date: date | None = None
    expected_quantity: Quantity | None = Field(None, description="Số tồn mà trang đang hiển thị. Khác số tồn hiện tại (có đơn vừa giao) "
                                                                 "thì trả 409 BATCH_QUANTITY_CHANGED thay vì ghi đè")


NOTE_LENGTH, MAX_NOTES = 300, 30  # together at most 54 KB of JSON, inside the 64 KB of AUDIT_LOG.new_value


class FieldNoteIn(_Strict):
    field: str = Field(max_length=40, description="Tên ô (product_name, ...), avoid:<id>, image:<mặt>, doc:<loại giấy>, price hoặc category")
    note: text(NOTE_LENGTH)


class VersionDecisionIn(_Strict):
    decision: Literal["APPROVE", "REQUEST_MORE", "REJECT"]
    reason: limited(limits.STAFF_REASON)
    field_notes: list[FieldNoteIn] = Field(default_factory=list, max_length=MAX_NOTES,
                                           description="Ghi chú ngắn cạnh từng ô, ảnh hoặc giấy tờ; chỉ dùng khi REQUEST_MORE hoặc REJECT")

    @model_validator(mode="after")
    def _notes_fit_the_decision(self):
        if self.field_notes and self.decision == "APPROVE":
            raise ValueError("field_notes only go with REQUEST_MORE or REJECT")
        fields = [n.field for n in self.field_notes]
        if len(fields) != len(set(fields)):
            raise ValueError("each field may have only one note")
        return self


class FieldCheckIn(_Strict):
    """What is in the form now, saved or not. Empty and unfinished values are allowed: finding them is the point."""
    product_name: str = Field("", max_length=1000)
    brand: str | None = Field(None, max_length=1000)
    manufacturer: str = Field("", max_length=1000)
    origin: str = Field("", max_length=1000)
    barcode: str | None = Field(None, max_length=100)
    pack_size: str = Field("", max_length=1000)
    ingredients_text: str = Field("", max_length=10_000)
    warnings_text: str | None = Field(None, max_length=1000)
    storage_instructions: str = Field("", max_length=1000)
    diet_type: str = Field("", max_length=20)
    avoid_statuses: list[AvoidStatusIn] = Field(default_factory=list, max_length=200)


# --- responses -----------------------------------------------------------------------------

class AvoidItemOut(BaseModel):
    avoid_item_id: int
    item_name: str
    is_animal_product: bool
    is_mandatory: bool


class AvoidStatusOut(BaseModel):
    avoid_item_id: int
    item_name: str
    is_animal_product: bool
    status: str
    label_conflict: bool = Field(description="Nhãn có từ khóa của nguyên liệu động vật đang khai ABSENT hoặc UNKNOWN")
    label_reading: Literal["SEEN", "MAY_CONTAIN", "NOT_SEEN", "UNREAD"] = Field(
        description="Nhãn có nhắc nguyên liệu này không; UNREAD: không đọc được bảng thành phần trên ảnh")
    label_words: list[str] = Field(description="Từ đọc được trên nhãn")


class OcrFieldOut(BaseModel):
    field_name: str
    read_value: str | None
    read_status: str
    confidence: Decimal | None
    box_x: int | None
    box_y: int | None
    box_w: int | None
    box_h: int | None


class ImageOut(BaseModel):
    image_id: int
    face: str
    file_url: str
    ocr_text: str | None
    uploaded_at: ApiDateTime
    ocr_fields: list[OcrFieldOut]


class AvoidConflictOut(BaseModel):
    avoid_item_id: int
    item_name: str
    declared: str
    keywords: list[str] = Field(description="Từ khóa động vật OCR đọc được trên nhãn")


class LabelCheckOut(BaseModel):
    """Cảnh báo cho moderator; không tự quyết định gì (Decisions 2026-12-15, #22)."""
    conflict_flag: bool
    avoid_conflicts: list[AvoidConflictOut]
    vegetarian_claims: list[str] = Field(description="Tuyên bố chỉ-chay-thường trên nhãn của sản phẩm khai VEGAN")


class VersionDecisionOut(BaseModel):
    decision_type: str
    reason: str
    decided_at: ApiDateTime


class VersionSummary(BaseModel):
    version_id: int
    version_no: int
    product_name: str
    diet_type: str
    review_status: str
    conflict_flag: bool
    submitted_at: ApiDateTime | None


class FieldIssueOut(BaseModel):
    field: str = Field(description="Tên ô, avoid:<id>, image:<mặt>, doc:<loại giấy>, batch:<id>, price, category hoặc shop")
    label: str
    severity: Literal["ERROR", "NEEDED", "SERIOUS", "WARNING", "INFO"] = Field(
        description="ERROR chặn nộp; NEEDED cần trước khi được duyệt; SERIOUS có tên nguyên liệu không chay, không chặn; WARNING nên xem lại; INFO không đọc được ảnh")
    message: str
    suggestion: str
    suggested_value: str | None = Field(None, description="Giá trị gợi ý; chỉ dùng khi người bán bấm chọn")
    waiting: bool = Field(False, description="Đang chờ kiểm duyệt viên, người bán chưa cần làm gì")


class FieldNoteOut(BaseModel):
    field: str
    label: str
    note: str
    changed: bool = Field(description="Người bán đã đổi ô này sau khi có ghi chú")


class LastReviewOut(BaseModel):
    version_id: int
    version_no: int
    decision_type: Literal["REQUEST_MORE", "REJECT"]
    reason: str
    decided_at: ApiDateTime
    notes: list[FieldNoteOut]


class VersionOut(VersionSummary):
    product_id: int
    brand: str | None
    manufacturer: str
    origin: str
    barcode: str | None
    pack_size: str
    ingredients_text: str
    warnings_text: str | None
    storage_instructions: str
    avoid_statuses: list[AvoidStatusOut]
    images: list[ImageOut]
    documents: list[DocumentOut]
    decisions: list[VersionDecisionOut]
    label_check: LabelCheckOut
    missing_document_types: list[DocTypeRef] = Field(
        description="Giấy bắt buộc của danh mục chưa được gắn (hoặc chỉ có bản không hợp lệ / hết hạn)")
    missing_avoid_items: list[AvoidItemOut] = Field(description="Nguyên liệu bắt buộc chưa khai báo (chặn nộp)")
    field_issues: list[FieldIssueOut] = Field(description="Điều cần sửa hoặc nên xem lại ở từng ô, theo bản đã lưu")
    last_review: LastReviewOut | None = Field(description="Lần gần nhất kiểm duyệt viên yêu cầu bổ sung hoặc từ chối, kèm ghi chú từng ô; "
                                                          "giữ cả khi đã mở bản nháp mới")


class BatchOut(BaseModel):
    batch_id: int
    batch_code: str
    expiry_date: date
    quantity_on_hand: int
    reserved_quantity: int
    available_quantity: int = Field(description="quantity_on_hand − phần đã giữ (RESERVED)")
    sellable_quantity: int = Field(description="Số lượng bán được: available_quantity, hoặc 0 khi lô hết hạn hay bị khóa")
    correction_block: Literal["RESERVED", "ORDERED"] | None = Field(
        description="Vì sao không sửa được mã lô và hạn dùng: RESERVED đang giữ hàng cho đơn, ORDERED đã có trong đơn; null: sửa được")
    is_locked: bool
    is_expired: bool
    is_sellable: bool = Field(description="Chưa khóa, chưa hết hạn và còn hàng")
    updated_at: ApiDateTime


PurchaseBlock = Literal["SELLER_NOT_ACTIVE", "CATEGORY_NOT_GRANTED", "SELLER_HIDDEN", "STAFF_HIDDEN",
                        "LATEST_VERSION_NOT_APPROVED", "NO_SELLABLE_BATCH"]


class ProductOut(BaseModel):
    product_id: int
    category: CategoryRef
    current_price: int
    seller_hidden: bool
    staff_hidden: bool
    created_at: ApiDateTime
    latest_version: VersionSummary
    approved_version_no: int | None
    available_quantity: int = Field(description="Tổng số lượng bán được của các lô bán được")
    thumbnail_image_id: int | None = Field(description="Ảnh nhỏ: ảnh sản phẩm, không có thì mặt trước nhãn; null khi chưa có ảnh")
    is_purchasable: bool
    purchase_blocks: list[PurchaseBlock] = Field(description="Lý do chưa mua được (rỗng khi is_purchasable)")


class ProductDetailOut(ProductOut):
    category_lock: Literal["APPROVED", "PENDING"] | None = Field(
        description="Vì sao không đổi được ngành hàng: APPROVED đã từng được duyệt, PENDING đang chờ duyệt; null: đổi được")
    versions: list[VersionSummary]
    batches: list[BatchOut]


class PriceGuideOut(BaseModel):
    usual_price: int | None = Field(description="Giá trung vị của các sản phẩm khác đã duyệt trong ngành hàng; null khi còn quá ít để so")
    warn_above: int = Field(description="Giá cao hơn mức này bị cảnh báo cao bất thường (không chặn)")


class SellerRef(BaseModel):
    seller_id: int
    shop_name: str
    selling_status: str


class ReviewQueueItem(BaseModel):
    version_id: int
    product_id: int
    version_no: int
    product_name: str
    diet_type: str
    conflict_flag: bool
    review_status: str
    submitted_at: ApiDateTime | None
    seller: SellerRef
    category: CategoryRef
    missing_document_count: int
    non_vegetarian_words: list[str] = Field(description="Từ chỉ nguyên liệu không chay trong thành phần, cảnh báo hoặc nhãn")


class ReviewDetail(VersionOut):
    seller: SellerRef
    category: CategoryRef
    current_price: int
    withdrawn_at: ApiDateTime | None = Field(description="Người bán đã rút lại phiên bản này để sửa vào lúc này")
    approval_blocks: list[str] = Field(description="Mã lỗi APPROVE sẽ trả về nếu duyệt lúc này (rỗng = duyệt được)")
    previous_approved_version_id: int | None
    document_needs: list[DocumentNeed] = Field(description="Giấy bắt buộc còn chặn duyệt, kèm tình trạng")


# --- UC03 catalog (public) -------------------------------------------------------------------------

class ShopRef(BaseModel):
    seller_id: int
    shop_name: str


class CatalogItem(BaseModel):
    product_id: int
    product_name: str
    brand: str | None
    pack_size: str
    diet_type: str
    current_price: int
    category: CategoryRef
    shop: ShopRef
    may_contain: list[str] = Field(description="Nguyên liệu khai MAY_CONTAIN (cảnh báo, không loại khỏi kết quả).")
    front_image_id: int | None
    display_image_id: int | None = Field(None, description="Ảnh hiển thị trên thẻ và trang sản phẩm: ảnh sản phẩm (OTHER) đầu tiên, nếu không có thì ảnh nhãn mặt trước")
    approved_at: ApiDateTime
    sold_count: int = Field(description="Tổng số lượng đã bán: các dòng của đơn shop DELIVERED hoặc COMPLETED")
    is_new: bool = Field(description="Phiên bản đang bán được duyệt trong 14 ngày gần đây")
    is_vegan: bool = Field(description="Đạt điều kiện của bộ lọc diet=VEGAN")


class CatalogPage(BaseModel):
    items: list[CatalogItem]
    total: int
    page: int
    page_size: int


class SimilarItem(BaseModel):
    item: CatalogItem
    similarity: float = Field(description="Độ giống 0-1 (ảnh sản phẩm + loại sản phẩm), đã vượt ngưỡng liên quan")


class ImageSearchOut(BaseModel):
    matched_by: Literal["BARCODE", "TEXT", "VISION"] | None = Field(description="Cách tìm ra sản phẩm đúng (items); null nếu không có")
    message: str | None = Field(description="Chỉ có khi cả items và similar đều rỗng")
    items: list[CatalogItem] = Field(description="Đúng sản phẩm này: khớp mã vạch hoặc chữ trên bao bì")
    total: int
    similar: list[SimilarItem] = Field(default_factory=list, description="Sản phẩm tương tự (tối đa 8, giống nhất trước), "
                                                                       "không gồm sản phẩm đã có trong items")
    detected_text: str | None = Field(None, description="Chữ đọc được từ ảnh (tùy chọn, tương thích ngược).")
    detected_keywords: list[str] = Field(default_factory=list, description="Từ khóa nhận diện được từ bao bì/rau củ (tùy chọn).")
    engine_used: str | None = Field(None, description="Công cụ đã dùng: barcode, clip+tesseract, tesseract, gemini hoặc none.")


class VerifiedDocumentOut(BaseModel):
    type_name: str
    issuer: str
    expiry_date: date | None
    checked_at: ApiDateTime


class PublicAvoidStatus(BaseModel):
    avoid_item_id: int
    item_name: str
    is_animal_product: bool
    status: str


class PublicImage(BaseModel):
    image_id: int
    face: str


class CatalogDetail(CatalogItem):
    manufacturer: str
    origin: str
    barcode: str | None
    ingredients_text: str
    warnings_text: str | None
    storage_instructions: str
    earliest_expiry_date: date = Field(description="Hạn dùng sớm nhất trong các lô còn bán được (#33).")
    available_quantity: int
    review_average: float | None = Field(description="Điểm đánh giá trung bình (đánh giá đang hiển thị); null khi chưa có")
    review_count: int
    verified_documents: list[VerifiedDocumentOut]
    avoid_statuses: list[PublicAvoidStatus]
    images: list[PublicImage]
