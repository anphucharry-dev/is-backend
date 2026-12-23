from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT_DIR / ".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "mysql+pymysql://is_app:change-me@127.0.0.1:3306/is_backend?charset=utf8mb4"
    # Used only by tests. The database name must end with "_test"; tests drop and recreate it.
    test_database_url: str = "mysql+pymysql://is_app:change-me@127.0.0.1:3306/is_backend_test?charset=utf8mb4"

    jwt_secret: str = "dev-only-change-me"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 120

    upload_dir: Path = ROOT_DIR / "var" / "uploads"
    max_upload_bytes: int = 10 * 1024 * 1024

    timezone: str = "Asia/Ho_Chi_Minh"

    # bcrypt work factor (12 in production; the test suite lowers it to keep runs short).
    bcrypt_rounds: int = Field(12, ge=4, le=16)

    # OCR of label photos (app/integrations/ocr.py). "none" stores every field UNREADABLE.
    ocr_engine: Literal["tesseract", "none"] = "tesseract"
    tesseract_cmd: str | None = None  # path to tesseract.exe; default: PATH, then C:\\Program Files\\Tesseract-OCR
    ocr_language: str = "vie"
    tessdata_dir: str | None = None  # folder with vie.traineddata and configs/ when it is not in the Tesseract install (no admin rights)

    # Optional Vision API for product/produce recognition in image search & OCR autofill.
    # Leave vision_provider="none" or vision_api_key unset to run strictly offline (barcode + Tesseract OCR).
    vision_provider: Literal["none", "gemini"] = "none"
    vision_api_key: SecretStr | None = None  # only from .env; SecretStr keeps it out of reprs and logs
    vision_model: str = "gemini-2.5-flash"
    vision_timeout_seconds: float = Field(20.0, gt=0, le=120)

    # Image search (app/integrations/image_embedding.py): "clip" = barcode -> visual similarity -> OCR re-rank,
    # "basic" = barcode + OCR only. Without the model weights in image_model_dir, "clip" behaves like "basic".
    # Default basic: on the leakage-free evaluation it beats clip (docs/business-rules.md, "Decisions 2026-12-23").
    image_search_engine: Literal["clip", "basic"] = "basic"
    image_model_dir: Path = ROOT_DIR / "var" / "models"

    # Simulated payment gateway (app/integrations/payment.py): callbacks are signed with this secret.
    gateway_secret: str = "dev-only-gateway-secret"
    # /demo/* routes (simulated gateway result, shipment milestones) exist only when true.
    demo_mode: bool = False
    # APScheduler jobs (app/jobs.py) start with the app.
    scheduler_enabled: bool = True

    # Frontend origins allowed by CORS, comma-separated (scheme + host + port, no path).
    cors_origins: str = "http://localhost:5173,http://localhost:3000"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
