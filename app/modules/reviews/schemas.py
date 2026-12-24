"""Request and response bodies for UC14 (reviews)."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.shared.types import ApiDateTime


class ReviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rating: int = Field(ge=1, le=5)
    comment: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] | None = None


class ReviewOut(BaseModel):
    review_id: int
    line_id: int
    product_id: int
    rating: int
    comment: str | None
    created_at: ApiDateTime


class PublicReviewOut(BaseModel):
    review_id: int
    rating: int
    comment: str | None
    reviewer: str = Field(description="Tên người mua đã che: chữ cái đầu + ***")
    created_at: ApiDateTime


class SellerReviewOut(PublicReviewOut):
    product_id: int
    product_name: str


class SellerReviewPage(BaseModel):
    average: float | None = Field(description="Điểm trung bình của phạm vi đang xem (cả cửa hàng hoặc một sản phẩm), không phụ thuộc lọc theo sao")
    count: int = Field(description="Số đánh giá đang hiển thị trong phạm vi đó")
    stars: dict[int, int] = Field(description="Số đánh giá theo từng mức sao 1–5 trong phạm vi đó")
    matching: int = Field(description="Số đánh giá khớp cả bộ lọc sao (để phân trang)")
    page: int
    page_size: int
    items: list[SellerReviewOut]


class ReviewPage(BaseModel):
    average: float | None = Field(description="Điểm trung bình (1 chữ số thập phân) của các đánh giá đang hiển thị; null khi chưa có")
    count: int = Field(description="Số đánh giá đang hiển thị")
    page: int
    page_size: int
    items: list[PublicReviewOut]
