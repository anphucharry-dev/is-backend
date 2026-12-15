"""Mapped tables. M1 maps the 15 tables it uses, M2 adds the product tables; later milestones add the rest."""

from app.models.accounts import (
    Address,
    Buyer,
    Permission,
    Role,
    RolePermission,
    Staff,
    StaffRole,
)
from app.models.audit import AuditLog
from app.models.base import Base
from app.models.orders import CartItem, DeliveryQuote, Order, OrderLine, PaymentTxn, Refund, Shipment, ShipmentEvent, ShopOrder
from app.models.products import (
    AvoidItem,
    Batch,
    OcrField,
    Product,
    ProductVersion,
    StockReservation,
    VersionAvoidStatus,
    VersionDecision,
    VersionDocument,
    VersionImage,
)
from app.models.sellers import (
    Category,
    Document,
    DocumentType,
    RequiredDocument,
    Seller,
    SellerApplication,
    SellerDecision,
    SellerScope,
)

__all__ = [
    "CartItem", "DeliveryQuote", "Order", "OrderLine", "PaymentTxn", "Refund", "Shipment", "ShipmentEvent", "ShopOrder",
    "Address", "AuditLog", "AvoidItem", "Base", "Batch", "Buyer", "Category", "Document", "DocumentType",
    "OcrField", "Permission", "Product", "ProductVersion", "RequiredDocument", "Role", "RolePermission", "Seller",
    "SellerApplication", "SellerDecision", "SellerScope", "Staff", "StaffRole", "StockReservation",
    "VersionAvoidStatus", "VersionDecision", "VersionDocument", "VersionImage",
]
