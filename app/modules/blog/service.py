"""Service layer for blog posts (public read of PUBLISHED + staff CRUD with BLOG_MANAGE)."""

import re
import unicodedata

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import clock
from app.core.errors import Conflict, NotFound
from app.models import BlogPost
from app.models.enums import BlogStatus
from app.modules.blog import schemas
from app.shared.audit import Actor, record

PERMISSION = "BLOG_MANAGE"


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return (text or "bai-viet")[:120]


def _out(row: BlogPost) -> schemas.BlogPostOut:
    return schemas.BlogPostOut(
        post_id=row.post_id, slug=row.slug, title=row.title, summary=row.summary, content=row.content,
        category=row.category, cover_image_url=row.cover_image_url, author_staff_id=row.author_staff_id,
        status=row.status, published_at=row.published_at, created_at=row.created_at, updated_at=row.updated_at,
    )


def list_posts(session: Session, *, only_published: bool, status: str | None = None,
               category: str | None = None, q: str | None = None,
               page: int = 1, page_size: int = 20) -> schemas.BlogPostPageOut:
    stmt = select(BlogPost)
    if only_published:
        stmt = stmt.where(BlogPost.status == BlogStatus.PUBLISHED.value)
    elif status:
        stmt = stmt.where(BlogPost.status == status)
    if category:
        stmt = stmt.where(BlogPost.category == category)
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(BlogPost.title.ilike(like), BlogPost.summary.ilike(like), BlogPost.content.ilike(like)))

    total = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    order_col = BlogPost.published_at.desc() if only_published else BlogPost.updated_at.desc()
    rows = session.scalars(stmt.order_by(order_col, BlogPost.post_id.desc()).offset((page - 1) * page_size).limit(page_size))
    return schemas.BlogPostPageOut(items=[_out(r) for r in rows], total=total, page=page, page_size=page_size)


def get_public_post(session: Session, slug_or_id: str) -> schemas.BlogPostOut:
    if slug_or_id.isdigit():
        row = session.get(BlogPost, int(slug_or_id))
    else:
        row = session.scalars(select(BlogPost).where(BlogPost.slug == slug_or_id)).first()
    if row is None or row.status != BlogStatus.PUBLISHED.value:
        raise NotFound("BLOG_POST_NOT_FOUND", "Không tìm thấy bài viết.")
    return _out(row)


def create_post(session: Session, staff_id: int, data: schemas.BlogPostCreateIn) -> schemas.BlogPostOut:
    now = clock.now()
    slug = data.slug or slugify(data.title)
    if session.scalars(select(BlogPost).where(BlogPost.slug == slug)).first() is not None:
        raise Conflict("BLOG_SLUG_TAKEN", "Đường dẫn bài viết (slug) đã tồn tại.", {"slug": slug})
    row = BlogPost(
        slug=slug, title=data.title.strip(), summary=data.summary, content=data.content,
        category=data.category, cover_image_url=data.cover_image_url, author_staff_id=staff_id,
        status=data.status, published_at=now if data.status == BlogStatus.PUBLISHED.value else None,
        created_at=now, updated_at=now,
    )
    try:
        with session.begin_nested():
            session.add(row)
            session.flush()
    except IntegrityError:
        raise Conflict("BLOG_SLUG_TAKEN", "Đường dẫn bài viết (slug) đã tồn tại.", {"slug": slug}) from None
    record(session, Actor.staff(staff_id), "BLOG_POST", row.post_id, "CREATE",
           new={"slug": row.slug, "title": row.title, "status": row.status})
    return _out(row)


def update_post(session: Session, staff_id: int, post_id: int, data: schemas.BlogPostUpdateIn) -> schemas.BlogPostOut:
    row = session.get(BlogPost, post_id)
    if row is None:
        raise NotFound("BLOG_POST_NOT_FOUND", "Không tìm thấy bài viết.")
    old = {"slug": row.slug, "title": row.title, "status": row.status}
    updates = data.model_dump(exclude_unset=True)
    if "slug" in updates and updates["slug"] is not None and updates["slug"] != row.slug:
        taken = session.scalars(select(BlogPost).where(BlogPost.slug == updates["slug"])).first()
        if taken is not None:
            raise Conflict("BLOG_SLUG_TAKEN", "Đường dẫn bài viết (slug) đã tồn tại.", {"slug": updates["slug"]})
    for key, val in updates.items():
        if val is not None or key in ("summary", "cover_image_url"):
            setattr(row, key, val.strip() if key == "title" and isinstance(val, str) else val)
    now = clock.now()
    if row.status == BlogStatus.PUBLISHED.value and row.published_at is None:
        row.published_at = now
    row.updated_at = now
    session.flush()
    record(session, Actor.staff(staff_id), "BLOG_POST", row.post_id, "UPDATE",
           old=old, new={"slug": row.slug, "title": row.title, "status": row.status})
    return _out(row)


def delete_post(session: Session, staff_id: int, post_id: int) -> None:
    row = session.get(BlogPost, post_id)
    if row is None:
        raise NotFound("BLOG_POST_NOT_FOUND", "Không tìm thấy bài viết.")
    old = {"slug": row.slug, "title": row.title, "status": row.status}
    session.delete(row)
    session.flush()
    record(session, Actor.staff(staff_id), "BLOG_POST", post_id, "DELETE", old=old)
