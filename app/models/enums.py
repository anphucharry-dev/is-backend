"""Status values, copied from the ENUMs in docs/schema.sql. Do not add values here."""

from enum import Enum


class _S(str, Enum):
    def __str__(self) -> str:  # so f-strings and JSON show the bare value
        return self.value


class AccountStatus(_S):
    ACTIVE = "ACTIVE"
    LOCKED = "LOCKED"


class BusinessType(_S):
    HOUSEHOLD = "HOUSEHOLD"
    ENTERPRISE = "ENTERPRISE"


class SellingStatus(_S):
    PENDING = "PENDING"
    ACTIVE = "ACTIVE"
    TEMP_SUSPENDED = "TEMP_SUSPENDED"
    SUSPENDED = "SUSPENDED"
    REJECTED = "REJECTED"


class ApplicationStatus(_S):
    PENDING = "PENDING"
    NEED_MORE = "NEED_MORE"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    SUPERSEDED = "SUPERSEDED"


class ScopeStatus(_S):
    REQUESTED = "REQUESTED"
    GRANTED = "GRANTED"
    REFUSED = "REFUSED"


class SellerDecisionType(_S):
    APPROVE = "APPROVE"
    REQUEST_MORE = "REQUEST_MORE"
    REJECT = "REJECT"
    AUTO_SUSPEND = "AUTO_SUSPEND"
    SUSPEND = "SUSPEND"
    RESTORE = "RESTORE"


class AppliesTo(_S):
    SELLER = "SELLER"
    PRODUCT = "PRODUCT"


class SellerRequirement(_S):
    NONE = "NONE"
    ALL = "ALL"
    HOUSEHOLD = "HOUSEHOLD"
    ENTERPRISE = "ENTERPRISE"


class CheckStatus(_S):
    UNCHECKED = "UNCHECKED"
    VALID = "VALID"
    INVALID = "INVALID"
    EXPIRED = "EXPIRED"


class ActorType(_S):
    BUYER = "BUYER"
    SELLER = "SELLER"
    STAFF = "STAFF"
    SYSTEM = "SYSTEM"
    PARTNER = "PARTNER"


class DietType(_S):
    VEGAN = "VEGAN"
    VEGETARIAN = "VEGETARIAN"


class ReviewStatus(_S):
    DRAFT = "DRAFT"
    PENDING = "PENDING"
    NEED_MORE = "NEED_MORE"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    SUPERSEDED = "SUPERSEDED"


class ImageFace(_S):
    FRONT = "FRONT"
    INGREDIENTS = "INGREDIENTS"
    BARCODE = "BARCODE"
    OTHER = "OTHER"


class OcrFieldName(_S):
    NAME = "NAME"
    BRAND = "BRAND"
    PACK_SIZE = "PACK_SIZE"
    INGREDIENTS = "INGREDIENTS"
    WARNING = "WARNING"
    VEGAN_CLAIM = "VEGAN_CLAIM"
    BARCODE = "BARCODE"


class ReadStatus(_S):
    READ = "READ"
    UNREADABLE = "UNREADABLE"


class VersionDecisionType(_S):
    APPROVE = "APPROVE"
    REQUEST_MORE = "REQUEST_MORE"
    REJECT = "REJECT"


class AvoidStatus(_S):
    PRESENT = "PRESENT"
    MAY_CONTAIN = "MAY_CONTAIN"
    ABSENT = "ABSENT"
    UNKNOWN = "UNKNOWN"


class ReservationStatus(_S):
    RESERVED = "RESERVED"
    RELEASED = "RELEASED"
    FULFILLED = "FULFILLED"


class QuoteStatus(_S):
    AWAITING = "AWAITING"
    QUOTED = "QUOTED"
    FAILED = "FAILED"
    EXPIRED = "EXPIRED"


class PaymentMethod(_S):
    ONLINE = "ONLINE"
    COD = "COD"


class ShopOrderStatus(_S):
    PLACED = "PLACED"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    SHIPPING = "SHIPPING"
    DELIVERED = "DELIVERED"
    COMPLETED = "COMPLETED"
    CANCEL_PENDING = "CANCEL_PENDING"
    CANCELLED = "CANCELLED"


class CancelledBy(_S):
    BUYER = "BUYER"
    SELLER = "SELLER"
    SYSTEM = "SYSTEM"
    STAFF = "STAFF"


class TxnType(_S):
    CHARGE = "CHARGE"
    REFUND = "REFUND"


class SendStatus(_S):
    NOT_SENT = "NOT_SENT"
    SENT = "SENT"
    SEND_FAILED = "SEND_FAILED"


class ResultStatus(_S):
    PENDING = "PENDING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    NEEDS_CHECK = "NEEDS_CHECK"


class RefundStatus(_S):
    UNDER_REVIEW = "UNDER_REVIEW"
    ESCALATED = "ESCALATED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class ShipmentStatus(_S):
    REQUESTED = "REQUESTED"
    CREATED = "CREATED"
    IN_TRANSIT = "IN_TRANSIT"
    DELIVERED = "DELIVERED"
    FAILED = "FAILED"
    CANCEL_REQUESTED = "CANCEL_REQUESTED"
    CANCELLED = "CANCELLED"


class Milestone(_S):
    PICKED_UP = "PICKED_UP"
    IN_TRANSIT = "IN_TRANSIT"
    DELIVERED = "DELIVERED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class EventSource(_S):
    PARTNER = "PARTNER"
    SELLER = "SELLER"
    SIMULATED = "SIMULATED"


class ComplaintStatus(_S):
    OPEN = "OPEN"
    NEED_EVIDENCE = "NEED_EVIDENCE"
    AWAITING_SELLER = "AWAITING_SELLER"
    ESCALATED = "ESCALATED"
    RESOLVED = "RESOLVED"
    CLOSED = "CLOSED"


class IssueType(_S):
    WRONG_DESCRIPTION = "WRONG_DESCRIPTION"
    INGREDIENT = "INGREDIENT"
    DAMAGED = "DAMAGED"
    NOT_RECEIVED = "NOT_RECEIVED"
    OTHER = "OTHER"


class Verification(_S):
    UNVERIFIED = "UNVERIFIED"
    CONFIRMED = "CONFIRMED"
    NOT_CONFIRMED = "NOT_CONFIRMED"


class EvidenceBy(_S):
    BUYER = "BUYER"
    SELLER = "SELLER"
    STAFF = "STAFF"


class MeasureAction(_S):
    HIDE_PRODUCT = "HIDE_PRODUCT"
    LOCK_BATCH = "LOCK_BATCH"


class MeasureStatus(_S):
    PROPOSED = "PROPOSED"
    ESCALATED = "ESCALATED"
    APPLIED = "APPLIED"
    REJECTED = "REJECTED"
    LIFTED = "LIFTED"


class FulfillmentType(_S):
    DELIVERY = "DELIVERY"
    PICKUP = "PICKUP"


class BlogStatus(_S):
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    ARCHIVED = "ARCHIVED"
