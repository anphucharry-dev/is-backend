"""UC02 seller side (drafts, label photos, documents, submission) and UC04 (price, batches).

Lock order everywhere: the PRODUCT row first (SELECT ... FOR UPDATE), then the version or batch.
Holding the product lock is what keeps at most one DRAFT, one PENDING and one APPROVED version
per product (MySQL has no partial unique index)."""

from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import clock
from app.core.errors import Conflict, Forbidden, Invalid, NotFound
from app.integrations import ocr
from app.models import (
    AvoidItem,
    Batch,
    Category,
    Document,
    DocumentType,
    OcrField,
    Product,
    ProductVersion,
    Seller,
    VersionAvoidStatus,
    VersionDecision,
    VersionDocument,
    VersionImage,
)
from app.models.enums import AppliesTo, CheckStatus, ImageFace, ReviewStatus, SellingStatus
from app.modules.products import field_checks, label, review_notes, rules, schemas
from app.modules.sellers.schemas import CategoryRef, DocTypeRef, DocumentOut
from app.shared import storage
from app.shared.audit import Actor, record
from app.shared.notify import notify
from app.shared.storage import IncomingFile

CONTENT_FIELDS = ("product_name", "brand", "manufacturer", "origin", "barcode", "pack_size", "ingredients_text",
                  "warnings_text", "storage_instructions", "diet_type")


# --- guards ----------------------------------------------------------------------------------

def require_writable(seller: Seller) -> None:
    """Decisions 2026-12-15, #28: a SUSPENDED seller may only read."""
    if seller.selling_status == SellingStatus.SUSPENDED.value:
        raise Forbidden("SELLER_SUSPENDED", "Shop đang bị đình chỉ: chỉ được xem, không được thay đổi sản phẩm.")


def _product_not_found() -> NotFound:
    return NotFound("PRODUCT_NOT_FOUND", "Không tìm thấy sản phẩm.")


def lock_product(session: Session, product_id: int) -> Product | None:
    return session.scalars(select(Product).where(Product.product_id == product_id).with_for_update()
                           .execution_options(populate_existing=True)).first()


def _owned_product(session: Session, seller_id: int, product_id: int, lock: bool = False) -> Product:
    product = lock_product(session, product_id) if lock else session.get(Product, product_id)
    if product is None or product.seller_id != seller_id:  # another shop's product looks missing
        raise _product_not_found()
    return product


def _owned_version(session: Session, seller_id: int, version_id: int) -> ProductVersion:
    version = session.get(ProductVersion, version_id)
    if version is None or session.get(Product, version.product_id).seller_id != seller_id:
        raise NotFound("VERSION_NOT_FOUND", "Không tìm thấy phiên bản sản phẩm.")
    return version


def _locked_draft(session: Session, seller: Seller, version_id: int) -> tuple[ProductVersion, Product]:
    require_writable(seller)
    version = _owned_version(session, seller.seller_id, version_id)
    product = lock_product(session, version.product_id)
    session.refresh(version)
    if version.review_status != ReviewStatus.DRAFT.value:
        raise Conflict("VERSION_NOT_DRAFT", "Chỉ sửa hoặc nộp được phiên bản đang là bản nháp.",
                       {"review_status": version.review_status})
    return version, product


def _check_avoid_items(session: Session, statuses: list[schemas.AvoidStatusIn]) -> None:
    ids = [a.avoid_item_id for a in statuses]
    if not ids:
        return
    active = set(session.scalars(select(AvoidItem.avoid_item_id).where(AvoidItem.avoid_item_id.in_(ids),
                                                                       AvoidItem.is_active.is_(True))))
    unknown = [i for i in ids if i not in active]
    if unknown:
        raise Invalid("UNKNOWN_AVOID_ITEM", "Nguyên liệu cần tránh không tồn tại hoặc đã ngừng dùng.", {"avoid_item_ids": unknown})


def _set_avoid_statuses(session: Session, version_id: int, statuses: list[schemas.AvoidStatusIn]) -> None:
    for a in statuses:
        row = session.get(VersionAvoidStatus, (version_id, a.avoid_item_id))
        if row is None:
            session.add(VersionAvoidStatus(version_id=version_id, avoid_item_id=a.avoid_item_id, status=a.status,
                                           label_conflict=False))
        else:
            row.status = a.status
    session.flush()


def refresh_label_check(session: Session, version: ProductVersion) -> field_checks.LabelCheck:
    """Re-compare the OCR text of the photos with the declaration; sets label_conflict and conflict_flag."""
    result, _ = field_checks.version_label_check(session, version)
    conflicting = {c.avoid_item_id for c in result.avoid_conflicts}
    for s in session.scalars(select(VersionAvoidStatus).where(VersionAvoidStatus.version_id == version.version_id)):
        s.label_conflict = s.avoid_item_id in conflicting
    version.conflict_flag = result.conflict_flag
    session.flush()
    return result


# --- output builders -------------------------------------------------------------------------

def _doc_ref(t: DocumentType) -> DocTypeRef:
    return DocTypeRef(doc_type_id=t.doc_type_id, type_name=t.type_name)


def document_out(d: Document, type_name: str) -> DocumentOut:
    return DocumentOut(
        document_id=d.document_id, doc_type_id=d.doc_type_id, type_name=type_name, application_id=d.application_id,
        document_no=d.document_no, issuer=d.issuer, issue_date=d.issue_date, expiry_date=d.expiry_date,
        review_due_date=d.review_due_date, file_url=d.file_url, check_status=d.check_status, checked_at=d.checked_at,
        verify_source=d.verify_source)


def version_summary(v: ProductVersion) -> schemas.VersionSummary:
    return schemas.VersionSummary(version_id=v.version_id, version_no=v.version_no, product_name=v.product_name,
                                  diet_type=v.diet_type, review_status=v.review_status, conflict_flag=v.conflict_flag,
                                  submitted_at=v.submitted_at)


def version_out(session: Session, version: ProductVersion, model: type[schemas.VersionOut] = schemas.VersionOut,
                **extra) -> schemas.VersionOut:
    product = session.get(Product, version.product_id)
    today = clock.today()
    avoid = session.execute(
        select(VersionAvoidStatus, AvoidItem).join(AvoidItem, AvoidItem.avoid_item_id == VersionAvoidStatus.avoid_item_id)
        .where(VersionAvoidStatus.version_id == version.version_id).order_by(AvoidItem.avoid_item_id)
    ).all()
    images = []
    for img in session.scalars(select(VersionImage).where(VersionImage.version_id == version.version_id)
                               .order_by(VersionImage.image_id)):
        fields = session.scalars(select(OcrField).where(OcrField.image_id == img.image_id).order_by(OcrField.field_id)).all()
        images.append(schemas.ImageOut(
            image_id=img.image_id, face=img.face, file_url=img.file_url, ocr_text=img.ocr_text, uploaded_at=img.uploaded_at,
            ocr_fields=[schemas.OcrFieldOut(field_name=f.field_name, read_value=f.read_value, read_status=f.read_status,
                                            confidence=f.confidence, box_x=f.box_x, box_y=f.box_y, box_w=f.box_w,
                                            box_h=f.box_h) for f in fields]))
    docs = session.execute(
        select(Document, DocumentType.type_name).join(VersionDocument, VersionDocument.document_id == Document.document_id)
        .join(DocumentType, DocumentType.doc_type_id == Document.doc_type_id)
        .where(VersionDocument.version_id == version.version_id).order_by(Document.document_id)
    ).all()
    reasons = rules.seller_rules.check_reasons(session, [d for d, _ in docs])
    decisions = session.scalars(select(VersionDecision).where(VersionDecision.version_id == version.version_id)
                                .order_by(VersionDecision.decision_id)).all()
    # Read again now, not taken from the stored flags: those were set by the reading of the day the version was saved.
    check, readings = field_checks.version_label_check(session, version)
    conflicting = {c.avoid_item_id for c in check.avoid_conflicts}
    return model(
        **{**version_summary(version).model_dump(), "conflict_flag": check.conflict_flag},
        product_id=version.product_id,
        **{f: getattr(version, f) for f in CONTENT_FIELDS if f not in ("product_name", "diet_type")},
        avoid_statuses=[schemas.AvoidStatusOut(avoid_item_id=i.avoid_item_id, item_name=i.item_name,
                                               is_animal_product=i.is_animal_product, status=s.status,
                                               label_conflict=i.avoid_item_id in conflicting,
                                               label_reading=readings[i.avoid_item_id][0],
                                               label_words=readings[i.avoid_item_id][1]) for s, i in avoid],
        images=images,
        documents=[document_out(d, name).model_copy(update={"check_reason": reasons.get(d.document_id)}) for d, name in docs],
        decisions=[schemas.VersionDecisionOut(decision_type=d.decision_type, reason=d.reason, decided_at=d.decided_at)
                   for d in decisions],
        label_check=schemas.LabelCheckOut(
            conflict_flag=check.conflict_flag,
            avoid_conflicts=[schemas.AvoidConflictOut(**c.__dict__) for c in check.avoid_conflicts],
            vegetarian_claims=check.vegetarian_claims),
        missing_document_types=[_doc_ref(t) for t in
                                rules.missing_docs_at_submission(session, version.version_id, product.category_id, today)],
        missing_avoid_items=[avoid_item_out(i) for i in rules.missing_avoid_items(session, version.version_id)],
        field_issues=issues_out(field_checks.version_issues(session, version, product)),
        last_review=review_notes.last_review(session, version, product),
        **extra,
    )


def issues_out(issues: list[field_checks.Issue]) -> list[schemas.FieldIssueOut]:
    return [schemas.FieldIssueOut(**i.__dict__) for i in issues]


def avoid_item_out(i: AvoidItem) -> schemas.AvoidItemOut:
    return schemas.AvoidItemOut(avoid_item_id=i.avoid_item_id, item_name=i.item_name, is_animal_product=i.is_animal_product,
                                is_mandatory=i.is_mandatory)


def batch_out(b: Batch, reserved: int, today: date, correction_block: str | None = None) -> schemas.BatchOut:
    sellable = rules.is_sellable(b, reserved, today)
    return schemas.BatchOut(batch_id=b.batch_id, batch_code=b.batch_code, expiry_date=b.expiry_date,
                            quantity_on_hand=b.quantity_on_hand, reserved_quantity=reserved,
                            available_quantity=rules.available(b, reserved), sellable_quantity=rules.available(b, reserved) if sellable else 0,
                            correction_block=correction_block, is_locked=b.is_locked,
                            is_expired=rules.is_expired(b, today), is_sellable=sellable,
                            updated_at=b.updated_at)


def _category_ref(session: Session, category_id: int) -> CategoryRef:
    c = session.get(Category, category_id)
    return CategoryRef(category_id=c.category_id, category_name=c.category_name)


def _thumbnail(session: Session, product_id: int) -> int | None:
    """The newest version that has a photo: its product photo, else its front label."""
    return session.scalars(select(VersionImage.image_id).join(ProductVersion, ProductVersion.version_id == VersionImage.version_id)
                           .where(ProductVersion.product_id == product_id, VersionImage.face.in_(("OTHER", "FRONT")))
                           .order_by(ProductVersion.version_no.desc(), VersionImage.face.desc(), VersionImage.image_id).limit(1)).first()


def product_out(session: Session, product: Product, detail: bool = False) -> schemas.ProductOut:
    today = clock.today()
    approved = session.scalars(select(ProductVersion.version_no).where(
        ProductVersion.product_id == product.product_id, ProductVersion.review_status == ReviewStatus.APPROVED.value)).first()
    blocks = rules.purchase_blocks(session, product, today)
    base = dict(
        product_id=product.product_id, category=_category_ref(session, product.category_id),
        current_price=int(product.current_price), seller_hidden=product.seller_hidden, staff_hidden=product.staff_hidden,
        created_at=product.created_at, latest_version=version_summary(rules.latest_version(session, product.product_id)),
        approved_version_no=approved, available_quantity=rules.sellable_quantity(session, product.product_id, today),
        thumbnail_image_id=_thumbnail(session, product.product_id), is_purchasable=not blocks, purchase_blocks=blocks,
    )
    if not detail:
        return schemas.ProductOut(**base)
    versions = session.scalars(select(ProductVersion).where(ProductVersion.product_id == product.product_id)
                               .order_by(ProductVersion.version_no.desc())).all()
    batches = rules.batches_with_reserved(session, product.product_id)
    fixed = rules.correction_blocks(session, [b.batch_id for b, _ in batches])
    return schemas.ProductDetailOut(**base, category_lock=rules.category_lock(session, product.product_id), versions=[version_summary(v) for v in versions],
                                    batches=[batch_out(b, r, today, fixed.get(b.batch_id)) for b, r in batches])


# --- reads -----------------------------------------------------------------------------------

def list_avoid_items(session: Session) -> list[schemas.AvoidItemOut]:
    items = session.scalars(select(AvoidItem).where(AvoidItem.is_active.is_(True)).order_by(AvoidItem.avoid_item_id))
    return [avoid_item_out(i) for i in items]


def list_products(session: Session, seller: Seller) -> list[schemas.ProductOut]:
    products = session.scalars(select(Product).where(Product.seller_id == seller.seller_id).order_by(Product.product_id.desc()))
    return [product_out(session, p) for p in products]


def get_product(session: Session, seller: Seller, product_id: int) -> schemas.ProductDetailOut:
    return product_out(session, _owned_product(session, seller.seller_id, product_id), detail=True)


def get_version(session: Session, seller: Seller, version_id: int) -> schemas.VersionOut:
    return version_out(session, _owned_version(session, seller.seller_id, version_id))


def check_fields(session: Session, seller: Seller, version_id: int, data: schemas.FieldCheckIn) -> list[schemas.FieldIssueOut]:
    """The field checks on values still being typed. Saves nothing."""
    version = _owned_version(session, seller.seller_id, version_id)
    values = data.model_dump(exclude={"avoid_statuses"})
    return issues_out(field_checks.version_issues(session, version, session.get(Product, version.product_id), values,
                                                  {a.avoid_item_id: a.status for a in data.avoid_statuses}))


# --- UC02: product, drafts -------------------------------------------------------------------

def create_product(session: Session, seller: Seller, data: schemas.ProductCreateIn) -> schemas.ProductDetailOut:
    require_writable(seller)
    if session.get(Category, data.category_id) is None:
        raise Invalid("UNKNOWN_CATEGORY", "Danh mục không tồn tại.", {"category_ids": [data.category_id]})
    _check_avoid_items(session, data.version.avoid_statuses)
    now = clock.now()
    product = Product(seller_id=seller.seller_id, category_id=data.category_id, current_price=data.current_price,
                      seller_hidden=False, staff_hidden=False, created_at=now)
    session.add(product)
    session.flush()
    content = data.version.model_dump(exclude={"avoid_statuses"})
    version = ProductVersion(product_id=product.product_id, version_no=1, conflict_flag=False,
                             review_status=ReviewStatus.DRAFT.value, submitted_at=None, **content)
    session.add(version)
    session.flush()
    _set_avoid_statuses(session, version.version_id, data.version.avoid_statuses)
    refresh_label_check(session, version)
    actor = Actor.seller(seller.seller_id)
    record(session, actor, "PRODUCT", product.product_id, "CREATE",
           new={"category_id": data.category_id, "current_price": data.current_price})
    record(session, actor, "PRODUCT_VERSION", version.version_id, "CREATE_DRAFT", new={"version_no": 1, **content})
    return product_out(session, product, detail=True)


def update_product(session: Session, seller: Seller, product_id: int, data: schemas.ProductPatchIn) -> schemas.ProductDetailOut:
    """UC04 price (no re-review), the seller's own hide / show, and the category while #26 allows it."""
    require_writable(seller)
    product = _owned_product(session, seller.seller_id, product_id, lock=True)
    actor = Actor.seller(seller.seller_id)
    if data.category_id is not None and data.category_id != product.category_id:
        _change_category(session, actor, product, data.category_id)
    if data.current_price is not None and data.current_price != int(product.current_price):
        old = int(product.current_price)
        product.current_price = data.current_price
        record(session, actor, "PRODUCT", product_id, "PRICE_CHANGE", old={"current_price": old},
               new={"current_price": data.current_price})
    if data.seller_hidden is not None and data.seller_hidden != product.seller_hidden:
        product.seller_hidden = data.seller_hidden
        record(session, actor, "PRODUCT", product_id, "SELLER_HIDE" if data.seller_hidden else "SELLER_SHOW",
               old={"seller_hidden": not data.seller_hidden}, new={"seller_hidden": data.seller_hidden})
    session.flush()
    return product_out(session, product, detail=True)


def _change_category(session: Session, actor: Actor, product: Product, category_id: int) -> None:
    """#26, on the locked product. The required papers follow by themselves: they are always read from the product's category."""
    if session.get(Category, category_id) is None:
        raise Invalid("UNKNOWN_CATEGORY", "Danh mục không tồn tại.", {"category_ids": [category_id]})
    lock = rules.category_lock(session, product.product_id)
    if lock == "APPROVED":
        raise Conflict("CATEGORY_LOCKED_APPROVED", "Sản phẩm đã từng được duyệt nên không đổi được ngành hàng. Hãy tạo sản phẩm mới ở đúng ngành hàng.")
    if lock == "PENDING":
        raise Conflict("CATEGORY_LOCKED_PENDING", "Sản phẩm đang chờ duyệt nên chưa đổi được ngành hàng. Hãy bấm “Rút lại để sửa” trước.")
    if not rules.category_granted(session, product.seller_id, category_id):
        raise Conflict("CATEGORY_NOT_GRANTED", "Danh mục của sản phẩm chưa được cấp trong phạm vi bán hiện tại của shop.",
                       {"category_id": category_id})
    record(session, actor, "PRODUCT", product.product_id, "CATEGORY_CHANGE", old={"category_id": product.category_id},
           new={"category_id": category_id})
    product.category_id = category_id


def price_guide(session: Session, category_id: int, product_id: int | None) -> schemas.PriceGuideOut:
    usual = field_checks.usual_price(session, category_id, product_id)
    return schemas.PriceGuideOut(usual_price=usual, warn_above=field_checks.price_limit(usual))


def withdraw(session: Session, seller: Seller, version_id: int) -> schemas.VersionOut:
    """"Rút lại để sửa" (owner's rule 2026-12-24): PENDING -> SUPERSEDED and a new DRAFT copied from it, in one transaction.
    The submitted version itself never changes, so a moderator only approves content they opened. The product lock decides
    the race with review.decide: whoever comes second gets a conflict."""
    require_writable(seller)
    version = _owned_version(session, seller.seller_id, version_id)
    lock_product(session, version.product_id)
    session.refresh(version)
    if version.review_status != ReviewStatus.PENDING.value:
        raise Conflict("VERSION_NOT_WITHDRAWABLE", "Bản này không còn chờ duyệt (đã có kết quả hoặc đã được rút lại) nên không rút lại được.",
                       {"review_status": version.review_status})
    record(session, Actor.seller(seller.seller_id), "PRODUCT_VERSION", version_id, "WITHDRAW", old={"review_status": "PENDING"},
           new={"review_status": "SUPERSEDED", "version_no": version.version_no})
    version.review_status = ReviewStatus.SUPERSEDED.value
    session.flush()
    draft = open_draft(session, seller, version.product_id)
    notify("STAFF", None, "PRODUCT_VERSION_WITHDRAWN", {"version_id": version_id, "product_id": version.product_id})
    return draft


def open_draft(session: Session, seller: Seller, product_id: int) -> schemas.VersionOut:
    """New DRAFT = version_no + 1, copied from the latest version with its photos, OCR results,
    declarations and document links (#27). Editing a submitted version always goes through this (FR-016)."""
    require_writable(seller)
    _owned_product(session, seller.seller_id, product_id, lock=True)
    latest = rules.latest_version(session, product_id)
    if latest.review_status == ReviewStatus.DRAFT.value:
        raise Conflict("DRAFT_EXISTS", "Sản phẩm đã có một bản nháp; hãy sửa bản nháp đó.", {"version_id": latest.version_id})
    now = clock.now()
    draft = ProductVersion(product_id=product_id, version_no=latest.version_no + 1, conflict_flag=False,
                           review_status=ReviewStatus.DRAFT.value, submitted_at=None,
                           **{f: getattr(latest, f) for f in CONTENT_FIELDS})
    session.add(draft)
    session.flush()
    for s in session.scalars(select(VersionAvoidStatus).where(VersionAvoidStatus.version_id == latest.version_id)).all():
        session.add(VersionAvoidStatus(version_id=draft.version_id, avoid_item_id=s.avoid_item_id, status=s.status,
                                       label_conflict=False))
    for img in session.scalars(select(VersionImage).where(VersionImage.version_id == latest.version_id)).all():
        copy = VersionImage(version_id=draft.version_id, face=img.face, file_url=img.file_url, ocr_text=img.ocr_text,
                            image_vector=img.image_vector, uploaded_at=img.uploaded_at)
        session.add(copy)
        session.flush()
        for f in session.scalars(select(OcrField).where(OcrField.image_id == img.image_id)).all():
            session.add(OcrField(image_id=copy.image_id, field_name=f.field_name, read_value=f.read_value,
                                 read_status=f.read_status, confidence=f.confidence, box_x=f.box_x, box_y=f.box_y,
                                 box_w=f.box_w, box_h=f.box_h))
    for link in session.scalars(select(VersionDocument).where(VersionDocument.version_id == latest.version_id)).all():
        session.add(VersionDocument(version_id=draft.version_id, document_id=link.document_id, linked_at=now))
    session.flush()
    refresh_label_check(session, draft)
    record(session, Actor.seller(seller.seller_id), "PRODUCT_VERSION", draft.version_id, "CREATE_DRAFT",
           new={"version_no": draft.version_no, "copied_from_version_id": latest.version_id})
    return version_out(session, draft)


def update_draft(session: Session, seller: Seller, version_id: int, data: schemas.VersionPatchIn) -> schemas.VersionOut:
    version, _ = _locked_draft(session, seller, version_id)
    changes = data.model_dump(exclude_unset=True, exclude={"avoid_statuses"})
    old = {k: getattr(version, k) for k in changes}
    for k, v in changes.items():
        setattr(version, k, v)
    if data.avoid_statuses is not None:
        _check_avoid_items(session, data.avoid_statuses)
        _set_avoid_statuses(session, version.version_id, data.avoid_statuses)
    session.flush()
    refresh_label_check(session, version)
    record(session, Actor.seller(seller.seller_id), "PRODUCT_VERSION", version_id, "EDIT_DRAFT", old=old,
           new={**changes, **({"avoid_statuses": [a.model_dump() for a in data.avoid_statuses]} if data.avoid_statuses else {})})
    return version_out(session, version)


def add_image(session: Session, seller: Seller, version_id: int, face: str, file: IncomingFile) -> schemas.VersionOut:
    require_writable(seller)
    storage.require_image(file)
    _owned_version(session, seller.seller_id, version_id)  # 404 before running OCR
    # OCR runs before taking the lock: it can take seconds and needs no database state.
    result = ocr.get_engine().read(file.content, storage.ALLOWED[file.content_type])
    ocr_text, fields = label.read_fields(face, result)
    version, product = _locked_draft(session, seller, version_id)
    image = VersionImage(version_id=version_id, face=face,
                         file_url=storage.save(file, f"labels/seller-{seller.seller_id}/product-{product.product_id}"),
                         ocr_text=ocr_text, image_vector=None, uploaded_at=clock.now())
    session.add(image)
    session.flush()
    for f in fields:
        box = f.box or (None, None, None, None)
        session.add(OcrField(image_id=image.image_id, field_name=f.field_name.value, read_value=f.read_value,
                             read_status=f.read_status.value, confidence=f.confidence,
                             box_x=box[0], box_y=box[1], box_w=box[2], box_h=box[3]))
    session.flush()
    refresh_label_check(session, version)
    record(session, Actor.seller(seller.seller_id), "PRODUCT_VERSION", version_id, "ADD_IMAGE",
           new={"image_id": image.image_id, "face": face, "ocr_engine": result.engine if result else "none",
                "conflict_flag": version.conflict_flag})
    return version_out(session, version)


def remove_image(session: Session, seller: Seller, version_id: int, image_id: int) -> schemas.VersionOut:
    version, _ = _locked_draft(session, seller, version_id)
    image = session.get(VersionImage, image_id)
    if image is None or image.version_id != version_id:
        raise NotFound("IMAGE_NOT_FOUND", "Không tìm thấy ảnh nhãn.")
    # A DRAFT is not yet evidence of anything; its photo rows may go. The file stays on disk
    # because copied drafts can point to the same file.
    session.execute(delete(OcrField).where(OcrField.image_id == image_id))
    session.delete(image)
    session.flush()
    refresh_label_check(session, version)
    record(session, Actor.seller(seller.seller_id), "PRODUCT_VERSION", version_id, "REMOVE_IMAGE",
           old={"image_id": image_id, "face": image.face, "file_url": image.file_url})
    return version_out(session, version)


def upload_product_document(session: Session, seller: Seller, data: schemas.ProductDocumentIn, file: IncomingFile) -> DocumentOut:
    require_writable(seller)
    dtype = session.get(DocumentType, data.doc_type_id)
    if dtype is None:
        raise Invalid("UNKNOWN_DOCUMENT_TYPE", "Loại giấy tờ không tồn tại.")
    if dtype.applies_to != AppliesTo.PRODUCT.value:
        raise Invalid("WRONG_DOCUMENT_KIND", "Đây là giấy tờ nhà bán; nộp nó trong hồ sơ nhà bán (UC01).")
    if dtype.has_expiry and data.expiry_date is None:
        raise Invalid("EXPIRY_REQUIRED", f"Loại giấy '{dtype.type_name}' cần ngày hết hạn.")
    if data.expiry_date is not None and data.expiry_date < data.issue_date:
        raise Invalid("EXPIRY_BEFORE_ISSUE", "Ngày hết hạn trước ngày cấp.")
    document = Document(seller_id=seller.seller_id, doc_type_id=data.doc_type_id, application_id=None,
                        document_no=data.document_no, issuer=data.issuer, issue_date=data.issue_date,
                        expiry_date=data.expiry_date, review_due_date=data.review_due_date,
                        file_url=storage.save(file, f"documents/seller-{seller.seller_id}"),
                        check_status=CheckStatus.UNCHECKED.value, uploaded_at=clock.now())
    session.add(document)
    session.flush()
    record(session, Actor.seller(seller.seller_id), "DOCUMENT", document.document_id, "UPLOAD",
           new={"doc_type_id": data.doc_type_id, "applies_to": "PRODUCT"})
    notify("STAFF", None, "PRODUCT_DOCUMENT_UPLOADED", {"document_id": document.document_id, "seller_id": seller.seller_id})
    return document_out(document, dtype.type_name)


def link_documents(session: Session, seller: Seller, version_id: int, data: schemas.VersionDocumentsIn) -> schemas.VersionOut:
    version, _ = _locked_draft(session, seller, version_id)
    wanted = list(dict.fromkeys(data.document_ids))
    for document_id in wanted:
        document = session.get(Document, document_id)
        if document is None or document.seller_id != seller.seller_id:
            raise NotFound("DOCUMENT_NOT_FOUND", "Không tìm thấy giấy tờ.", {"document_id": document_id})
        if session.get(DocumentType, document.doc_type_id).applies_to != AppliesTo.PRODUCT.value:
            raise Invalid("WRONG_DOCUMENT_KIND", "Chỉ gắn được giấy tờ sản phẩm vào phiên bản.", {"document_id": document_id})
    old = list(session.scalars(select(VersionDocument.document_id).where(VersionDocument.version_id == version_id)))
    session.execute(delete(VersionDocument).where(VersionDocument.version_id == version_id))
    now = clock.now()
    for document_id in wanted:
        session.add(VersionDocument(version_id=version_id, document_id=document_id, linked_at=now))
    session.flush()
    record(session, Actor.seller(seller.seller_id), "PRODUCT_VERSION", version_id, "LINK_DOCUMENTS",
           old={"document_ids": sorted(old)}, new={"document_ids": wanted})
    return version_out(session, version)


def submit(session: Session, seller: Seller, version_id: int) -> schemas.VersionOut:
    """DRAFT → PENDING (§8, B1). Older PENDING / NEED_MORE versions of the product become SUPERSEDED."""
    version, product = _locked_draft(session, seller, version_id)
    session.refresh(seller)
    if seller.selling_status != SellingStatus.ACTIVE.value:
        raise Conflict("SELLER_NOT_ACTIVE", "Shop chưa được quyền bán (trạng thái khác ACTIVE).",
                       {"selling_status": seller.selling_status})
    if not rules.category_granted(session, seller.seller_id, product.category_id):
        raise Conflict("CATEGORY_NOT_GRANTED", "Danh mục của sản phẩm chưa được cấp trong phạm vi bán hiện tại của shop.",
                       {"category_id": product.category_id})
    faces = set(session.scalars(select(VersionImage.face).where(VersionImage.version_id == version_id)))
    missing_faces = [f.value for f in (ImageFace.FRONT, ImageFace.INGREDIENTS) if f.value not in faces]
    if missing_faces:
        raise Invalid("MISSING_LABEL_PHOTOS", "Cần ít nhất ảnh mặt trước (FRONT) và ảnh thành phần (INGREDIENTS).",
                      {"missing_faces": missing_faces})
    missing_items = rules.missing_avoid_items(session, version_id)
    if missing_items:
        raise Invalid("MISSING_AVOID_DECLARATIONS", "Chưa khai báo đủ các nguyên liệu cần tránh bắt buộc.",
                      [{"avoid_item_id": i.avoid_item_id, "item_name": i.item_name} for i in missing_items])

    actor = Actor.seller(seller.seller_id)
    older = session.scalars(select(ProductVersion).where(
        ProductVersion.product_id == product.product_id, ProductVersion.version_id != version_id,
        ProductVersion.review_status.in_([ReviewStatus.PENDING.value, ReviewStatus.NEED_MORE.value]))).all()
    for old in older:
        record(session, actor, "PRODUCT_VERSION", old.version_id, "SUPERSEDE",
               old={"review_status": old.review_status}, new={"review_status": "SUPERSEDED"},
               reason=f"version {version.version_no} submitted")
        old.review_status = ReviewStatus.SUPERSEDED.value
    check = refresh_label_check(session, version)
    version.review_status = ReviewStatus.PENDING.value
    version.submitted_at = clock.now()
    session.flush()
    missing_docs = rules.missing_docs_at_submission(session, version_id, product.category_id, clock.today())
    record(session, actor, "PRODUCT_VERSION", version_id, "SUBMIT", old={"review_status": "DRAFT"},
           new={"review_status": "PENDING", "version_no": version.version_no, "conflict_flag": check.conflict_flag,
                "missing_document_type_ids": [t.doc_type_id for t in missing_docs]})
    notify("STAFF", None, "PRODUCT_VERSION_SUBMITTED", {"version_id": version_id, "product_id": product.product_id,
                                                        "conflict_flag": check.conflict_flag})
    return version_out(session, version)


# --- UC04: batches ---------------------------------------------------------------------------

def create_batch(session: Session, seller: Seller, product_id: int, data: schemas.BatchCreateIn) -> schemas.BatchOut:
    require_writable(seller)
    _owned_product(session, seller.seller_id, product_id, lock=True)
    taken = session.scalars(select(Batch.batch_id).where(Batch.product_id == product_id, Batch.batch_code == data.batch_code)).first()
    if taken is not None:
        raise Conflict("BATCH_CODE_TAKEN", "Mã lô đã có ở sản phẩm này.", {"batch_code": data.batch_code})
    batch = Batch(product_id=product_id, batch_code=data.batch_code, expiry_date=data.expiry_date,
                  quantity_on_hand=data.quantity_on_hand, is_locked=False, updated_at=clock.now())
    session.add(batch)
    try:
        session.flush()
    except IntegrityError as exc:  # UNIQUE (product_id, batch_code)
        raise Conflict("BATCH_CODE_TAKEN", "Mã lô đã có ở sản phẩm này.", {"batch_code": data.batch_code}) from exc
    record(session, Actor.seller(seller.seller_id), "BATCH", batch.batch_id, "CREATE",
           new={"product_id": product_id, "batch_code": data.batch_code, "expiry_date": data.expiry_date,
                "quantity_on_hand": data.quantity_on_hand})
    return batch_out(batch, 0, clock.today())


def update_batch(session: Session, seller: Seller, batch_id: int, data: schemas.BatchPatchIn) -> schemas.BatchOut:
    require_writable(seller)
    batch = session.get(Batch, batch_id)
    if batch is None or session.get(Product, batch.product_id).seller_id != seller.seller_id:
        raise NotFound("BATCH_NOT_FOUND", "Không tìm thấy lô hàng.")
    lock_product(session, batch.product_id)
    batch = rules.lock_batches(session, [batch_id])[0]
    if data.expected_quantity is not None and data.expected_quantity != batch.quantity_on_hand:
        raise Conflict("BATCH_QUANTITY_CHANGED", "Tồn kho của lô vừa thay đổi (có đơn vừa giao), hãy xem lại số lượng rồi lưu.",
                       {"quantity_on_hand": batch.quantity_on_hand})
    reserved = rules.reserved_quantities(session, [batch_id]).get(batch_id, 0)
    changes = {k: v for k, v in data.model_dump(exclude_unset=True, exclude_none=True, exclude={"expected_quantity"}).items() if v != getattr(batch, k)}
    block = rules.correction_blocks(session, [batch_id]).get(batch_id)
    if block is not None and changes.keys() & {"batch_code", "expiry_date"}:
        raise Conflict("BATCH_IN_USE", "Lô này đã có trong đơn hàng nên không sửa được mã lô và hạn dùng. Hãy nhập lô mới nếu cần.",
                       {"correction_block": block})
    if "batch_code" in changes and session.scalar(select(Batch.batch_id).where(
            Batch.product_id == batch.product_id, Batch.batch_code == changes["batch_code"], Batch.batch_id != batch_id)) is not None:
        raise Conflict("BATCH_CODE_TAKEN", "Mã lô đã có ở sản phẩm này.", {"batch_code": changes["batch_code"]})
    if "quantity_on_hand" in changes and changes["quantity_on_hand"] < reserved:
        raise Conflict("QUANTITY_BELOW_RESERVED", "Số lượng tồn không được thấp hơn số lượng đã giữ cho đơn hàng.",
                       {"reserved_quantity": reserved})
    old = {k: getattr(batch, k) for k in changes}
    if changes:
        for k, v in changes.items():
            setattr(batch, k, v)
        batch.updated_at = clock.now()
        session.flush()
        record(session, Actor.seller(seller.seller_id), "BATCH", batch_id, "UPDATE", old=old, new=changes)
    return batch_out(batch, reserved, clock.today(), block)
