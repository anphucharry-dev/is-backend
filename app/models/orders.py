"""CART_ITEM, DELIVERY_QUOTE, ORDER (table ORDERS), SHOP_ORDER, ORDER_LINE (ERD; UC12, UC05)."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import DECIMAL, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class CartItem(Base):
    __tablename__ = "cart_item"
    buyer_id: Mapped[int] = mapped_column(ForeignKey("buyer.buyer_id"), primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("product.product_id"), primary_key=True)
    quantity: Mapped[int] = mapped_column(Integer)
    price_at_add: Mapped[Decimal] = mapped_column(DECIMAL(12, 0))
    added_at: Mapped[datetime] = mapped_column(DateTime)


class DeliveryQuote(Base):
    __tablename__ = "delivery_quote"
    quote_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    buyer_id: Mapped[int] = mapped_column(ForeignKey("buyer.buyer_id"))
    address_id: Mapped[int] = mapped_column(ForeignKey("address.address_id"))
    seller_id: Mapped[int] = mapped_column(ForeignKey("seller.seller_id"))
    cart_signature: Mapped[str] = mapped_column(String(64))
    request_ref: Mapped[str] = mapped_column(String(64))
    partner_ref: Mapped[str | None] = mapped_column(String(64))
    fee: Mapped[Decimal | None] = mapped_column(DECIMAL(12, 0))
    status: Mapped[str] = mapped_column(String(8))
    requested_at: Mapped[datetime] = mapped_column(DateTime)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime)


class Order(Base):
    __tablename__ = "orders"
    order_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    buyer_id: Mapped[int] = mapped_column(ForeignKey("buyer.buyer_id"))
    request_key: Mapped[str] = mapped_column(String(64))
    ship_name: Mapped[str] = mapped_column(String(100))
    ship_phone: Mapped[str] = mapped_column(String(15))
    ship_address: Mapped[str] = mapped_column(String(255))
    payment_method: Mapped[str] = mapped_column(String(6))
    placed_at: Mapped[datetime] = mapped_column(DateTime)


class ShopOrder(Base):
    __tablename__ = "shop_order"
    shop_order_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.order_id"))
    seller_id: Mapped[int] = mapped_column(ForeignKey("seller.seller_id"))
    quote_id: Mapped[int] = mapped_column(ForeignKey("delivery_quote.quote_id"))
    status: Mapped[str] = mapped_column(String(14))
    reject_reason: Mapped[str | None] = mapped_column(String(255))
    cancelled_by: Mapped[str | None] = mapped_column(String(6))
    cancel_reason: Mapped[str | None] = mapped_column(String(255))
    status_updated_at: Mapped[datetime] = mapped_column(DateTime)


class OrderLine(Base):
    __tablename__ = "order_line"
    line_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    shop_order_id: Mapped[int] = mapped_column(ForeignKey("shop_order.shop_order_id"))
    version_id: Mapped[int] = mapped_column(ForeignKey("product_version.version_id"))
    quantity: Mapped[int] = mapped_column(Integer)
    unit_price: Mapped[Decimal] = mapped_column(DECIMAL(12, 0))
