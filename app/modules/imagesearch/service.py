"""FR-018 basic image search (open-issue #13: barcode + OCR; no image-vector similarity).

1. A barcode readable in the photo is an exact match on the product's barcode (matched_by BARCODE).
2. Otherwise the photo is read with the OCR adapter and its words are compared with the name of every product a buyer can
   buy (matched_by TEXT). A product matches when most words of its name (ignoring accents and case, tolerating small OCR
   mistakes) appear in the photo.
Both steps go through catalog.search, so purchasability and the diet / avoid filters are exactly those of the text search."""

import difflib
import io
import re
import unicodedata

import zxingcpp
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy.orm import Session

from app.core.errors import Invalid
from app.integrations import ocr
from app.modules.products import catalog, schemas
from app.shared.storage import IncomingFile

NOT_FOUND_MESSAGE = "Không tìm thấy"
MAX_PIXELS = 30_000_000
MATCH_SHARE = 0.6  # share of the product-name words that must be read in the photo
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


def barcodes(image: Image.Image) -> list[str]:
    """Product codes readable in the photo (digits only, as stored on labels), most plausible first."""
    found = []
    for code in zxingcpp.read_barcodes(image):
        text = code.text.strip()
        if text.isdigit() and 6 <= len(text) <= 14 and text not in found:
            found.append(text)
            if len(text) == 12:  # UPC-A is an EAN-13 with a leading zero
                found.append("0" + text)
    return found


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", _fold(text))


def name_score(name: str, photo_words: set[str]) -> tuple[float, int]:
    """(share of the name's words found in the photo, how many). A word is found when it is there or a close misreading."""
    wanted = [w for w in _words(name) if len(w) >= 2]
    if not wanted:
        return 0.0, 0
    hits = sum(1 for w in wanted if w in photo_words or (len(w) >= 4 and difflib.get_close_matches(w, photo_words, n=1, cutoff=FUZZY_CUTOFF)))
    return hits / len(wanted), hits


def _text_of(file: IncomingFile) -> str:
    result = ocr.get_engine().read(file.content, SUFFIX.get(file.content_type, ".png"))
    return result.text if result is not None else ""


def search(session: Session, file: IncomingFile, *, diet: str | None, avoid: list[int]) -> schemas.ImageSearchOut:
    catalog.check_avoid_items(session, avoid)
    image = _open(file)

    def filtered(**kw):
        return catalog.search(session, q=None, barcode=kw.get("barcode"), category_id=None, diet=diet, avoid=avoid,
                              sort="relevance", page=1, page_size=100_000)

    for code in barcodes(image):
        page = filtered(barcode=code)
        if page.items:
            return schemas.ImageSearchOut(matched_by="BARCODE", message=None, items=page.items, total=page.total)

    photo_words = set(_words(_text_of(file)))
    if photo_words:
        scored = []
        for item in filtered().items:
            share, hits = name_score(item.product_name, photo_words)
            if share >= MATCH_SHARE and hits >= min(2, len(_words(item.product_name))):
                scored.append((-share, -hits, item.product_id, item))
        if scored:
            items = [row[3] for row in sorted(scored, key=lambda r: r[:3])]
            return schemas.ImageSearchOut(matched_by="TEXT", message=None, items=items, total=len(items))
    return schemas.ImageSearchOut(matched_by=None, message=NOT_FOUND_MESSAGE, items=[], total=0)
