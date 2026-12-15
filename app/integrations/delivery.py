"""Delivery partner adapter for fee quotes (UC12, DFD 4.1–4.2; Decisions 2026-12-15 M4 #37).

The demo has no real partner (#11). SimulatedPartner answers at once with a flat fee:
20 000 VND inside the shop's pickup province, 35 000 VND otherwise. Tests install another partner
with set_partner() (for AWAITING / FAILED answers)."""

import re
import unicodedata
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

SAME_PROVINCE_FEE = Decimal(20000)
INTER_PROVINCE_FEE = Decimal(35000)
_PREFIXES = re.compile(r"^(tinh|thanh pho|tp\.?)\s*")


def normalize_province(name: str | None) -> str | None:
    """'Thành phố Hồ Chí Minh', 'TP. Hồ Chí Minh', 'ho chi minh' → 'ho chi minh'. None when empty."""
    if not name:
        return None
    text = unicodedata.normalize("NFD", name.replace("đ", "d").replace("Đ", "D"))
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn").lower()
    text = re.sub(r"\s+", " ", text).strip()
    text = _PREFIXES.sub("", text).strip(" .")
    return text or None


def pickup_province(pickup_address: str) -> str | None:
    """Only the seller's free-text pickup address is parsed: its last comma segment (#37)."""
    if "," not in pickup_address:
        return None
    return normalize_province(pickup_address.rsplit(",", 1)[1])


@dataclass(frozen=True)
class QuoteRequest:
    request_ref: str
    pickup_province: str | None
    buyer_province: str | None
    item_count: int


@dataclass(frozen=True)
class QuoteAnswer:
    status: str  # QUOTED / AWAITING / FAILED
    fee: Decimal | None
    partner_ref: str | None


class DeliveryPartner(Protocol):
    def quote(self, request: QuoteRequest) -> QuoteAnswer: ...


class SimulatedPartner:
    def quote(self, request: QuoteRequest) -> QuoteAnswer:
        same = request.pickup_province is not None and request.pickup_province == request.buyer_province
        return QuoteAnswer(status="QUOTED", fee=SAME_PROVINCE_FEE if same else INTER_PROVINCE_FEE,
                           partner_ref=f"SIM-{uuid.uuid4().hex[:20]}")


_override: DeliveryPartner | None = None


def set_partner(partner: DeliveryPartner | None) -> None:
    global _override
    _override = partner


def get_partner() -> DeliveryPartner:
    return _override or SimulatedPartner()
