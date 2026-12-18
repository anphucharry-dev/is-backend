"""BLOG_POST table for basic vegetarian food blog/guide articles (backend-fix)."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class BlogPost(Base):
    __tablename__ = "blog_post"
    post_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    slug: Mapped[str] = mapped_column(String(120), unique=True)
    title: Mapped[str] = mapped_column(String(200))
    summary: Mapped[str | None] = mapped_column(String(500))
    content: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(60), default="GUIDE")
    cover_image_url: Mapped[str | None] = mapped_column(String(500))
    author_staff_id: Mapped[int | None] = mapped_column(ForeignKey("staff.staff_id"))
    status: Mapped[str] = mapped_column(String(10), default="DRAFT")
    published_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(DateTime)
