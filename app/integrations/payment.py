"""Payment gateway adapter (UC06; Decisions 2026-12-15 M5a #45).

The demo has no real gateway (#11). SimulatedGateway accepts a payment request at once and returns a
payment-page reference. The gateway reports results to POST /payments/gateway/callback; every callback
body is signed with HMAC-SHA256 (GATEWAY_SECRET) and checked with hmac.compare_digest."""

import hashlib
import hmac
import json
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from app.core.config import get_settings


def sign(raw_body: bytes) -> str:
    return hmac.new(get_settings().gateway_secret.encode(), raw_body, hashlib.sha256).hexdigest()


def verify(raw_body: bytes, signature: str | None) -> bool:
    return bool(signature) and hmac.compare_digest(sign(raw_body), signature)


@dataclass(frozen=True)
class PaymentPage:
    reference: str  # what the buyer would open on the gateway


class Gateway(Protocol):
    def create_payment(self, request_ref: str, amount: Decimal) -> PaymentPage: ...

    def create_refund(self, request_ref: str, amount: Decimal) -> str: ...


class SimulatedGateway:
    def create_payment(self, request_ref: str, amount: Decimal) -> PaymentPage:
        return PaymentPage(reference=f"SIM-PAY-{request_ref[:16]}")

    def create_refund(self, request_ref: str, amount: Decimal) -> str:
        """Asks the gateway to send the money back; the answer comes later as a signed callback."""
        return f"SIM-REF-{request_ref[:16]}"

    @staticmethod
    def callback_body(request_ref: str, amount: Decimal, result: str) -> tuple[bytes, str]:
        """What the simulated gateway sends back once the buyer finishes paying: (raw body, signature)."""
        raw = json.dumps({"request_ref": request_ref, "gateway_ref": f"SIM-GW-{uuid.uuid4().hex[:20]}",
                          "amount": int(amount), "result": result}).encode()
        return raw, sign(raw)


_override: Gateway | None = None


def set_gateway(gateway: Gateway | None) -> None:
    global _override
    _override = gateway


def get_gateway() -> Gateway:
    return _override or SimulatedGateway()
