"""Request and response schemas for blog posts (backend-fix)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.shared.types import ApiDateTime

BlogCategory = Literal["GUIDE", "RECIPE", "NUTRITION", "NEWS"]
BlogStatusLit = Literal["DRAFT", "PUBLISHED", "ARCHIVED"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BlogPostCreateIn(_Strict):
    title: str = Field(min_length=3, max_length=200)
    slug: str | None = Field(None, min_length=2, max_length=120, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    summary: str | None = Field(None, max_length=500)
    content: str = Field(min_length=1)
    category: BlogCategory = "GUIDE"
    cover_image_url: str | None = Field(None, max_length=500)
    status: BlogStatusLit = "DRAFT"


class BlogPostUpdateIn(_Strict):
    title: str | None = Field(None, min_length=3, max_length=200)
    slug: str | None = Field(None, min_length=2, max_length=120, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    summary: str | None = Field(None, max_length=500)
    content: str | None = Field(None, min_length=1)
    category: BlogCategory | None = None
    cover_image_url: str | None = Field(None, max_length=500)
    status: BlogStatusLit | None = None


class BlogPostOut(BaseModel):
    post_id: int
    slug: str
    title: str
    summary: str | None
    content: str
    category: str
    cover_image_url: str | None
    author_staff_id: int | None
    status: BlogStatusLit
    published_at: ApiDateTime | None
    created_at: ApiDateTime
    updated_at: ApiDateTime


class BlogPostPageOut(BaseModel):
    items: list[BlogPostOut]
    total: int
    page: int
    page_size: int
