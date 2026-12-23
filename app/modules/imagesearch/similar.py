"""FR-018 "Sản phẩm tương tự" (open issue #13): products that look like the photo, Shopee-style.

Compared with product PHOTOS only (VERSION_IMAGE face OTHER, approved versions), never with the FRONT / INGREDIENTS
labels, which all share one design. Each product gets

    score = IMAGE_WEIGHT * image + TEXT_WEIGHT * TEXT_SCALE * text

- image: cosine similarity between the photo and the product's closest product photo (max over all of them);
  a product with no product photo uses its text part instead.
- text: cosine similarity between the photo and the CLIP text vector of the product's type ("a photo of soy sauce",
  ...; app/modules/imagesearch/product_types.py), best description of the type. TEXT_SCALE puts it on the same scale
  as image-image similarity (a matching description scores ~0.3, a matching photo ~0.75).
- Products scoring under FLOOR are dropped, so a photo of a car or a face gives nothing.
Weights and floor were chosen on the tuning half of the external Pexels photos (scripts/eval_image_search.py
--external) and reported on the other half. Without the text model only the image part is used, with IMAGE_FLOOR.
"""

import threading

import numpy as np
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.integrations import clip_text, image_embedding
from app.models import ProductVersion, VersionImage
from app.models.enums import ReviewStatus
from app.modules.imagesearch.product_types import TYPES, type_of
from app.modules.products import schemas

MAX_SIMILAR = 8
IMAGE_WEIGHT, TEXT_WEIGHT, TEXT_SCALE = 0.2, 0.8, 2.5
FLOOR = 0.63  # tuned on the tuning half: highest unrelated photo 0.61, lowest food photo 0.64
IMAGE_FLOOR = 0.59  # image part alone (text model missing), tuned the same way
PRODUCT_PHOTO = "OTHER"

_override: dict[str, np.ndarray] | None = None
_lock = threading.Lock()


def set_type_vectors(vectors: dict[str, np.ndarray] | None) -> None:
    """Tests: type key -> (n_descriptions, 512) unit vectors; None goes back to the real text model."""
    global _override
    _override = vectors


def type_vectors() -> dict[str, np.ndarray] | None:
    """type key -> one unit vector per description, or None (engine basic or text model not downloaded)."""
    if _override is not None:
        return _override
    if get_settings().image_search_engine != "clip":
        return None
    flat = clip_text.prototypes({f"{t.key}#{i}": (p,) for t in TYPES for i, p in enumerate(t.prompts)})
    if flat is None:
        return None
    return {t.key: np.stack([flat[f"{t.key}#{i}"] for i in range(len(t.prompts))]) for t in TYPES}


def photo_similarity(session: Session, query: np.ndarray, product_ids: list[int]) -> dict[int, float]:
    """Cosine similarity between the query vector and each product's closest approved product photo."""
    if not product_ids:
        return {}
    rows = session.execute(
        select(ProductVersion.product_id, VersionImage.image_vector)
        .join(VersionImage, VersionImage.version_id == ProductVersion.version_id)
        .where(ProductVersion.review_status == ReviewStatus.APPROVED.value, ProductVersion.product_id.in_(product_ids),
               VersionImage.face == PRODUCT_PHOTO, VersionImage.image_vector.is_not(None))).all()
    best: dict[int, float] = {}
    for pid, blob in rows:
        vec = image_embedding.from_bytes(blob)
        if vec is not None:
            best[pid] = max(best.get(pid, -1.0), float(vec @ query))
    return best


def score_products(session: Session, query: np.ndarray, items: list[schemas.CatalogItem]) -> dict[int, float]:
    """product_id -> score (see the module docstring), before the floor."""
    photos = photo_similarity(session, query, [i.product_id for i in items])
    vectors = type_vectors()
    scores: dict[int, float] = {}
    for item in items:
        image = photos.get(item.product_id)
        key = type_of(item.product_name) if vectors is not None else None
        text = TEXT_SCALE * float((vectors[key] @ query).max()) if key in (vectors or {}) else None
        if text is None:
            if image is not None:
                scores[item.product_id] = image
        else:
            scores[item.product_id] = IMAGE_WEIGHT * (text if image is None else image) + TEXT_WEIGHT * text
    return scores


def floor() -> float:
    return FLOOR if type_vectors() is not None else IMAGE_FLOOR


def similar_products(session: Session, embedder: image_embedding.Embedder, image: Image.Image,
                     items: list[schemas.CatalogItem], exclude: set[int]) -> list[schemas.SimilarItem]:
    """Up to MAX_SIMILAR products above the floor, most similar first, one entry per product."""
    pool = [i for i in items if i.product_id not in exclude]
    scores = score_products(session, embedder.embed(image), pool)
    limit = floor()
    by_id = {i.product_id: i for i in pool}
    ranked = sorted((pid for pid, s in scores.items() if s >= limit), key=lambda pid: (-scores[pid], pid))
    return [schemas.SimilarItem(item=by_id[pid], similarity=round(min(1.0, scores[pid]), 3))
            for pid in ranked[:MAX_SIMILAR]]


def warm_up() -> None:
    """Load the image model and the type vectors now (computes and caches them on first use)."""
    with _lock:
        image_embedding.get_embedder()
        type_vectors()
