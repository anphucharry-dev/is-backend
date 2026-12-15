"""PRODUCT_REVIEW (UC14), COMPLAINT and COMPLAINT_EVIDENCE (UC09). MEASURE (UC16)."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, SmallInteger, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ProductReview(Base):
    __tablename__ = "product_review"
    review_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    line_id: Mapped[int] = mapped_column(ForeignKey("order_line.line_id"), unique=True)
    rating: Mapped[int] = mapped_column(SmallInteger)
    comment: Mapped[str | None] = mapped_column(String(1000))
    is_visible: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class Complaint(Base):
    __tablename__ = "complaint"
    complaint_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    shop_order_id: Mapped[int] = mapped_column(ForeignKey("shop_order.shop_order_id"))
    line_id: Mapped[int | None] = mapped_column(ForeignKey("order_line.line_id"))
    tracking_code: Mapped[str] = mapped_column(String(20), unique=True)
    issue_type: Mapped[str] = mapped_column(String(17))
    description: Mapped[str] = mapped_column(String(1000))
    status: Mapped[str] = mapped_column(String(15))
    assigned_to: Mapped[int | None] = mapped_column(ForeignKey("staff.staff_id"))
    seller_explanation: Mapped[str | None] = mapped_column(String(1000))
    verification: Mapped[str] = mapped_column(String(13))
    resolution: Mapped[str | None] = mapped_column(String(1000))
    submitted_at: Mapped[datetime] = mapped_column(DateTime)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime)


class ComplaintEvidence(Base):
    __tablename__ = "complaint_evidence"
    evidence_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    complaint_id: Mapped[int] = mapped_column(ForeignKey("complaint.complaint_id"))
    file_url: Mapped[str] = mapped_column(String(255))
    submitted_by: Mapped[str] = mapped_column(String(6))
    uploaded_at: Mapped[datetime] = mapped_column(DateTime)


class Measure(Base):
    __tablename__ = "measure"
    measure_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    complaint_id: Mapped[int | None] = mapped_column(ForeignKey("complaint.complaint_id"))
    action: Mapped[str] = mapped_column(String(12))
    product_id: Mapped[int | None] = mapped_column(ForeignKey("product.product_id"))
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("batch.batch_id"))
    proposed_by: Mapped[int] = mapped_column(ForeignKey("staff.staff_id"))
    decided_by: Mapped[int | None] = mapped_column(ForeignKey("staff.staff_id"))
    status: Mapped[str] = mapped_column(String(9))
    reason: Mapped[str] = mapped_column(String(500))
    proposed_at: Mapped[datetime] = mapped_column(DateTime)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime)
    lifted_at: Mapped[datetime | None] = mapped_column(DateTime)
