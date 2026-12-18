"""FR-018 enhanced image search (barcode + preprocessed OCR + optional Vision API).

1. Barcode readable in the photo -> exact match on product.barcode (matched_by BARCODE).
2. Otherwise preprocess the photo (grayscale/autocontrast/mild upscale) and read via OCR adapter,
   matching words against product name, brand, and category (matched_by TEXT).
3. If still empty and an optional Vision API provider is configured in .env (VISION_PROVIDER=gemini
   + VISION_API_KEY), classify the packaged product or fresh produce (Shopee-style) and match by
   detected Vietnamese/English keywords (matched_by VISION).
All steps go through catalog.search so purchasability, diet, and avoid filters stay identical.
"""

import difflib
import io
import re
import unicodedata

import zxingcpp
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy.orm import Session

from app.core.errors import Invalid
from app.integrations import ocr, vision
from app.modules.products import catalog, schemas
from app.shared.storage import IncomingFile

NOT_FOUND_MESSAGE = "Không tìm thấy sản phẩm phù hợp với ảnh. Hãy thử chụp rõ mã vạch hoặc tên sản phẩm hơn."
MAX_PIXELS = 30_000_000
MATCH_SHARE = 0.6
VISION_MATCH_SHARE = 0.4
FUZZY_CUTOFF = 0.8
SUFFIX = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}


def _open(file: IncomingFile) -> Image.Image:
    try:
        image = Image.open(io.BytesIO(file.content))
        if image.width * image.height > MAX_PIXELS:
            raise Invalid("BAD_IMAGE", "Ảnh quá lớn, hãy chụp lại với độ phân giải thấp hơn.")
        image = ImageOps.exif_transpose(image)
        image.load()
        return image
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise Invalid("BAD_IMAGE", "Không đọc được ảnh, hãy thử ảnh khác.") from exc


def preprocess_for_ocr(image: Image.Image) -> bytes:
    """Convert photo to high-contrast grayscale PNG and gently upscale small crops for better OCR."""
    gray = ImageOps.autocontrast(image.convert("L"))
    w, h = gray.size
    if max(w, h) < 1000:
        scale = min(2.0, 1200.0 / max(w, h, 1))
        gray = gray.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    gray.save(buf, format="PNG")
    return buf.getvalue()


def barcodes(image: Image.Image) -> list[str]:
    """Product codes readable in the photo (digits only), most plausible first."""
    found = []
    for code in zxingcpp.read_barcodes(image):
        text = code.text.strip()
        if text.isdigit() and 6 <= len(text) <= 14 and text not in found:
            found.append(text)
            if len(text) == 12:
                found.append("0" + text)
    return found


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", _fold(text))


def name_score(name: str, photo_words: set[str]) -> tuple[float, int]:
    """(share of the name's words found in the photo, how many). Tolerates small OCR mistakes."""
    wanted = [w for w in _words(name) if len(w) >= 2]
    if not wanted:
        return 0.0, 0
    hits = sum(
        1
        for w in wanted
        if w in photo_words or (len(w) >= 4 and difflib.get_close_matches(w, photo_words, n=1, cutoff=FUZZY_CUTOFF))
    )
    return hits / len(wanted), hits


def _text_of(file: IncomingFile, image: Image.Image) -> tuple[str, str]:
    engine = ocr.get_engine()
    raw_result = engine.read(file.content, SUFFIX.get(file.content_type, ".png"))
    raw_text = raw_result.text if raw_result is not None else ""
    if engine.name == "none":
        return "", "none"
    # If original image yielded very little text, retry once with preprocessed image
    if len(_words(raw_text)) < 3:
        pre_result = engine.read(preprocess_for_ocr(image), ".png")
        pre_text = pre_result.text if pre_result is not None else ""
        if len(_words(pre_text)) > len(_words(raw_text)):
            return pre_text, f"{engine.name}+preprocess"
    return raw_text, engine.name


def _rank_items(items: list[schemas.CatalogItem], query_words: set[str], min_share: float, min_hits: int) -> list[schemas.CatalogItem]:
    scored = []
    for item in items:
        name_s, name_h = name_score(item.product_name, query_words)
        # Also consider brand / category name when packaging mentions them
        extra = " ".join(filter(None, [item.shop.shop_name, item.category.category_name]))
        extra_s, extra_h = name_score(extra, query_words)
        share = max(name_s, extra_s * 0.85)
        hits = name_h if name_s >= extra_s * 0.85 else extra_h
        if share >= min_share and hits >= min(min_hits, max(1, len(_words(item.product_name)))):
            scored.append((-share, -hits, item.product_id, item))
    return [row[3] for row in sorted(scored, key=lambda r: r[:3])]


def search(session: Session, file: IncomingFile, *, diet: str | None, avoid: list[int]) -> schemas.ImageSearchOut:
    catalog.check_avoid_items(session, avoid)
    image = _open(file)

    def filtered(**kw):
        return catalog.search(
            session, q=None, barcode=kw.get("barcode"), category_id=None, diet=diet, avoid=avoid,
            sort="relevance", page=1, page_size=100_000,
        )

    # 1. Exact barcode match
    for code in barcodes(image):
        page = filtered(barcode=code)
        if page.items:
            return schemas.ImageSearchOut(
                matched_by="BARCODE", message=None, items=page.items, total=page.total,
                detected_keywords=[code], engine_used="barcode",
            )

    # 2. OCR text match (with preprocessing retry)
    detected_text, ocr_engine = _text_of(file, image)
    photo_words = set(_words(detected_text))
    if photo_words:
        items = _rank_items(filtered().items, photo_words, MATCH_SHARE, 2)
        if items:
            return schemas.ImageSearchOut(
                matched_by="TEXT", message=None, items=items, total=len(items),
                detected_text=detected_text[:500],
                detected_keywords=sorted(photo_words)[:12],
                engine_used=ocr_engine,
            )

    # 3. Optional Vision API fallback (packaged goods & fresh produce)
    vis = vision.get_provider()
    vis_result = vis.analyze(file.content, file.content_type)
    if vis_result is not None:
        if vis_result.barcode:
            digits = re.sub(r"\D", "", vis_result.barcode)
            if 6 <= len(digits) <= 14:
                page = filtered(barcode=digits)
                if page.items:
                    return schemas.ImageSearchOut(
                        matched_by="BARCODE", message=None, items=page.items, total=page.total,
                        detected_text=vis_result.raw_text[:500] or None,
                        detected_keywords=vis_result.keywords,
                        engine_used=vis_result.engine,
                    )
        combined = " ".join(filter(None, [vis_result.product_name, *vis_result.keywords, vis_result.raw_text]))
        vis_words = set(_words(combined))
        if vis_words:
            items = _rank_items(filtered().items, vis_words, VISION_MATCH_SHARE, 1)
            if items:
                return schemas.ImageSearchOut(
                    matched_by="VISION", message=None, items=items, total=len(items),
                    detected_text=(vis_result.raw_text or vis_result.product_name or "")[:500] or None,
                    detected_keywords=vis_result.keywords,
                    engine_used=vis_result.engine,
                )
        return schemas.ImageSearchOut(
            matched_by=None, message=NOT_FOUND_MESSAGE, items=[], total=0,
            detected_text=(vis_result.raw_text or vis_result.product_name or "")[:500] or None,
            detected_keywords=vis_result.keywords,
            engine_used=vis_result.engine,
        )

    return schemas.ImageSearchOut(
        matched_by=None, message=NOT_FOUND_MESSAGE, items=[], total=0,
        detected_text=detected_text[:500] if detected_text else None,
        detected_keywords=sorted(photo_words)[:12] if photo_words else [],
        engine_used=ocr_engine,
    )
