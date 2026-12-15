"""FR-018 endpoint: search products by a photo (public, like the text search)."""

from typing import Literal

from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.core.errors import VALIDATION, error_responses
from app.modules.imagesearch import service
from app.modules.products import schemas
from app.shared import storage
from app.shared.storage import read_uploads

router = APIRouter(tags=["image search (FR-018)"])


@router.post("/search/by-image", response_model=schemas.ImageSearchOut,
             responses=error_responses("UNKNOWN_AVOID_ITEM", "BAD_FILE_TYPE", "BAD_FILE_SIZE", "BAD_IMAGE", VALIDATION))
def search_by_image(photo: UploadFile = File(..., description="Ảnh chụp bao bì (JPG, PNG hoặc WEBP)."),
                    diet: Literal["VEGAN", "NON_VEGAN"] | None = Query(None, description="Như GET /products/search."),
                    avoid: list[int] = Query([], description="Như GET /products/search."),
                    session: Session = Depends(get_session, scope="function")):
    """Tìm theo ảnh: mã vạch trong ảnh khớp chính xác (BARCODE); nếu không, đọc chữ trên bao bì và so với tên sản phẩm (TEXT).
    Cùng bộ lọc mua được, thuần chay và tránh nguyên liệu như tìm bằng chữ. Không thấy gì: danh sách rỗng kèm message."""
    upload = read_uploads([photo])[0]
    storage.require_image(upload)
    return service.search(session, upload, diet=diet, avoid=avoid)
