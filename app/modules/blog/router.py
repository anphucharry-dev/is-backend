"""Public and staff endpoints for basic vegetarian food blog posts (backend-fix)."""

from typing import Literal

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.core.errors import AUTH_STAFF, VALIDATION, error_responses
from app.models import Staff
from app.modules.auth.deps import current_staff
from app.modules.blog import schemas, service
from app.shared.permissions import require_permission

public_router = APIRouter(prefix="/blog", tags=["blog (public)"])
staff_router = APIRouter(prefix="/staff/blog", tags=["blog (staff)"])
_S = Depends(get_session, scope="function")
_ADMIN = (*AUTH_STAFF, "PERMISSION_DENIED")


@public_router.get("/posts", response_model=schemas.BlogPostPageOut, responses=error_responses(VALIDATION))
def list_public_posts(category: Literal["GUIDE", "RECIPE", "NUTRITION", "NEWS"] | None = Query(None),
                      q: str | None = Query(None, max_length=100),
                      page: int = Query(1, ge=1),
                      page_size: int = Query(20, ge=1, le=50),
                      session: Session = _S):
    """Danh sách bài viết blog đã xuất bản (công khai)."""
    return service.list_posts(session, only_published=True, category=category, q=q, page=page, page_size=page_size)


@public_router.get("/posts/{slug_or_id}", response_model=schemas.BlogPostOut,
                   responses=error_responses("BLOG_POST_NOT_FOUND", VALIDATION))
def get_public_post(slug_or_id: str, session: Session = _S):
    """Chi tiết một bài viết blog đã xuất bản (truyền post_id hoặc slug)."""
    return service.get_public_post(session, slug_or_id)


@staff_router.get("/posts", response_model=schemas.BlogPostPageOut, responses=error_responses(*_ADMIN, VALIDATION))
def list_staff_posts(status: Literal["DRAFT", "PUBLISHED", "ARCHIVED"] | None = Query(None),
                     category: Literal["GUIDE", "RECIPE", "NUTRITION", "NEWS"] | None = Query(None),
                     q: str | None = Query(None, max_length=100),
                     page: int = Query(1, ge=1),
                     page_size: int = Query(20, ge=1, le=100),
                     staff: Staff = Depends(current_staff),
                     session: Session = _S):
    require_permission(session, staff.staff_id, service.PERMISSION)
    return service.list_posts(session, only_published=False, status=status, category=category, q=q,
                              page=page, page_size=page_size)


@staff_router.post("/posts", status_code=201, response_model=schemas.BlogPostOut,
                   responses=error_responses(*_ADMIN, "BLOG_SLUG_TAKEN", VALIDATION))
def create_post(body: schemas.BlogPostCreateIn, staff: Staff = Depends(current_staff), session: Session = _S):
    require_permission(session, staff.staff_id, service.PERMISSION)
    return service.create_post(session, staff.staff_id, body)


@staff_router.patch("/posts/{post_id}", response_model=schemas.BlogPostOut,
                    responses=error_responses(*_ADMIN, "BLOG_POST_NOT_FOUND", "BLOG_SLUG_TAKEN", VALIDATION))
def update_post(post_id: int, body: schemas.BlogPostUpdateIn, staff: Staff = Depends(current_staff),
                session: Session = _S):
    require_permission(session, staff.staff_id, service.PERMISSION)
    return service.update_post(session, staff.staff_id, post_id, body)


@staff_router.delete("/posts/{post_id}", status_code=204,
                     responses=error_responses(*_ADMIN, "BLOG_POST_NOT_FOUND", VALIDATION))
def delete_post(post_id: int, staff: Staff = Depends(current_staff), session: Session = _S):
    require_permission(session, staff.staff_id, service.PERMISSION)
    service.delete_post(session, staff.staff_id, post_id)
    return Response(status_code=204)
