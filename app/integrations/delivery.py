"""Delivery partner adapter for fee quotes (UC12, DFD 4.1–4.2; Decisions 2026-12-15 M4 #37).

The demo has no real partner (#11). SimulatedPartner answers at once with a flat fee:
20 000 VND inside the shop's pickup province, 35 000 VND otherwise. Tests install another partner
with set_partner() (for AWAITING / FAILED answers).

Waybills (UC07; Decisions 2026-12-15 M5b #50, #51): SimulatedWaybillPartner returns a waybill code at
once and never answers a cancellation at once (PENDING); the demo endpoint plays its later answer.
Tests install another one with set_waybill_partner()."""

import re
import unicodedata
import uuid
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from typing import Protocol

SAME_PROVINCE_FEE = Decimal(20000)
INTER_PROVINCE_FEE = Decimal(35000)
_PREFIXES = re.compile(r"^(tinh|thanh pho|tp\.?)\s*")
# Common short forms, keyed without spaces or dots; every one maps to the key the buyer's province gets.
_ALIASES = {
    "hcm": "ho chi minh", "hochiminh": "ho chi minh", "saigon": "ho chi minh", "sg": "ho chi minh", "tphcm": "ho chi minh",
    "hn": "ha noi", "hanoi": "ha noi", "dn": "da nang", "danang": "da nang", "ct": "can tho", "cantho": "can tho",
    "hp": "hai phong", "haiphong": "hai phong",
}


def normalize_province(name: str | None) -> str | None:
    """'Thành phố Hồ Chí Minh', 'TP. Hồ Chí Minh', 'ho chi minh' → 'ho chi minh'. None when empty."""
    if not name:
        return None
    text = unicodedata.normalize("NFD", name.replace("đ", "d").replace("Đ", "D"))
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn").lower()
    text = re.sub(r"\s+", " ", text).strip()
    text = _PREFIXES.sub("", text).strip(" .")
    text = _ALIASES.get(re.sub(r"[\s.]", "", text), text)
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


PARTNER_NAME = "Giao hàng mô phỏng"
PROMISE = timedelta(days=3)


@dataclass(frozen=True)
class WaybillRequest:
    request_ref: str
    pickup_address: str
    ship_address: str
    item_count: int


@dataclass(frozen=True)
class WaybillAnswer:
    waybill_code: str
    partner_name: str


class WaybillPartner(Protocol):
    def create_waybill(self, request: WaybillRequest) -> WaybillAnswer: ...

    def request_cancel(self, waybill_code: str) -> str: ...  # PENDING / CONFIRMED / REFUSED


class SimulatedWaybillPartner:
    def create_waybill(self, request: WaybillRequest) -> WaybillAnswer:
        return WaybillAnswer(waybill_code=f"SIMWB{uuid.uuid4().hex[:12].upper()}", partner_name=PARTNER_NAME)

    def request_cancel(self, waybill_code: str) -> str:
        return "PENDING"


_waybill_override: WaybillPartner | None = None


def set_waybill_partner(partner: WaybillPartner | None) -> None:
    global _waybill_override
    _waybill_override = partner


def get_waybill_partner() -> WaybillPartner:
    return _waybill_override or SimulatedWaybillPartner()
