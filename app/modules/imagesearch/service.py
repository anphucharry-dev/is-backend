"""FR-018 image search (open issue #13): barcode -> visual similarity -> OCR re-rank.

1. A barcode readable in the photo is an exact match on the product barcode (matched_by BARCODE).
2. IMAGE_SEARCH_ENGINE=clip with the model installed: the photo's vector (app/integrations/image_embedding.py) is
   compared with VERSION_IMAGE.image_vector of every buyable product (cosine similarity, best photo per product)
   and the 5 closest products are the candidates.
3. The OCR text of the photo (levelled, sparse-text mode) re-ranks those candidates: a candidate whose name is read
   in the photo moves up. Candidates are returned when the best one is visually close enough, or close enough and
   confirmed by its name in the photo (matched_by VISUAL, best first, with their scores).
4. Otherwise the OCR words are matched against every product name (matched_by TEXT), as at the basic level.
5. Optional Vision API (VISION_PROVIDER=gemini, off by default; it sends the photo to Google), then "not found".
Every step goes through catalog.search, so purchasability and the diet / avoid filters are those of the text search.
IMAGE_SEARCH_ENGINE=basic, or no model weights, skips steps 2-3.
"""

import difflib
import io
import re
import unicodedata
from dataclasses import dataclass

import numpy as np
import zxingcpp
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import Invalid
from app.integrations import image_embedding, ocr, vision
from app.models import ProductVersion, VersionImage
from app.models.enums import ReviewStatus
from app.modules.products import catalog, schemas
from app.shared.storage import IncomingFile

NOT_FOUND_MESSAGE = "Không tìm thấy sản phẩm phù hợp với ảnh. Hãy thử chụp rõ nhãn hoặc mã vạch hơn."
MAX_PIXELS = 30_000_000
MATCH_SHARE = 0.6
VISION_MATCH_SHARE = 0.4
FUZZY_CUTOFF = 0.8
SPARSE_TEXT = 11  # Tesseract --psm 11: find as much text as possible, in no particular order
VISUAL_TOP = 5  # candidates kept from the visual step
VISUAL_ACCEPT = 0.62  # cosine similarity at which the closest product is accepted on its look alone
VISUAL_SURE = 0.72  # this close and SURE_MARGIN ahead: no OCR needed (saves ~1 s)
SURE_MARGIN = 0.05
VISUAL_FLOOR = 0.50  # below this nothing is offered, even with its name read in the photo
TEXT_WEIGHT = 0.10  # how much a name read in the photo adds to a candidate's score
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


@dataclass
class Candidate:
    item: schemas.CatalogItem
    visual: float
    text_share: float = 0.0
    text_ok: bool = False

    @property
    def score(self) -> float:
        return self.visual + (TEXT_WEIGHT * self.text_share if self.text_ok else 0.0)


def visual_similarity(session: Session, embedder: image_embedding.Embedder, image: Image.Image,
                      product_ids: list[int]) -> dict[int, float]:
    """Cosine similarity between the photo and each product's closest approved photo. Products with no vector
    yet are left out."""
    if not product_ids:
        return {}
    rows = session.execute(
        select(ProductVersion.product_id, VersionImage.image_vector)
        .join(VersionImage, VersionImage.version_id == ProductVersion.version_id)
        .where(ProductVersion.review_status == ReviewStatus.APPROVED.value, ProductVersion.product_id.in_(product_ids),
               VersionImage.image_vector.is_not(None))).all()
    stored = [(pid, image_embedding.from_bytes(blob)) for pid, blob in rows]
    stored = [(pid, vec) for pid, vec in stored if vec is not None]
    if not stored:
        return {}
    sims = np.stack([vec for _, vec in stored]) @ embedder.embed(image)
    best: dict[int, float] = {}
    for (pid, _), sim in zip(stored, sims.tolist(), strict=True):
        best[pid] = max(best.get(pid, -1.0), sim)
    return best


def top_candidates(items: list[schemas.CatalogItem], similarity: dict[int, float]) -> list[Candidate]:
    """The VISUAL_TOP closest products, best first."""
    by_id = {item.product_id: item for item in items}
    ranked = sorted(similarity, key=lambda pid: (-similarity[pid], pid))[:VISUAL_TOP]
    return [Candidate(item=by_id[pid], visual=similarity[pid]) for pid in ranked]


def rerank(candidates: list[Candidate], photo_words: set[str]) -> list[Candidate]:
    """Candidates whose name is read in the photo (same rule as the TEXT step) move up."""
    for c in candidates:
        share, hits = name_score(c.item.product_name, photo_words) if photo_words else (0.0, 0)
        c.text_share = share
        c.text_ok = share >= MATCH_SHARE and hits >= min(2, max(1, len(_words(c.item.product_name))))
    return sorted(candidates, key=lambda c: (-c.score, c.item.product_id))


def lead(candidates: list[Candidate], top: Candidate) -> float:
    """How much closer top is than the visually closest other candidate."""
    others = [c.visual for c in candidates if c is not top]
    return top.visual - max(others) if others else top.visual


def sure(candidates: list[Candidate]) -> bool:
    """The closest product is unmistakable: OCR could not change the answer."""
    return bool(candidates) and candidates[0].visual >= VISUAL_SURE and lead(candidates, candidates[0]) >= SURE_MARGIN


def confident(candidates: list[Candidate]) -> list[Candidate]:
    """What to offer the buyer: nothing unless the best candidate is close enough and its name is read in the photo,
    or visually close enough on its own. Then every candidate above VISUAL_FLOOR, best first."""
    if not candidates:
        return []
    top = candidates[0]
    if (top.text_ok and top.visual >= VISUAL_FLOOR) or top.visual >= VISUAL_ACCEPT:
        return [c for c in candidates if c.visual >= VISUAL_FLOOR or c.text_ok]
    return []


def warm_up(session: Session) -> None:
    """Load the image model now instead of on the first search (scripts, benchmarks)."""
    image_embedding.get_embedder()


def search(session: Session, file: IncomingFile, *, diet: str | None, avoid: list[int]) -> schemas.ImageSearchOut:
    catalog.check_avoid_items(session, avoid)
    image = _open(file)
    buyable: list[schemas.CatalogItem] | None = None

    def filtered(barcode: str | None = None) -> schemas.CatalogPage:
        return catalog.search(session, q=None, barcode=barcode, category_id=None, diet=diet, avoid=avoid,
                              sort="relevance", page=1, page_size=100_000)

    def all_buyable() -> list[schemas.CatalogItem]:
        nonlocal buyable
        if buyable is None:
            buyable = filtered().items
        return buyable

    # 1. Exact barcode match
    for code in barcodes(image):
        page = filtered(barcode=code)
        if page.items:
            return schemas.ImageSearchOut(
                matched_by="BARCODE", message=None, items=page.items, total=page.total,
                detected_keywords=[code], engine_used="barcode",
            )

    # 2. Visual similarity -> 3. OCR re-rank
    embedder = image_embedding.get_embedder()
    similarity = (visual_similarity(session, embedder, image, [i.product_id for i in all_buyable()])
                  if embedder is not None else {})
    candidates = top_candidates(all_buyable(), similarity)
    if sure(candidates):
        detected_text, ocr_engine = "", "skipped"
    else:
        detected_text, ocr_engine = _text_of(file, image)
    photo_words = set(_words(detected_text))
    offered = confident(rerank(candidates, photo_words))
    if offered:
        return schemas.ImageSearchOut(
            matched_by="VISUAL", message=None, items=[c.item for c in offered], total=len(offered),
            scores=[round(c.score, 3) for c in offered],
            detected_text=detected_text[:500] or None, detected_keywords=sorted(photo_words)[:12],
            engine_used=embedder.name if ocr_engine == "skipped" else f"{embedder.name}+{ocr_engine}",
        )

    # 4. OCR text match over the whole catalogue (the basic level). A product the visual step could judge must
    #    also look somewhat alike: a label in the shared design with a similar name is not enough.
    if photo_words:
        pool = [i for i in all_buyable() if similarity.get(i.product_id, VISUAL_FLOOR) >= VISUAL_FLOOR]
        items = _rank_items(pool, photo_words, MATCH_SHARE, 2)
        if items:
            return schemas.ImageSearchOut(
                matched_by="TEXT", message=None, items=items, total=len(items),
                detected_text=detected_text[:500],
                detected_keywords=sorted(photo_words)[:12],
                engine_used=ocr_engine,
            )
    # 5. Optional Vision API fallback (packaged goods & fresh produce)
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
            items = _rank_items(all_buyable(), vis_words, VISION_MATCH_SHARE, 1)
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
