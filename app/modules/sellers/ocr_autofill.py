"""Offline regex + optional Vision API extractor for auto-filling seller & product forms (backend-fix).

Reference inspired by ChayChuan feature extraction guide (purely additive, does NOT alter
existing registration or review rules). Returned fields are HINTS only — the seller/moderator
always confirms before submitting.
"""

import io
import re
import unicodedata
from typing import Literal

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.errors import Invalid
from app.integrations import ocr, vision
from app.shared.storage import IncomingFile

DocKind = Literal["CERTIFICATE", "PRODUCT_LABEL", "EXPIRY_DATE"]
SUFFIX = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}

_AVOID_KEYWORDS = {
    "egg": ("trứng", "egg", "lòng đỏ", "lòng trắng", "albumin"),
    "milk": ("sữa", "milk", "whey", "casein", "lactose", "bơ sữa", "phô mai", "cheese"),
    "honey": ("mật ong", "honey"),
    "five_pungent": ("hành", "tỏi", "hẹ", "kiệu", "onion", "garlic", "leek", "chive"),
}


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


def _normalize_date(raw: str) -> str | None:
    """Convert common Vietnamese date strings to ISO YYYY-MM-DD."""
    raw = raw.strip()
    m = re.match(r"^(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})$", raw)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 1 <= mo <= 12 and 1 <= d <= 31 and 1990 <= y <= 2100:
            return f"{y:04d}-{mo:02d}-{d:02d}"
    m = re.match(r"^(\d{4})[/.\-](\d{1,2})[/.\-](\d{1,2})$", raw)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 1 <= mo <= 12 and 1 <= d <= 31 and 1990 <= y <= 2100:
            return f"{y:04d}-{mo:02d}-{d:02d}"
    m = re.search(r"ngày\s*(\d{1,2})\s*tháng\s*(\d{1,2})\s*năm\s*(\d{4})", raw, re.I)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 1 <= mo <= 12 and 1 <= d <= 31 and 1990 <= y <= 2100:
            return f"{y:04d}-{mo:02d}-{d:02d}"
    return None


def _extract_labeled_date(text: str, patterns: tuple[str, ...]) -> str | None:
    for pat in patterns:
        m = re.search(pat + r"\s*[:\-]?\s*(\d{1,2}[/.\-]\d{1,2}[/.\-]\d{4}|\d{4}[/.\-]\d{1,2}[/.\-]\d{1,2}|ngày\s*\d{1,2}\s*tháng\s*\d{1,2}\s*năm\s*\d{4})", text, re.I)
        if m:
            iso = _normalize_date(m.group(1))
            if iso:
                return iso
    return None


def parse_certificate_text(text: str) -> dict:
    fields: dict = {}
    m = re.search(r"(?:số|so|no\.?)\s*[:\-]?\s*([0-9A-Za-z][0-9A-Za-z/\-_]{4,40})", text, re.I)
    if m:
        fields["license_number"] = m.group(1).strip()

    m = re.search(r"(?:mã số thuế|mst|mã số doanh nghiệp|msdn|tax code)\s*[:\-]?\s*(\d{10}(?:-\d{3})?)", text, re.I)
    if m:
        fields["tax_code"] = m.group(1).strip()

    m = re.search(r"(?:cơ quan cấp|nơi cấp|issued by)\s*[:\-]?\s*([^\n]{4,120})", text, re.I)
    if m:
        fields["issued_by"] = m.group(1).strip(" .,:;")
    else:
        for issuer in ("Cục An toàn thực phẩm", "Bộ Y tế", "Sở Kế hoạch và Đầu tư", "Ban Quản lý An toàn thực phẩm", "UBND"):
            if _fold(issuer) in _fold(text):
                fields["issued_by"] = issuer
                break

    issued = _extract_labeled_date(text, (r"ngày cấp", r"cấp ngày", r"issued(?:\s+date|\s+at)?"))
    if issued:
        fields["issued_at"] = issued

    expires = _extract_labeled_date(text, (r"có giá trị đến(?:\s+ngày)?", r"ngày hết hạn", r"hạn sử dụng", r"hiệu lực đến", r"expires?(?:\s+at|\s+on)?"))
    if expires:
        fields["expires_at"] = expires

    m = re.search(r"(?:tên hộ kinh doanh|tên doanh nghiệp|tên cơ sở|cơ sở|đơn vị)\s*[:\-]\s*([^\n]{3,140})", text, re.I)
    if m:
        fields["business_name"] = m.group(1).strip(" .,:;")

    m = re.search(r"(?:sđt|số điện thoại|điện thoại|phone|tel|hotline)\s*[:\-]?\s*(0[2-9]\d{8,9}|\+84[2-9]\d{8,9})", text.replace(" ", "").replace(".", ""), re.I)
    if m:
        fields["phone"] = m.group(1)
    else:
        for cand in re.findall(r"\b(0[35789]\d{8}|\+84[35789]\d{8})\b", text):
            if cand != fields.get("tax_code"):
                fields["phone"] = cand
                break

    m = re.search(r"([A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,})", text)
    if m:
        fields["email"] = m.group(1)

    m = re.search(r"(?:địa chỉ|address)\s*[:\-]?\s*([^\n]{6,200})", text, re.I)
    if m:
        fields["address"] = m.group(1).strip(" .,:;")

    return fields


def parse_expiry_text(text: str) -> dict:
    fields: dict = {}
    mfg = _extract_labeled_date(text, (r"\bnsx\b", r"ngày sản xuất", r"\bmfg\b", r"\bprod\b"))
    if mfg:
        fields["manufactured_at"] = mfg
    exp = _extract_labeled_date(text, (r"\bhsd\b", r"hạn sử dụng", r"sử dụng tốt nhất trước", r"\bexp\b", r"\bbbd\b", r"best before"))
    if exp:
        fields["expires_at"] = exp
    if "expires_at" not in fields:
        all_dates = [d for raw in re.findall(r"\b\d{1,2}[/.\-]\d{1,2}[/.\-]\d{4}\b", text) if (d := _normalize_date(raw))]
        if all_dates:
            fields["expires_at"] = sorted(all_dates)[-1]
            if len(all_dates) >= 2 and "manufactured_at" not in fields:
                fields["manufactured_at"] = sorted(all_dates)[0]
    m = re.search(r"(?:lô|batch|lot)\s*[:#\-]?\s*([A-Za-z0-9\-_]{3,30})", text, re.I)
    if m:
        fields["batch_code"] = m.group(1).strip()
    return fields


def parse_product_label_text(text: str) -> dict:
    fields = parse_expiry_text(text)
    m = re.search(r"(?:thành phần|ingredients?)\s*[:\-]?\s*([^\n]{4,400})", text, re.I)
    if m:
        fields["ingredients_text"] = m.group(1).strip()

    m = re.search(r"(?:khối lượng(?:\s+tịnh)?|dung tích|net\s*wt\.?|quy cách)\s*[:\-]?\s*([0-9]+(?:[.,][0-9]+)?\s*(?:g|kg|ml|l|lít|gói|hộp|lon|chai))", text, re.I)
    if m:
        fields["pack_size"] = m.group(1).strip()

    m = re.search(r"(?:cảnh báo|dị ứng|allergen|warning)\s*[:\-]?\s*([^\n]{4,200})", text, re.I)
    if m:
        fields["warnings_text"] = m.group(1).strip()

    m = re.search(r"(?:thương hiệu|brand|nhãn hiệu)\s*[:\-]?\s*([^\n]{2,80})", text, re.I)
    if m:
        fields["brand"] = m.group(1).strip(" .,:;")

    folded = _fold(text)
    if "thuan chay" in folded or "vegan" in folded:
        fields["vegan_claim"] = True
    hints = [key for key, words in _AVOID_KEYWORDS.items() if any(re.search(r"\b" + re.escape(_fold(w)) + r"\b", folded) for w in words)]
    if hints:
        fields["avoid_hints"] = hints
    return fields


def _read_barcode_safe(content: bytes) -> str | None:
    try:
        import zxingcpp
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(content)))
        for code in zxingcpp.read_barcodes(img):
            digits = code.text.strip()
            if digits.isdigit() and 6 <= len(digits) <= 14:
                return digits
    except Exception:
        return None
    return None


def extract_autofill(file: IncomingFile, doc_kind: DocKind) -> dict:
    try:
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(file.content)))
        img.load()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise Invalid("BAD_IMAGE", "Không đọc được ảnh, hãy thử ảnh khác.") from exc

    warnings: list[str] = []
    engine = ocr.get_engine()
    result = engine.read(file.content, SUFFIX.get(file.content_type, ".png"))
    raw_text = result.text if result is not None else ""
    engine_used = engine.name

    if engine.name == "none":
        warnings.append("Tesseract OCR chưa được cài hoặc đang tắt (OCR_ENGINE=none).")

    if doc_kind == "CERTIFICATE":
        fields = parse_certificate_text(raw_text)
    elif doc_kind == "EXPIRY_DATE":
        fields = parse_expiry_text(raw_text)
    else:
        fields = parse_product_label_text(raw_text)
        code = _read_barcode_safe(file.content)
        if code:
            fields["barcode"] = code

    # Optional Vision API enrichment when configured in .env
    if not fields:
        vis = vision.get_provider().analyze(file.content, file.content_type)
        if vis is not None:
            engine_used = vis.engine
            if vis.raw_text:
                raw_text = vis.raw_text
                if doc_kind == "CERTIFICATE":
                    fields.update(parse_certificate_text(raw_text))
                elif doc_kind == "EXPIRY_DATE":
                    fields.update(parse_expiry_text(raw_text))
                else:
                    fields.update(parse_product_label_text(raw_text))
            if doc_kind == "PRODUCT_LABEL":
                if vis.product_name and "product_name" not in fields:
                    fields["product_name"] = vis.product_name
                if vis.barcode and "barcode" not in fields:
                    fields["barcode"] = vis.barcode

    if not fields:
        warnings.append("Chưa trích xuất được trường nào rõ ràng; vui lòng chụp thẳng, đủ sáng hoặc nhập tay.")

    return {
        "doc_kind": doc_kind,
        "fields": fields,
        "raw_text": raw_text[:2000],
        "engine_used": engine_used,
        "warnings": warnings,
    }
