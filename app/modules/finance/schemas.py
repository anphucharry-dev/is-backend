"""Bodies of the shop's financial report."""

from datetime import date

from pydantic import BaseModel, Field

Period = dict[str, date]


class FinanceTotals(BaseModel):
    gross_sales: int = Field(description="Tiền hàng (không gồm phí giao) của đơn DELIVERED/COMPLETED, tính theo ngày giao")
    refunds: int = Field(description="Khoản hoàn COMPLETED của các đơn đã giao, tính theo ngày tiền được trả lại")
    net_revenue: int = Field(description="gross_sales − refunds; chưa trừ giá vốn và chi phí")
    orders_delivered: int
    items_sold: int
    average_order_value: int | None = Field(description="gross_sales / orders_delivered, làm tròn; null khi chưa giao đơn nào")
    orders_placed: int = Field(description="Đơn đặt trong kỳ (mẫu số của tỷ lệ hủy)")
    orders_cancelled: int = Field(description="Trong số đó, đơn CANCELLED hoặc REJECTED, bất kể bên nào hủy")
    cancellation_rate: float | None
    refunds_of_cancelled_orders: int = Field(description="Tiền trả lại cho đơn hủy trước khi giao; chưa từng là doanh thu nên không trừ")


class FinanceDay(BaseModel):
    date: date
    gross_sales: int
    refunds: int
    net_revenue: int = Field(description="Có thể âm khi hoàn tiền cho đơn giao ở ngày trước")
    orders_delivered: int


class FinanceProduct(BaseModel):
    product_id: int
    product_name: str
    quantity: int
    revenue: int


class FinanceStatus(BaseModel):
    status: str
    orders: int


class FinanceInProgress(BaseModel):
    orders: int
    value: int = Field(description="Tiền hàng của đơn chưa giao xong lúc này (đơn online: đã thanh toán); không thuộc kỳ nào")


class FinanceOut(BaseModel):
    period: Period
    previous_period: Period = Field(description="Kỳ liền trước, cùng số ngày")
    current: FinanceTotals
    previous: FinanceTotals
    in_progress: FinanceInProgress
    daily: list[FinanceDay]
    top_by_quantity: list[FinanceProduct]
    top_by_revenue: list[FinanceProduct]
    orders_by_status: list[FinanceStatus] = Field(description="Đơn đặt trong kỳ, theo trạng thái hiện tại")
    simulated: bool = Field(description="Máy chủ chạy ở chế độ demo: trang ghi rõ là dữ liệu mô phỏng")
