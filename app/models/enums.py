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
