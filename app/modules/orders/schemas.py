"""Request and response bodies for UC12 (cart, quotes) and UC05 (orders)."""

from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.shared import limits
from app.shared.limits import limited
from app.shared.types import ApiDateTime


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CartItemIn(_Strict):
    quantity: int = Field(ge=1, le=999)


Kind = Literal["DELIVERY", "PICKUP"]
OrderKind = Literal["DELIVERY", "PICKUP", "MIXED"]
_SHOPS = ("Cách nhận hàng của từng cửa hàng: {seller_id: DELIVERY | PICKUP}. Cửa hàng không có trong danh sách "
          "dùng fulfillment_type.")


class QuoteIn(_Strict):
    address_id: int
    fulfillment_type: Kind = Field(
        "DELIVERY", description="Mặc định cho mọi cửa hàng. DELIVERY: giao tận nơi; PICKUP: nhận tại cửa hàng (phí vận chuyển = 0)."
    )
    shops: dict[int, Kind] = Field(default_factory=dict, description=_SHOPS)


class OrderIn(_Strict):
    address_id: int
    payment_method: Literal["ONLINE", "COD"]
    fulfillment_type: Kind = Field(
        "DELIVERY", description="Mặc định cho mọi cửa hàng. DELIVERY: giao tận nơi (mặc định); PICKUP: nhận tại cửa hàng."
    )
    shops: dict[int, Kind] = Field(default_factory=dict, description=_SHOPS + " Phải khớp với báo giá mới nhất của cửa hàng.")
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
    fulfillment_type: Kind = "DELIVERY"
    pickup_address: str | None = Field(None, description="PICKUP: địa chỉ cửa hàng nơi người mua đến nhận")


class QuoteSetOut(BaseModel):
    address_id: int
    fulfillment_type: OrderKind = Field("DELIVERY", description="Tóm tắt: DELIVERY / PICKUP nếu mọi cửa hàng giống nhau, ngược lại MIXED")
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
    reviewed: bool = Field(False, description="Người mua đã đánh giá dòng hàng này")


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


class EventOut(BaseModel):
    event_id: int
    milestone: str
    event_time: ApiDateTime = Field(description="Thời điểm do nguồn báo")
    source: str = Field(description="PARTNER / SELLER (shop tự nhập) / SIMULATED (dữ liệu mô phỏng)")
    recorded_at: ApiDateTime


class ShipmentOut(BaseModel):
    shipment_id: int
    shop_order_id: int
    request_ref: str
    waybill_code: str | None
    partner_name: str
    send_status: str
    status: str
    promised_at: ApiDateTime | None
    created_at: ApiDateTime
    events: list[EventOut]


class RefundOut(BaseModel):
    refund_id: int
    shop_order_id: int
    complaint_id: int | None
    amount: int
    reason: str
    status: Literal["UNDER_REVIEW", "ESCALATED", "APPROVED", "REJECTED", "COMPLETED", "FAILED"]
    opened_at: ApiDateTime
    decided_at: ApiDateTime | None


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
    reject_reason: str | None = None
    fulfillment_type: Kind = Field("DELIVERY", description="Cách nhận hàng của đơn shop này")
    pickup_address: str | None = Field(None, description="PICKUP: địa chỉ cửa hàng để người mua đến nhận (địa chỉ lấy hàng của shop)")
    pickup_code: str | None = Field(None, description="PICKUP: mã nhận hàng, chỉ có trong chi tiết đơn của người mua")
    shipments: list[ShipmentOut] = Field(default_factory=list, description="Vận đơn và các mốc giao hàng (UC08)")
    latest_milestone: EventOut | None = Field(None, description="Mốc mới nhất theo event_time")
    refunds: list[RefundOut] = Field(default_factory=list, description="Các yêu cầu hoàn tiền của đơn shop này (UC15)")


class OrderOut(BaseModel):
    order_id: int
    request_key: str
    payment_method: str
    fulfillment_type: OrderKind = Field("DELIVERY", description="Tóm tắt các đơn shop: DELIVERY, PICKUP hoặc MIXED")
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


Reason = limited(limits.ORDER_REASON)


class ReasonIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: Reason


class PickupConfirmIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(min_length=limits.PICKUP_CODE.min, max_length=limits.PICKUP_CODE.max, description="Mã nhận hàng người mua đưa ra (PICKUP-xxxx; có thể bỏ tiền tố PICKUP-)")


class ShipmentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_ref: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$",
                             description="Khóa chống gửi trùng; gửi lại cùng giá trị trả lại vận đơn đã tạo")


class SellerEventIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    milestone: Literal["PICKED_UP"] = Field(description="Shop chỉ được tự ghi mốc đã lấy hàng")
    event_time: AwareDatetime | None = Field(None, description="Mặc định là bây giờ; có múi giờ, không ở tương lai")


class DemoEventIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    milestone: Literal["PICKED_UP", "IN_TRANSIT", "DELIVERED", "FAILED"]
    event_time: AwareDatetime | None = None


class CancellationAnswerIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answer: Literal["CONFIRM", "REFUSE"]
