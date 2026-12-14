"""SELLER, SELLER_APPLICATION, CATEGORY, SELLER_SCOPE, DOCUMENT_TYPE, DOCUMENT,
SELLER_DECISION, REQUIRED_DOCUMENT (ERD 1)."""

from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Seller(Base):
    __tablename__ = "seller"
    seller_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    shop_name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(100))
    password_hash: Mapped[str] = mapped_column(String(255))
    phone: Mapped[str] = mapped_column(String(15))
    legal_name: Mapped[str | None] = mapped_column(String(150))
    tax_code: Mapped[str | None] = mapped_column(String(20))
    business_type: Mapped[str | None] = mapped_column(String(10))
    representative_name: Mapped[str | None] = mapped_column(String(100))
    pickup_address: Mapped[str] = mapped_column(String(255))
    selling_status: Mapped[str] = mapped_column(String(15))
    registered_at: Mapped[datetime] = mapped_column(DateTime)


class SellerApplication(Base):
    __tablename__ = "seller_application"
    application_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    seller_id: Mapped[int] = mapped_column(ForeignKey("seller.seller_id"))
    round_no: Mapped[int] = mapped_column(Integer)
    legal_name: Mapped[str] = mapped_column(String(150))
    tax_code: Mapped[str] = mapped_column(String(20))
    business_type: Mapped[str] = mapped_column(String(10))
    business_address: Mapped[str] = mapped_column(String(255))
    representative_name: Mapped[str] = mapped_column(String(100))
    representative_id_no: Mapped[str] = mapped_column(String(20))
    attp_exempt_basis: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(10))
    submitted_at: Mapped[datetime] = mapped_column(DateTime)


class Category(Base):
    __tablename__ = "category"
    category_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    category_name: Mapped[str] = mapped_column(String(100))


class SellerScope(Base):
    __tablename__ = "seller_scope"
    application_id: Mapped[int] = mapped_column(ForeignKey("seller_application.application_id"), primary_key=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("category.category_id"), primary_key=True)
    scope_status: Mapped[str] = mapped_column(String(10))


class DocumentType(Base):
    __tablename__ = "document_type"
    doc_type_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    type_name: Mapped[str] = mapped_column(String(100))
    applies_to: Mapped[str] = mapped_column(String(10))
    seller_requirement: Mapped[str] = mapped_column(String(10))
    has_expiry: Mapped[bool] = mapped_column(Boolean)
    updated_at: Mapped[datetime] = mapped_column(DateTime)


class Document(Base):
    __tablename__ = "document"
    document_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    seller_id: Mapped[int] = mapped_column(ForeignKey("seller.seller_id"))
    doc_type_id: Mapped[int] = mapped_column(ForeignKey("document_type.doc_type_id"))
    application_id: Mapped[int | None] = mapped_column(ForeignKey("seller_application.application_id"))
    document_no: Mapped[str | None] = mapped_column(String(50))
    issuer: Mapped[str] = mapped_column(String(150))
    issue_date: Mapped[date] = mapped_column(Date)
    expiry_date: Mapped[date | None] = mapped_column(Date)
    review_due_date: Mapped[date | None] = mapped_column(Date)
    file_url: Mapped[str] = mapped_column(String(255))
    check_status: Mapped[str] = mapped_column(String(10))
    checked_by: Mapped[int | None] = mapped_column(ForeignKey("staff.staff_id"))
    checked_at: Mapped[datetime | None] = mapped_column(DateTime)
    verify_source: Mapped[str | None] = mapped_column(String(255))
    uploaded_at: Mapped[datetime] = mapped_column(DateTime)


class SellerDecision(Base):
    __tablename__ = "seller_decision"
    decision_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    seller_id: Mapped[int] = mapped_column(ForeignKey("seller.seller_id"))
    application_id: Mapped[int | None] = mapped_column(ForeignKey("seller_application.application_id"))
    staff_id: Mapped[int | None] = mapped_column(ForeignKey("staff.staff_id"))
    trigger_document_id: Mapped[int | None] = mapped_column(ForeignKey("document.document_id"))
    decision_type: Mapped[str] = mapped_column(String(15))
    reason: Mapped[str] = mapped_column(String(500))
    valid_until: Mapped[date | None] = mapped_column(Date)
    decided_at: Mapped[datetime] = mapped_column(DateTime)


class RequiredDocument(Base):
    __tablename__ = "required_document"
    category_id: Mapped[int] = mapped_column(ForeignKey("category.category_id"), primary_key=True)
    doc_type_id: Mapped[int] = mapped_column(ForeignKey("document_type.doc_type_id"), primary_key=True)
    is_mandatory: Mapped[bool] = mapped_column(Boolean)
    updated_at: Mapped[datetime] = mapped_column(DateTime)
