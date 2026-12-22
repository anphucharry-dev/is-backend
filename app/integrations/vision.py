"""Optional external Vision API adapter (Gemini) for recognizing packaged goods and fresh produce.

Completely opt-in via environment variables (.env):
- VISION_PROVIDER=gemini
- VISION_API_KEY=<your-key>
- VISION_MODEL=gemini-2.5-flash (optional)

When unconfigured or unreachable, returns None so the backend falls back cleanly to offline
barcode + Tesseract OCR matching without extra pip dependencies (uses stdlib urllib.request).
"""

import base64
import json
import logging
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Protocol

from app.core.config import get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class VisionResult:
    product_name: str | None
    keywords: list[str]
    barcode: str | None
    raw_text: str
    engine: str


class VisionProvider(Protocol):
    name: str

    def analyze(self, content: bytes, content_type: str) -> VisionResult | None:
        """Return structured labels/keywords for the image, or None if unavailable."""


_SEARCH_PROMPT = (
    "You are helping search a Vietnamese vegetarian packaged food marketplace. "
    "Inspect this image (it may be packaged food, a label, or fresh vegetables/fruits/ingredients). "
    "Respond ONLY with valid JSON with keys: "
    '{"product_name": string or null, "keywords": [3 to 8 short Vietnamese search keywords], '
    '"barcode": string or null, "raw_text": string of key readable label text}.'
)


class GeminiVisionProvider:
    name = "gemini"

    def __init__(self, api_key: str, model: str = "gemini-2.5-flash", timeout: float = 20.0):
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    def analyze(self, content: bytes, content_type: str) -> VisionResult | None:
        # The key goes in a header, never in the URL, so it cannot appear in an error message or a log line.
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        payload = {
            "contents": [{
                "parts": [
                    {"text": _SEARCH_PROMPT},
                    {"inline_data": {"mime_type": content_type, "data": base64.b64encode(content).decode("ascii")}},
                ]
            }],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "x-goog-api-key": self.api_key},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
            logger.warning("Gemini vision request failed: %s", type(exc).__name__)
            return None

        try:
            text = body["candidates"][0]["content"]["parts"][0]["text"]
            data = json.loads(text)
            keywords = [str(k).strip() for k in data.get("keywords", []) if str(k).strip()]
            product_name = str(data["product_name"]).strip() if data.get("product_name") else None
            barcode = str(data["barcode"]).strip() if data.get("barcode") else None
            raw_text = str(data.get("raw_text") or "").strip()
            return VisionResult(
                product_name=product_name,
                keywords=keywords[:8],
                barcode=barcode,
                raw_text=raw_text,
                engine=f"gemini:{self.model}",
            )
        except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            logger.warning("Unexpected Gemini vision response: %s", type(exc).__name__)
            return None


class _NoVisionProvider:
    name = "none"

    def analyze(self, content: bytes, content_type: str) -> VisionResult | None:
        return None


_override: VisionProvider | None = None


def set_provider(provider: VisionProvider | None) -> None:
    """Tests replace the provider; None restores config."""
    global _override
    _override = provider


def get_provider() -> VisionProvider:
    if _override is not None:
        return _override
    settings = get_settings()
    if settings.vision_provider == "gemini" and settings.vision_api_key:
        return GeminiVisionProvider(
            api_key=settings.vision_api_key.get_secret_value(),
            model=settings.vision_model,
            timeout=settings.vision_timeout_seconds,
        )
    return _NoVisionProvider()
