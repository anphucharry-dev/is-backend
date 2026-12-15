"""Request and response bodies for UC12 (cart, quotes) and UC05 (orders)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.shared.types import ApiDateTime


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CartItemIn(_Strict):
    quantity: int = Field(ge=1, le=999)


class QuoteIn(_Strict):
    address_id: int


class OrderIn(_Strict):
    address_id: int
    payment_method: Literal["ONLINE", "COD"]
    request_key: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_.:-]+$",
                             description="Do frontend tạo một lần cho mỗi lần bấm Đặt hàng; gửi lại cùng mã sẽ nhận lại đơn đã tạo.")


class CartLineOut(BaseModel):
    product_id: int
    product_name: str
    quantity: int
    price_at_add: int
    current_price: int
    price_changed: bool
    purchasable: bool
    available_quantity: int
    short: bool = Field(description="Số lượng trong giỏ lớn hơn số lượng còn bán được")


class CartShopOut(BaseModel):
    seller_id: int
    shop_name: str
    goods_total: int
    lines: list[CartLineOut]


class CartOut(BaseModel):
    shops: list[CartShopOut]
    goods_total: int
    item_count: int


class ShopQuoteOut(BaseModel):
    seller_id: int
    shop_name: str
    quote_id: int
    status: Literal["AWAITING", "QUOTED", "FAILED", "EXPIRED"]
    fee: int | None = Field(description="NULL khi chưa có phí: hiển thị \"đang chờ báo giá\"")
    expires_at: ApiDateTime | None
    goods_total: int


class QuoteSetOut(BaseModel):
    address_id: int
    shops: list[ShopQuoteOut]
    goods_total: int
    delivery_total: int | None
    grand_total: int | None
    ready: bool = Field(description="Mọi shop đều đã có phí (QUOTED): có thể đặt hàng")


class OrderLineOut(BaseModel):
    line_id: int
    product_id: int
    version_id: int
    product_name: str
    quantity: int
    unit_price: int


class PaymentOut(BaseModel):
    txn_id: int
    request_ref: str
    amount: int
    send_status: str
    result_status: Literal["PENDING", "SUCCESS", "FAILED", "NEEDS_CHECK"]
    is_simulated: bool
    requested_at: ApiDateTime
    confirmed_at: ApiDateTime | None
    payment_page: str | None = Field(None, description="Mã trang thanh toán của cổng (chỉ có khi vừa tạo; mô phỏng)")


class ShopOrderOut(BaseModel):
    shop_order_id: int = Field(description="Mã đơn hiển thị cho người dùng")
    seller_id: int
    shop_name: str
    status: str
    status_updated_at: ApiDateTime
    cancelled_by: str | None
    cancel_reason: str | None
    delivery_fee: int
    goods_total: int
    lines: list[OrderLineOut]


class OrderOut(BaseModel):
    order_id: int
    request_key: str
    payment_method: str
    placed_at: ApiDateTime
    ship_name: str
    ship_phone: str
    ship_address: str
    goods_total: int
    delivery_total: int
    grand_total: int
    payment_status: Literal["NOT_REQUIRED", "UNPAID", "PENDING", "PAID", "NEEDS_CHECK"] = Field(
        description="NOT_REQUIRED: COD. Còn lại theo các giao dịch CHARGE của đơn ONLINE")
    pay_before: ApiDateTime | None = Field(description="Hạn thanh toán của đơn ONLINE (placed_at + 30 phút)")
    payments: list[PaymentOut]
    shop_orders: list[ShopOrderOut]


class SellerShopOrderOut(ShopOrderOut):
    order_id: int
    payment_method: str
    placed_at: ApiDateTime
    ship_name: str
    ship_phone: str
    ship_address: str
