"""UC02 moderator side (AD01): queue, version detail with OCR and warnings, decision.

Before applying any outcome the marketplace re-checks the current version and the moderator's
rights, then records the decision with moderator, time and reason (AD01). APPROVE also re-checks
the shop and the category (#29), the mandatory product documents and the vegan rule (§8)."""

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.errors import Conflict, NotFound
from app.models import AuditLog, Category, Product, ProductVersion, Seller, VersionDecision
from app.models.enums import ReviewStatus, SellingStatus, VersionDecisionType
from app.modules.imagesearch import vectors
from app.modules.products import field_checks, review_notes, rules, schemas
from app.modules.products.service import lock_product, version_out
from app.modules.sellers.schemas import CategoryRef, DocumentNeed
from app.shared.audit import Actor, record
from app.shared.notify import notify
from app.shared.permissions import require_permission

PERMISSION = "PRODUCT_REVIEW"
_RESULT = {"APPROVE": ReviewStatus.APPROVED, "REQUEST_MORE": ReviewStatus.NEED_MORE, "REJECT": ReviewStatus.REJECTED}
_MESSAGES = {
    "SELLER_NOT_ACTIVE": "Shop chưa được quyền bán (trạng thái khác ACTIVE).",
    "CATEGORY_NOT_GRANTED": "Danh mục của sản phẩm chưa được cấp trong phạm vi bán hiện tại của shop.",
    "MISSING_MANDATORY_DOCUMENTS": "Phiên bản chưa có đủ giấy tờ bắt buộc hợp lệ, còn hạn của danh mục.",
    "VEGAN_ANIMAL_PRESENT": "Sản phẩm khai thuần chay nhưng có nguyên liệu động vật ở trạng thái PRESENT.",
}


def approval_blocks(session: Session, version: ProductVersion, product: Product) -> list[tuple[str, Any]]:
    """(error code, details) APPROVE would fail with now, in the order they are checked."""
    blocks: list[tuple[str, Any]] = []
    seller = session.get(Seller, product.seller_id)
    if seller.selling_status != SellingStatus.ACTIVE.value:
        blocks.append(("SELLER_NOT_ACTIVE", {"selling_status": seller.selling_status}))
    if not rules.category_granted(session, product.seller_id, product.category_id):
        blocks.append(("CATEGORY_NOT_GRANTED", {"category_id": product.category_id}))
    missing = rules.missing_docs_for_approval(session, version.version_id, product.category_id, clock.today())
    if missing:
        blocks.append(("MISSING_MANDATORY_DOCUMENTS", [{"doc_type_id": t.doc_type_id, "type_name": t.type_name} for t in missing]))
    present = rules.animal_items_present(session, version)
    if present:
        blocks.append(("VEGAN_ANIMAL_PRESENT", [{"avoid_item_id": i.avoid_item_id, "item_name": i.item_name} for i in present]))
    return blocks


def _seller_ref(s: Seller) -> schemas.SellerRef:
    return schemas.SellerRef(seller_id=s.seller_id, shop_name=s.shop_name, selling_status=s.selling_status)


def queue(session: Session, actor: Actor, status: str) -> list[schemas.ReviewQueueItem]:
    require_permission(session, actor.id, PERMISSION)
    rows = session.execute(
        select(ProductVersion, Product, Seller, Category)
        .join(Product, Product.product_id == ProductVersion.product_id)
        .join(Seller, Seller.seller_id == Product.seller_id)
        .join(Category, Category.category_id == Product.category_id)
        .where(ProductVersion.review_status == status)
        .order_by(ProductVersion.submitted_at, ProductVersion.version_id)
    ).all()
    today = clock.today()
    return [schemas.ReviewQueueItem(
        version_id=v.version_id, product_id=v.product_id, version_no=v.version_no, product_name=v.product_name,
        diet_type=v.diet_type, conflict_flag=field_checks.version_label_check(session, v)[0].conflict_flag,
        non_vegetarian_words=field_checks.animal_words(session, v), review_status=v.review_status, submitted_at=v.submitted_at,
        seller=_seller_ref(s), category=CategoryRef(category_id=c.category_id, category_name=c.category_name),
        missing_document_count=len(rules.missing_docs_for_approval(session, v.version_id, p.category_id, today)),
    ) for v, p, s, c in rows]


def _get_submitted(session: Session, version_id: int) -> ProductVersion:
    version = session.get(ProductVersion, version_id)
    if version is None or version.review_status == ReviewStatus.DRAFT.value:  # drafts are the seller's own
        raise NotFound("VERSION_NOT_FOUND", "Không tìm thấy phiên bản sản phẩm.")
    return version


def _withdrawn_at(session: Session, version: ProductVersion) -> datetime | None:
    if version.review_status != ReviewStatus.SUPERSEDED.value:
        return None
    return session.scalar(select(AuditLog.logged_at).where(
        AuditLog.entity_name == "PRODUCT_VERSION", AuditLog.entity_id == str(version.version_id), AuditLog.action == "WITHDRAW"))


def detail(session: Session, actor: Actor, version_id: int) -> schemas.ReviewDetail:
    require_permission(session, actor.id, PERMISSION)
    version = _get_submitted(session, version_id)
    product = session.get(Product, version.product_id)
    seller = session.get(Seller, product.seller_id)
    category = session.get(Category, product.category_id)
    previous = session.scalars(select(ProductVersion.version_id).where(
        ProductVersion.product_id == product.product_id, ProductVersion.review_status == ReviewStatus.APPROVED.value,
        ProductVersion.version_id != version_id)).first()
    blocks = approval_blocks(session, version, product) if version.review_status == ReviewStatus.PENDING.value else []
    return version_out(session, version, schemas.ReviewDetail,
                       seller=_seller_ref(seller),
                       category=CategoryRef(category_id=category.category_id, category_name=category.category_name),
                       current_price=int(product.current_price), approval_blocks=[code for code, _ in blocks],
                       previous_approved_version_id=previous, withdrawn_at=_withdrawn_at(session, version),
                       document_needs=[DocumentNeed(doc_type_id=t.doc_type_id, type_name=t.type_name, state=state) for t, state in
                                       rules.document_needs(session, version_id, product.category_id, clock.today())])


def decide(session: Session, actor: Actor, version_id: int, data: schemas.VersionDecisionIn) -> schemas.ReviewDetail:
    require_permission(session, actor.id, PERMISSION)
    product_id = _get_submitted(session, version_id).product_id
    product = lock_product(session, product_id)
    version = session.scalars(select(ProductVersion).where(ProductVersion.version_id == version_id).with_for_update()
                              .execution_options(populate_existing=True)).one()
    if version.review_status != ReviewStatus.PENDING.value:
        current = session.scalars(select(ProductVersion.version_id).where(
            ProductVersion.product_id == product_id, ProductVersion.review_status == ReviewStatus.PENDING.value)).first()
        details = {"review_status": version.review_status, "current_pending_version_id": current}
        if _withdrawn_at(session, version) is not None:
            raise Conflict("VERSION_WITHDRAWN", "Người bán đã rút lại bản này để sửa nên không cần duyệt nữa.", details)
        raise Conflict("VERSION_NOT_PENDING", "Phiên bản này không còn chờ duyệt; hãy mở phiên bản hiện tại.", details)

    if data.decision == "APPROVE":
        blocks = approval_blocks(session, version, product)
        if blocks:
            code, details = blocks[0]
            raise Conflict(code, _MESSAGES[code], details)
        for old in session.scalars(select(ProductVersion).where(
                ProductVersion.product_id == product_id, ProductVersion.review_status == ReviewStatus.APPROVED.value)).all():
            old.review_status = ReviewStatus.SUPERSEDED.value
            record(session, actor, "PRODUCT_VERSION", old.version_id, "SUPERSEDE", old={"review_status": "APPROVED"},
                   new={"review_status": "SUPERSEDED"}, reason=f"version {version.version_no} approved")

    notes = review_notes.audit_value(session, data.field_notes, product)
    version.review_status = _RESULT[data.decision].value
    if data.decision == "APPROVE":
        vectors.fill_version(session, version_id)  # image search vectors of its photos (no model: stay NULL)
    session.add(VersionDecision(version_id=version_id, staff_id=actor.id, decision_type=VersionDecisionType(data.decision).value,
                                reason=data.reason, decided_at=clock.now()))
    session.flush()
    record(session, actor, "PRODUCT_VERSION", version_id, data.decision, old={"review_status": "PENDING"},
           new={"review_status": version.review_status, **notes}, reason=data.reason)
    notify("SELLER", product.seller_id, "PRODUCT_VERSION_DECIDED",
           {"version_id": version_id, "product_id": product_id, "decision": data.decision, "reason": data.reason})
    return detail(session, actor, version_id)

