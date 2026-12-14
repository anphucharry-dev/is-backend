"""Mapped tables. M1 maps the 15 tables it uses; later milestones add the rest."""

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
    "Address", "AuditLog", "Base", "Buyer", "Category", "Document", "DocumentType", "Permission",
    "RequiredDocument", "Role", "RolePermission", "Seller", "SellerApplication", "SellerDecision",
    "SellerScope", "Staff", "StaffRole",
]
