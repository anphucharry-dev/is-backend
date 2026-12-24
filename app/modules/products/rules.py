"""Product rules that span several tables (ERD §8; Decisions 2026-12-15). M3 (search) and M5
(order confirmation) reuse purchase_blocks / is_purchasable; do not copy these checks elsewhere."""

from datetime import date

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models import (
    AvoidItem,
    Batch,
    Document,
    DocumentType,
    Product,
    ProductVersion,
    RequiredDocument,
    Seller,
    StockReservation,
    VersionAvoidStatus,
    VersionDecision,
    VersionDocument,
)
from app.models.enums import (
    AppliesTo,
    AvoidStatus,
    CheckStatus,
    DietType,
    ReservationStatus,
    ReviewStatus,
    SellingStatus,
    VersionDecisionType,
)
from app.modules.sellers import rules as seller_rules

# --- batches ---------------------------------------------------------------------------------

def reserved_quantities(session: Session, batch_ids: list[int]) -> dict[int, int]:
    """RESERVED quantity per batch (STOCK_RESERVATION, written from M4 on)."""
    if not batch_ids:
        return {}
    rows = session.execute(
        select(StockReservation.batch_id, func.coalesce(func.sum(StockReservation.quantity), 0))
        .where(StockReservation.batch_id.in_(batch_ids), StockReservation.status == ReservationStatus.RESERVED.value)
        .group_by(StockReservation.batch_id)
    ).all()
    return {b: int(q) for b, q in rows}


def lock_batches(session: Session, batch_ids: list[int]) -> list[Batch]:
    """The BATCH rows locked in ascending batch_id and read again after the lock. Checkout, delivery, the shop's own edit
    and the stock correction all lock batches here: one order everywhere, and never a quantity read before the wait."""
    if not batch_ids:
        return []
    return list(session.scalars(select(Batch).where(Batch.batch_id.in_(batch_ids)).order_by(Batch.batch_id).with_for_update()
                                .execution_options(populate_existing=True)))


def batches_with_reserved(session: Session, product_id: int) -> list[tuple[Batch, int]]:
    """Every batch of the product with its RESERVED quantity, in one statement: read apart, a delivery committed in between
    would show the goods as neither reserved nor gone, and the available quantity would jump up."""
    held = (select(func.coalesce(func.sum(StockReservation.quantity), 0))
            .where(StockReservation.batch_id == Batch.batch_id, StockReservation.status == ReservationStatus.RESERVED.value)
            .correlate(Batch).scalar_subquery())
    return [(b, int(r)) for b, r in session.execute(select(Batch, held).where(Batch.product_id == product_id).order_by(Batch.batch_id)
                                                    .execution_options(populate_existing=True))]


def is_expired(batch: Batch, today: date) -> bool:
    return batch.expiry_date < today


def available(batch: Batch, reserved: int) -> int:
    """Available = quantity_on_hand − RESERVED, never below zero (§8)."""
    return max(batch.quantity_on_hand - reserved, 0)


def is_sellable(batch: Batch, reserved: int, today: date) -> bool:
    """UC04 alt flow: expired or locked batches are excluded from the sellable quantity."""
    return not batch.is_locked and not is_expired(batch, today) and available(batch, reserved) > 0


def correction_blocks(session: Session, batch_ids: list[int]) -> dict[int, str]:
    """Why the code and expiry date of a batch are fixed: RESERVED (an open order holds stock of it) or ORDERED (an order line
    was ever filled from it; order lines reach a batch only through STOCK_RESERVATION). Batches left out are untouched."""
    blocks: dict[int, str] = {}
    if batch_ids:
        for batch_id, status in session.execute(select(StockReservation.batch_id, StockReservation.status).distinct()
                                                .where(StockReservation.batch_id.in_(batch_ids))):
            if status == ReservationStatus.RESERVED.value or batch_id not in blocks:
                blocks[batch_id] = "RESERVED" if status == ReservationStatus.RESERVED.value else "ORDERED"
    return blocks


def sellable_quantity(session: Session, product_id: int, today: date) -> int:
    return sum(available(b, r) for b, r in batches_with_reserved(session, product_id) if is_sellable(b, r, today))


# --- versions --------------------------------------------------------------------------------

def latest_submitted_version(session: Session, product_id: int) -> ProductVersion | None:
    """The highest version_no with submitted_at set (§8)."""
    return session.scalars(
        select(ProductVersion).where(ProductVersion.product_id == product_id, ProductVersion.submitted_at.is_not(None))
        .order_by(ProductVersion.version_no.desc()).limit(1)
    ).first()


def latest_version(session: Session, product_id: int) -> ProductVersion:
    return session.scalars(select(ProductVersion).where(ProductVersion.product_id == product_id)
                           .order_by(ProductVersion.version_no.desc()).limit(1)).one()


def category_lock(session: Session, product_id: int) -> str | None:
    """#26: APPROVED once any version was ever approved, PENDING while a moderator is looking at one, else None (may change)."""
    approved = session.scalar(
        select(ProductVersion.version_id).outerjoin(VersionDecision, VersionDecision.version_id == ProductVersion.version_id)
        .where(ProductVersion.product_id == product_id,
               or_(ProductVersion.review_status == ReviewStatus.APPROVED.value,
                   VersionDecision.decision_type == VersionDecisionType.APPROVE.value)).limit(1))
    if approved is not None:
        return "APPROVED"
    pending = session.scalar(select(ProductVersion.version_id).where(
        ProductVersion.product_id == product_id, ProductVersion.review_status == ReviewStatus.PENDING.value).limit(1))
    return "PENDING" if pending is not None else None


def category_granted(session: Session, seller_id: int, category_id: int) -> bool:
    return any(c.category_id == category_id for c in seller_rules.granted_categories(session, seller_id))


def purchase_blocks(session: Session, product: Product, today: date) -> list[str]:
    """Why a product cannot be bought now; empty means purchasable (ERD §8 "Purchasable product")."""
    blocks = []
    seller = session.get(Seller, product.seller_id)
    if seller.selling_status != SellingStatus.ACTIVE.value:
        blocks.append("SELLER_NOT_ACTIVE")
    if not category_granted(session, product.seller_id, product.category_id):
        blocks.append("CATEGORY_NOT_GRANTED")
    if product.seller_hidden:
        blocks.append("SELLER_HIDDEN")
    if product.staff_hidden:
        blocks.append("STAFF_HIDDEN")
    latest = latest_submitted_version(session, product.product_id)
    if latest is None or latest.review_status != ReviewStatus.APPROVED.value:
        blocks.append("LATEST_VERSION_NOT_APPROVED")
    if sellable_quantity(session, product.product_id, today) <= 0:
        blocks.append("NO_SELLABLE_BATCH")
    return blocks


def is_purchasable(session: Session, product: Product, today: date) -> bool:
    return not purchase_blocks(session, product, today)


# --- documents and declarations --------------------------------------------------------------

def mandatory_product_doc_types(session: Session, category_id: int) -> list[DocumentType]:
    return list(session.scalars(
        select(DocumentType).join(RequiredDocument, RequiredDocument.doc_type_id == DocumentType.doc_type_id)
        .where(RequiredDocument.category_id == category_id, RequiredDocument.is_mandatory.is_(True),
               DocumentType.applies_to == AppliesTo.PRODUCT.value)
        .order_by(DocumentType.doc_type_id)
    ))


def _missing_docs(session: Session, version_id: int, category_id: int, today: date, statuses: list[str]) -> list[DocumentType]:
    held = set(session.scalars(
        select(Document.doc_type_id).join(VersionDocument, VersionDocument.document_id == Document.document_id)
        .where(VersionDocument.version_id == version_id, Document.check_status.in_(statuses),
               or_(Document.expiry_date.is_(None), Document.expiry_date >= today))
    ))
    return [t for t in mandatory_product_doc_types(session, category_id) if t.doc_type_id not in held]


def missing_docs_at_submission(session: Session, version_id: int, category_id: int, today: date) -> list[DocumentType]:
    """Mandatory types with no linked document at all (or only invalid / expired ones). Shown to the
    seller; submission is not blocked (Decision A)."""
    return _missing_docs(session, version_id, category_id, today, [CheckStatus.VALID.value, CheckStatus.UNCHECKED.value])


def missing_docs_for_approval(session: Session, version_id: int, category_id: int, today: date) -> list[DocumentType]:
    """Mandatory types without a linked VALID, unexpired document (blocks APPROVE, §8)."""
    return _missing_docs(session, version_id, category_id, today, [CheckStatus.VALID.value])


def document_needs(session: Session, version_id: int, category_id: int, today: date) -> list[tuple[DocumentType, str]]:
    """Mandatory papers of a version that block APPROVE, each with its state (seller_rules.need_state)."""
    return [(t, seller_rules.need_state(list(session.scalars(
        select(Document).join(VersionDocument, VersionDocument.document_id == Document.document_id)
        .where(VersionDocument.version_id == version_id, Document.doc_type_id == t.doc_type_id))), today))
        for t in missing_docs_for_approval(session, version_id, category_id, today)]


def missing_avoid_items(session: Session, version_id: int) -> list[AvoidItem]:
    """Active mandatory AVOID_ITEMs the version has not declared (blocks submission, §8)."""
    declared = set(session.scalars(select(VersionAvoidStatus.avoid_item_id).where(VersionAvoidStatus.version_id == version_id)))
    items = session.scalars(select(AvoidItem).where(AvoidItem.is_active.is_(True), AvoidItem.is_mandatory.is_(True))
                            .order_by(AvoidItem.avoid_item_id)).all()
    return [i for i in items if i.avoid_item_id not in declared]


def animal_items_present(session: Session, version: ProductVersion) -> list[AvoidItem]:
    """For a VEGAN version: animal items declared PRESENT (blocks APPROVE, §8)."""
    if version.diet_type != DietType.VEGAN.value:
        return []
    return list(session.scalars(
        select(AvoidItem).join(VersionAvoidStatus, VersionAvoidStatus.avoid_item_id == AvoidItem.avoid_item_id)
        .where(VersionAvoidStatus.version_id == version.version_id, VersionAvoidStatus.status == AvoidStatus.PRESENT.value,
               AvoidItem.is_animal_product.is_(True))
        .order_by(AvoidItem.avoid_item_id)
    ))
