"""FR-018 image search (open issue #13): exact product + similar products (Shopee-style).

Exact ("Đúng sản phẩm này", items / matched_by):
1. A barcode readable in the photo is an exact match on the product barcode (matched_by BARCODE).
2. Otherwise the OCR words of the photo (levelled, sparse-text mode) are matched against every product name
   (matched_by TEXT).
3. Optional Vision API (VISION_PROVIDER=gemini, off by default; it sends the photo to Google).
Similar ("Sản phẩm tương tự", similar): IMAGE_SEARCH_ENGINE=clip with the model downloaded, up to 8 products whose
product photos and type look like the photo, above a relevance floor, exact matches left out
(app/modules/imagesearch/similar.py). Both lists can be filled at once; "not found" only when both are empty.
Everything goes through catalog.search, so purchasability and the diet / avoid filters are those of the text search.
"""

import difflib
import io
import re
import unicodedata

import numpy as np
import zxingcpp
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy.orm import Session

from app.core.errors import Invalid
from app.integrations import image_embedding, ocr, vision
from app.modules.imagesearch.similar import similar_products
from app.modules.products import catalog, schemas
from app.shared.storage import IncomingFile

NOT_FOUND_MESSAGE = "Không tìm thấy sản phẩm tương tự. Hãy thử chụp rõ sản phẩm, nhãn hoặc mã vạch hơn."
MAX_PIXELS = 30_000_000
MATCH_SHARE = 0.6
VISION_MATCH_SHARE = 0.4
FUZZY_CUTOFF = 0.8
SPARSE_TEXT = 11  # Tesseract --psm 11: find as much text as possible, in no particular order
SUFFIX = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}


def open_photo(file: IncomingFile) -> Image.Image:
    try:
        image = Image.open(io.BytesIO(file.content))
        if image.width * image.height > MAX_PIXELS:
            raise Invalid("BAD_IMAGE", "Ảnh quá lớn, hãy chụp lại với độ phân giải thấp hơn.")
        image = ImageOps.exif_transpose(image)
        image.load()
        return image
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise Invalid("BAD_IMAGE", "Không đọc được ảnh, hãy thử ảnh khác.") from exc


def deskew_angle(image: Image.Image) -> float:
    """Degrees to rotate the photo so the label's text lines are level (webcam shots are often tilted up to ~15°).
    Projection profile: the angle whose row-by-row dark-pixel counts change most sharply. ~20 ms on a small copy."""
    small = ImageOps.autocontrast(image.convert("L"))
    small.thumbnail((400, 400))
    best_angle, best_score = 0.0, -1.0
    for angle in range(-16, 17):
        rows = np.asarray(small.rotate(angle, resample=Image.Resampling.BILINEAR, fillcolor=255), dtype=np.float32)
        profile = np.diff((rows < 110).sum(axis=1).astype(np.float32))
        score = float((profile * profile).sum())
        if score > best_score:
            best_angle, best_score = float(angle), score
    return best_angle


def level(image: Image.Image) -> Image.Image:
    """Grayscale, deskewed, contrast stretched and upscaled up to 2x (a 640x480 frame has small text)."""
    gray = ImageOps.autocontrast(image.convert("L"))
    angle = deskew_angle(gray)
    if angle:
        gray = gray.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=255)
    w, h = gray.size
    scale = min(2.0, 1600.0 / max(w, h, 1))
    if scale > 1.05:
        gray = gray.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)
    return gray


def preprocess_for_ocr(image: Image.Image) -> bytes:
    """The levelled photo as PNG bytes for the OCR engine."""
    buf = io.BytesIO()
    level(image).save(buf, format="PNG")
    return buf.getvalue()


def barcodes(image: Image.Image) -> list[str]:
    """Product codes readable in the photo (digits only), most plausible first. A tilted or small code is
    tried again on the levelled, upscaled photo."""
    found: list[str] = []
    codes = zxingcpp.read_barcodes(image)
    if not codes:
        codes = zxingcpp.read_barcodes(level(image))
    for code in codes:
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
    """OCR of the levelled photo (sparse-text mode); the photo as sent is read too when that finds fewer words."""
    engine = ocr.get_engine(page_mode=SPARSE_TEXT)
    if engine.name == "none":
        return "", "none"
    pre_result = engine.read(preprocess_for_ocr(image), ".png")
    pre_text = pre_result.text if pre_result is not None else ""
    if len(_words(pre_text)) >= 3:
        return pre_text, f"{engine.name}+preprocess"
    raw_result = engine.read(file.content, SUFFIX.get(file.content_type, ".png"))
    raw_text = raw_result.text if raw_result is not None else ""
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
    image = open_photo(file)
    buyable: list[schemas.CatalogItem] | None = None

    def filtered(barcode: str | None = None) -> schemas.CatalogPage:
        return catalog.search(session, q=None, barcode=barcode, category_id=None, diet=diet, avoid=avoid,
                              sort="relevance", page=1, page_size=100_000)

    def all_buyable() -> list[schemas.CatalogItem]:
        nonlocal buyable
        if buyable is None:
            buyable = filtered().items
        return buyable

    exact, matched_by, detected_text, keywords, engine = _exact(file, image, filtered, all_buyable)
    similar: list[schemas.SimilarItem] = []
    embedder = image_embedding.get_embedder()
    if embedder is not None:
        similar = similar_products(session, embedder, image, all_buyable(), {i.product_id for i in exact})
        engine = f"{embedder.name}+{engine}"
    return schemas.ImageSearchOut(
        matched_by=matched_by, message=None if exact or similar else NOT_FOUND_MESSAGE,
        items=exact, total=len(exact), similar=similar,
        detected_text=(detected_text or "")[:500] or None, detected_keywords=keywords, engine_used=engine,
    )


def _exact(file: IncomingFile, image: Image.Image, filtered, all_buyable):
    """(items, matched_by, detected_text, keywords, engine) of the exact steps: barcode, OCR text, Vision API."""
    for code in barcodes(image):
        page = filtered(barcode=code)
        if page.items:
            return page.items, "BARCODE", None, [code], "barcode"

    detected_text, ocr_engine = _text_of(file, image)
    photo_words = set(_words(detected_text))
    keywords = sorted(photo_words)[:12]
    if photo_words:
        items = _rank_items(all_buyable(), photo_words, MATCH_SHARE, 2)
        if items:
            return items, "TEXT", detected_text, keywords, ocr_engine

    vis_result = vision.get_provider().analyze(file.content, file.content_type)
    if vis_result is not None:
        text = vis_result.raw_text or vis_result.product_name or ""
        if vis_result.barcode:
            digits = re.sub(r"\D", "", vis_result.barcode)
            if 6 <= len(digits) <= 14:
                page = filtered(barcode=digits)
                if page.items:
                    return page.items, "BARCODE", vis_result.raw_text, vis_result.keywords, vis_result.engine
        combined = " ".join(filter(None, [vis_result.product_name, *vis_result.keywords, vis_result.raw_text]))
        vis_words = set(_words(combined))
        if vis_words:
            items = _rank_items(all_buyable(), vis_words, VISION_MATCH_SHARE, 1)
            if items:
                return items, "VISION", text, vis_result.keywords, vis_result.engine
        return [], None, text, vis_result.keywords, vis_result.engine
    return [], None, detected_text, keywords, ocr_engine
