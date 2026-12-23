"""VERSION_IMAGE.image_vector (FR-018 visual similarity, open issue #13).

A vector is computed for every photo of an APPROVED version (the FRONT / INGREDIENTS labels and the product photo):
when the moderator approves a version, by the demo loader (which goes through that approval), and by
`python -m app.cli rebuild-image-vectors`. Without the model (IMAGE_SEARCH_ENGINE=basic or no weights) vectors
stay NULL and the image search uses barcode + OCR only."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.integrations import image_embedding
from app.models import ProductVersion, VersionImage
from app.models.enums import ReviewStatus
from app.shared import storage


def _fill(session: Session, images: list[VersionImage]) -> tuple[int, int]:
    done = failed = 0
    for image in images:
        try:
            path, _ = storage.resolve(image.file_url)
        except Exception:  # file missing on this machine: leave the vector NULL
            failed += 1
            continue
        vector = image_embedding.embed_file(path)
        if vector is None:
            failed += 1
            continue
        image.image_vector = vector
        done += 1
    session.flush()
    return done, failed


def fill_version(session: Session, version_id: int) -> int:
    """Vectors for the photos of one version that have none yet. No model: nothing happens. Returns how many."""
    if image_embedding.get_embedder() is None:
        return 0
    images = session.scalars(select(VersionImage).where(VersionImage.version_id == version_id,
                                                        VersionImage.image_vector.is_(None))).all()
    return _fill(session, list(images))[0]


def rebuild(session: Session, everything: bool = False) -> tuple[int, int]:
    """(computed, failed) for the photos of every APPROVED version; only the missing ones unless everything=True."""
    if image_embedding.get_embedder() is None:
        raise RuntimeError("Chưa có mô hình ảnh: đặt IMAGE_SEARCH_ENGINE=clip và chạy python -m app.cli download-image-model")
    stmt = (select(VersionImage).join(ProductVersion, ProductVersion.version_id == VersionImage.version_id)
            .where(ProductVersion.review_status == ReviewStatus.APPROVED.value).order_by(VersionImage.image_id))
    if not everything:
        stmt = stmt.where(VersionImage.image_vector.is_(None))
    return _fill(session, list(session.scalars(stmt).all()))
