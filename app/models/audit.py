from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class AuditLog(Base):
    """Append-only (BEFORE UPDATE/DELETE triggers in schema.sql)."""

    __tablename__ = "audit_log"
    log_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    actor_type: Mapped[str] = mapped_column(String(10))
    buyer_id: Mapped[int | None] = mapped_column(ForeignKey("buyer.buyer_id"))
    seller_id: Mapped[int | None] = mapped_column(ForeignKey("seller.seller_id"))
    staff_id: Mapped[int | None] = mapped_column(ForeignKey("staff.staff_id"))
    entity_name: Mapped[str] = mapped_column(String(50))
    entity_id: Mapped[str] = mapped_column(String(50))
    action: Mapped[str] = mapped_column(String(50))
    old_value: Mapped[str | None] = mapped_column(Text)
    new_value: Mapped[str | None] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(String(500))
    logged_at: Mapped[datetime] = mapped_column(DateTime)
