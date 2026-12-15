"""PRODUCT, PRODUCT_VERSION, VERSION_IMAGE, OCR_FIELD, VERSION_DECISION, VERSION_DOCUMENT,
AVOID_ITEM, VERSION_AVOID_STATUS, BATCH (ERD 2) and STOCK_RESERVATION (read by M2 for the
available quantity; written from M4 on)."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import DECIMAL, BigInteger, Boolean, Date, DateTime, ForeignKey, Integer, LargeBinary, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Product(Base):
    __tablename__ = "product"
    product_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    seller_id: Mapped[int] = mapped_column(ForeignKey("seller.seller_id"))
    category_id: Mapped[int] = mapped_column(ForeignKey("category.category_id"))
    current_price: Mapped[Decimal] = mapped_column(DECIMAL(12, 0))
    seller_hidden: Mapped[bool] = mapped_column(Boolean)
    staff_hidden: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class ProductVersion(Base):
    __tablename__ = "product_version"
    version_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("product.product_id"))
    version_no: Mapped[int] = mapped_column(Integer)
    product_name: Mapped[str] = mapped_column(String(150))
    brand: Mapped[str | None] = mapped_column(String(100))
    manufacturer: Mapped[str] = mapped_column(String(150))
    origin: Mapped[str] = mapped_column(String(100))
    barcode: Mapped[str | None] = mapped_column(String(20))
    pack_size: Mapped[str] = mapped_column(String(50))
    ingredients_text: Mapped[str] = mapped_column(Text)
    warnings_text: Mapped[str | None] = mapped_column(String(500))
    storage_instructions: Mapped[str] = mapped_column(String(255))
    diet_type: Mapped[str] = mapped_column(String(10))
    conflict_flag: Mapped[bool] = mapped_column(Boolean)
    review_status: Mapped[str] = mapped_column(String(10))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime)


class VersionImage(Base):
    __tablename__ = "version_image"
    image_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("product_version.version_id"))
    face: Mapped[str] = mapped_column(String(11))
    file_url: Mapped[str] = mapped_column(String(255))
    ocr_text: Mapped[str | None] = mapped_column(Text)
    image_vector: Mapped[bytes | None] = mapped_column(LargeBinary)  # stays NULL (Decision #13)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime)


class OcrField(Base):
    __tablename__ = "ocr_field"
    field_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    image_id: Mapped[int] = mapped_column(ForeignKey("version_image.image_id"))
    field_name: Mapped[str] = mapped_column(String(11))
    read_value: Mapped[str | None] = mapped_column(Text)
    read_status: Mapped[str] = mapped_column(String(10))
    confidence: Mapped[Decimal | None] = mapped_column(DECIMAL(4, 3))
    box_x: Mapped[int | None] = mapped_column(Integer)
    box_y: Mapped[int | None] = mapped_column(Integer)
    box_w: Mapped[int | None] = mapped_column(Integer)
    box_h: Mapped[int | None] = mapped_column(Integer)


class VersionDecision(Base):
    __tablename__ = "version_decision"
    decision_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("product_version.version_id"))
    staff_id: Mapped[int] = mapped_column(ForeignKey("staff.staff_id"))
    decision_type: Mapped[str] = mapped_column(String(12))
    reason: Mapped[str] = mapped_column(String(500))
    decided_at: Mapped[datetime] = mapped_column(DateTime)


class VersionDocument(Base):
    __tablename__ = "version_document"
    version_id: Mapped[int] = mapped_column(ForeignKey("product_version.version_id"), primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("document.document_id"), primary_key=True)
    linked_at: Mapped[datetime] = mapped_column(DateTime)


class AvoidItem(Base):
    __tablename__ = "avoid_item"
    avoid_item_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    item_name: Mapped[str] = mapped_column(String(50))
    is_animal_product: Mapped[bool] = mapped_column(Boolean)
    is_mandatory: Mapped[bool] = mapped_column(Boolean)
    is_active: Mapped[bool] = mapped_column(Boolean)


class VersionAvoidStatus(Base):
    __tablename__ = "version_avoid_status"
    version_id: Mapped[int] = mapped_column(ForeignKey("product_version.version_id"), primary_key=True)
    avoid_item_id: Mapped[int] = mapped_column(ForeignKey("avoid_item.avoid_item_id"), primary_key=True)
    status: Mapped[str] = mapped_column(String(11))
    label_conflict: Mapped[bool] = mapped_column(Boolean)


class Batch(Base):
    __tablename__ = "batch"
    batch_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("product.product_id"))
    batch_code: Mapped[str] = mapped_column(String(50))
    expiry_date: Mapped[date] = mapped_column(Date)
    quantity_on_hand: Mapped[int] = mapped_column(Integer)
    is_locked: Mapped[bool] = mapped_column(Boolean)
    updated_at: Mapped[datetime] = mapped_column(DateTime)


class StockReservation(Base):
    """line_id → ORDER_LINE is a foreign key in schema.sql; ORDER_LINE is mapped in M4."""

    __tablename__ = "stock_reservation"
    line_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("batch.batch_id"), primary_key=True)
    quantity: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(9))
    reserved_at: Mapped[datetime] = mapped_column(DateTime)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime)
