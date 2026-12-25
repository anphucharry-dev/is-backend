"""UC17 · review criteria (Decisions 2026-12-15 M7: #76, #81 and the owner's changes 3–4).

DOCUMENT_TYPE and REQUIRED_DOCUMENT carry updated_at, so an edit must send the version it opened (STALE_VERSION).
AVOID_ITEM has no such column (ERD frozen): no version check there. Nothing is deleted. An edit is not applied
to documents or declarations that already exist. Creating an avoid item, or turning on is_animal_product /
is_mandatory (or reactivating one), first says how many approved products would drop out of the Vegan / avoid
filters (a missing declaration never passes) and applies only with confirm_impact = true."""

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import clock
from app.core.errors import Conflict, Invalid, NotFound
from app.models import (
    AvoidItem,
    Category,
    DocumentType,
    Product,
    ProductVersion,
    RequiredDocument,
    Seller,
    VersionAvoidStatus,
)
from app.models.enums import AppliesTo, AvoidStatus, DietType, SellingStatus
from app.modules.criteria import schemas
from app.modules.products.catalog import _on_sale_version
from app.shared.audit import Actor, record
from app.shared.versions import next_version


def _stale() -> Conflict:
    return Conflict("STALE_VERSION", "Dữ liệu đã được người khác thay đổi sau khi bạn mở; hãy mở lại bản hiện tại và xem lại.")


def _same(stored: datetime, expected: datetime | None) -> bool:
    return expected is not None and stored == clock.to_db(expected)


def _type_taken() -> Conflict:
    return Conflict("DOCUMENT_TYPE_NAME_TAKEN", "Tên loại giấy tờ đã tồn tại.")


def _item_taken() -> Conflict:
    return Conflict("AVOID_ITEM_NAME_TAKEN", "Tên nguyên liệu đã tồn tại.")


def _flush_name(session: Session, taken) -> None:
    try:
        session.flush()
    except IntegrityError as exc:  # a colleague saved the same name at this very moment
        raise taken() from exc


# --- document types ---------------------------------------------------------------------------------------------

def _type_out(t: DocumentType) -> schemas.DocumentTypeOut:
    return schemas.DocumentTypeOut(doc_type_id=t.doc_type_id, type_name=t.type_name, applies_to=t.applies_to,
                                   seller_requirement=t.seller_requirement, has_expiry=t.has_expiry, updated_at=t.updated_at)


def _type_snapshot(t: DocumentType) -> dict:
    return {"type_name": t.type_name, "applies_to": t.applies_to, "seller_requirement": t.seller_requirement, "has_expiry": t.has_expiry}


def _check_requirement(applies_to: str, requirement: str) -> None:
    if applies_to == AppliesTo.PRODUCT.value and requirement != "NONE":
        raise Invalid("DOCUMENT_TYPE_REQUIREMENT_INVALID", "Giấy tờ của sản phẩm được yêu cầu theo từng nhóm hàng, không theo loại hình người bán.")


def _name_free(session: Session, name: str, except_id: int | None = None) -> None:
    other = session.scalars(select(DocumentType).where(DocumentType.type_name == name)).first()
    if other is not None and other.doc_type_id != except_id:
        raise _type_taken()


def document_types(session: Session) -> list[schemas.DocumentTypeOut]:
    return [_type_out(t) for t in session.scalars(select(DocumentType).order_by(DocumentType.doc_type_id))]


def create_document_type(session: Session, staff_id: int, data: schemas.DocumentTypeIn) -> schemas.DocumentTypeOut:
    _check_requirement(data.applies_to, data.seller_requirement)
    _name_free(session, data.type_name)
    t = DocumentType(type_name=data.type_name, applies_to=data.applies_to, seller_requirement=data.seller_requirement,
                     has_expiry=data.has_expiry, updated_at=clock.now())
    session.add(t)
    _flush_name(session, _type_taken)
    record(session, Actor.staff(staff_id), "DOCUMENT_TYPE", t.doc_type_id, "CREATE", new=_type_snapshot(t), reason=data.reason)
    return _type_out(t)


def edit_document_type(session: Session, staff_id: int, doc_type_id: int, data: schemas.DocumentTypeEdit) -> schemas.DocumentTypeOut:
    t = session.scalars(select(DocumentType).where(DocumentType.doc_type_id == doc_type_id).with_for_update()
                        .execution_options(populate_existing=True)).first()
    if t is None:
        raise NotFound("DOCUMENT_TYPE_NOT_FOUND", "Không tìm thấy loại giấy tờ.")
    if not _same(t.updated_at, data.expected_updated_at):
        raise _stale()
    _check_requirement(t.applies_to, data.seller_requirement)
    _name_free(session, data.type_name, except_id=t.doc_type_id)
    old = _type_snapshot(t)
    t.type_name, t.seller_requirement, t.has_expiry, t.updated_at = data.type_name, data.seller_requirement, data.has_expiry, next_version(t.updated_at)
    _flush_name(session, _type_taken)
    record(session, Actor.staff(staff_id), "DOCUMENT_TYPE", t.doc_type_id, "EDIT", old=old, new=_type_snapshot(t), reason=data.reason)
    return _type_out(t)


# --- required documents per category ----------------------------------------------------------------------------

def _category(session: Session, category_id: int) -> Category:
    c = session.get(Category, category_id)
    if c is None:
        raise Invalid("UNKNOWN_CATEGORY", "Danh mục không tồn tại.", {"category_id": category_id})
    return c


def _product_type(session: Session, doc_type_id: int) -> DocumentType:
    t = session.get(DocumentType, doc_type_id)
    if t is None:
        raise NotFound("DOCUMENT_TYPE_NOT_FOUND", "Không tìm thấy loại giấy tờ.")
    if t.applies_to != AppliesTo.PRODUCT.value:
        raise Invalid("DOCUMENT_TYPE_NOT_FOR_PRODUCTS", "Chỉ loại giấy tờ dành cho sản phẩm mới đặt làm giấy tờ yêu cầu theo danh mục.")
    return t


def _required_out(t: DocumentType, r: RequiredDocument) -> schemas.RequiredDocumentOut:
    return schemas.RequiredDocumentOut(category_id=r.category_id, doc_type_id=r.doc_type_id, type_name=t.type_name,
                                       is_mandatory=r.is_mandatory, updated_at=r.updated_at)


def required_documents(session: Session, category_id: int) -> list[schemas.RequiredDocumentOut]:
    _category(session, category_id)
    rows = session.execute(select(DocumentType, RequiredDocument).join(RequiredDocument, RequiredDocument.doc_type_id == DocumentType.doc_type_id)
                           .where(RequiredDocument.category_id == category_id).order_by(DocumentType.doc_type_id)).all()
    return [_required_out(t, r) for t, r in rows]


def _lock_required(session: Session, category_id: int, doc_type_id: int) -> RequiredDocument | None:
    return session.scalars(select(RequiredDocument).where(RequiredDocument.category_id == category_id, RequiredDocument.doc_type_id == doc_type_id)
                           .with_for_update().execution_options(populate_existing=True)).first()


def set_required(session: Session, staff_id: int, category_id: int, doc_type_id: int,
                 data: schemas.RequiredDocumentIn) -> schemas.RequiredDocumentOut:
    _category(session, category_id)
    t = _product_type(session, doc_type_id)
    r = _lock_required(session, category_id, doc_type_id)
    entity = f"{category_id}/{doc_type_id}"
    now = clock.now()
    if r is None:
        if data.expected_updated_at is not None:
            raise _stale()
        r = RequiredDocument(category_id=category_id, doc_type_id=doc_type_id, is_mandatory=data.is_mandatory, updated_at=now)
        session.add(r)
        try:
            session.flush()
        except IntegrityError as exc:  # a colleague added the same paper at this very moment
            raise _stale() from exc
        record(session, Actor.staff(staff_id), "REQUIRED_DOCUMENT", entity, "SET", new={"is_mandatory": data.is_mandatory}, reason=data.reason)
    else:
        if not _same(r.updated_at, data.expected_updated_at):
            raise _stale()
        old = r.is_mandatory
        r.is_mandatory, r.updated_at = data.is_mandatory, next_version(r.updated_at)
        session.flush()
        record(session, Actor.staff(staff_id), "REQUIRED_DOCUMENT", entity, "CHANGE", old={"is_mandatory": old},
               new={"is_mandatory": data.is_mandatory}, reason=data.reason)
    return _required_out(t, r)


def remove_required(session: Session, staff_id: int, category_id: int, doc_type_id: int, data: schemas.RequiredDocumentRemove) -> None:
    _category(session, category_id)
    _product_type(session, doc_type_id)
    r = _lock_required(session, category_id, doc_type_id)
    if r is None:
        raise NotFound("REQUIRED_DOCUMENT_NOT_FOUND", "Danh mục này chưa yêu cầu loại giấy tờ đó.")
    if not _same(r.updated_at, data.expected_updated_at):
        raise _stale()
    old = r.is_mandatory
    session.delete(r)
    session.flush()
    record(session, Actor.staff(staff_id), "REQUIRED_DOCUMENT", f"{category_id}/{doc_type_id}", "REMOVE",
           old={"is_mandatory": old}, reason=data.reason)


# --- avoid items ------------------------------------------------------------------------------------------------

def _item_out(i: AvoidItem) -> schemas.AvoidItemAdminOut:
    return schemas.AvoidItemAdminOut(avoid_item_id=i.avoid_item_id, item_name=i.item_name, is_animal_product=i.is_animal_product,
                                     is_mandatory=i.is_mandatory, is_active=i.is_active)


def _snapshot(i: AvoidItem) -> dict:
    return {"item_name": i.item_name, "is_animal_product": i.is_animal_product, "is_mandatory": i.is_mandatory, "is_active": i.is_active}


def _name_free_item(session: Session, name: str, except_id: int | None = None) -> None:
    other = session.scalars(select(AvoidItem).where(AvoidItem.item_name == name)).first()
    if other is not None and other.avoid_item_id != except_id:
        raise _item_taken()


def avoid_items(session: Session) -> list[schemas.AvoidItemAdminOut]:
    return [_item_out(i) for i in session.scalars(select(AvoidItem).order_by(AvoidItem.avoid_item_id))]


def _approved_visible(session: Session) -> list[tuple[int, int, str]]:
    """(product_id, version_id, diet_type) of the products a buyer can find: latest version APPROVED, shop ACTIVE, not hidden."""
    return [tuple(r) for r in session.execute(
        select(Product.product_id, ProductVersion.version_id, ProductVersion.diet_type)
        .join(ProductVersion, _on_sale_version()).join(Seller, Seller.seller_id == Product.seller_id)
        .where(Seller.selling_status == SellingStatus.ACTIVE.value, Product.seller_hidden.is_(False), Product.staff_hidden.is_(False))
        .order_by(Product.product_id)).all()]


def _declared(session: Session, item_id: int | None, statuses: list[str]) -> set[int]:
    if item_id is None:
        return set()
    return set(session.scalars(select(VersionAvoidStatus.version_id).where(
        VersionAvoidStatus.avoid_item_id == item_id, VersionAvoidStatus.status.in_(statuses))))


def _vegan_without(session: Session, item_id: int | None) -> set[int]:
    """Versions that pass every other animal item of the Vegan filter (catalog.search); the rest are out of it already."""
    others = set(session.scalars(select(AvoidItem.avoid_item_id).where(AvoidItem.is_animal_product.is_(True), AvoidItem.is_active.is_(True)))) - {item_id}
    stmt = select(ProductVersion.version_id).where(ProductVersion.diet_type == DietType.VEGAN.value)
    if others:
        passed = select(VersionAvoidStatus.version_id).where(
            VersionAvoidStatus.avoid_item_id.in_(others), VersionAvoidStatus.status.in_([AvoidStatus.ABSENT.value, AvoidStatus.MAY_CONTAIN.value])) \
            .group_by(VersionAvoidStatus.version_id).having(func.count() == len(others))
        stmt = stmt.where(ProductVersion.version_id.in_(passed))
    return set(session.scalars(stmt))


def _impact(session: Session, item_id: int | None, *, vegan_rule_on: bool, avoid_filter_on: bool) -> dict:
    approved = _approved_visible(session)
    leaving: set[int] = set()
    missing: set[int] = set()
    if vegan_rule_on:
        ok = _declared(session, item_id, [AvoidStatus.ABSENT.value, AvoidStatus.MAY_CONTAIN.value])
        in_filter = _vegan_without(session, item_id)
        leaving = {p for p, v, _ in approved if v in in_filter and v not in ok}
    if avoid_filter_on:
        every = _declared(session, item_id, [s.value for s in AvoidStatus])
        missing = {p for p, v, _ in approved if v not in every}
    return {"products_leaving_vegan_filter": len(leaving), "products_missing_for_avoid_filter": len(missing),
            "affected_products": len(leaving | missing)}


def _confirm_or_raise(impact: dict, confirmed: bool) -> None:
    if impact["affected_products"] and not confirmed:
        raise Conflict("IMPACT_CONFIRM_REQUIRED", "Thay đổi này làm một số sản phẩm đã duyệt rời khỏi bộ lọc; hãy xem số sản phẩm rồi xác nhận để áp dụng.", impact)


def create_avoid_item(session: Session, staff_id: int, data: schemas.AvoidItemCreate) -> schemas.AvoidItemAdminOut:
    _name_free_item(session, data.item_name)
    _confirm_or_raise(_impact(session, None, vegan_rule_on=data.is_animal_product, avoid_filter_on=True), data.confirm_impact)
    i = AvoidItem(item_name=data.item_name, is_animal_product=data.is_animal_product, is_mandatory=data.is_mandatory, is_active=True)
    session.add(i)
    _flush_name(session, _item_taken)
    record(session, Actor.staff(staff_id), "AVOID_ITEM", i.avoid_item_id, "CREATE", new=_snapshot(i), reason=data.reason)
    return _item_out(i)


def edit_avoid_item(session: Session, staff_id: int, item_id: int, data: schemas.AvoidItemEdit) -> schemas.AvoidItemAdminOut:
    i = session.scalars(select(AvoidItem).where(AvoidItem.avoid_item_id == item_id).with_for_update()
                        .execution_options(populate_existing=True)).first()
    if i is None:
        raise NotFound("AVOID_ITEM_NOT_FOUND", "Không tìm thấy nguyên liệu cần tránh.")
    old = _snapshot(i)
    new = {**old, **{k: v for k, v in (("item_name", data.item_name), ("is_animal_product", data.is_animal_product),
                                       ("is_mandatory", data.is_mandatory), ("is_active", data.is_active)) if v is not None}}
    _name_free_item(session, new["item_name"], except_id=i.avoid_item_id)
    vegan_on = new["is_animal_product"] and new["is_active"] and not (old["is_animal_product"] and old["is_active"])
    filter_on = new["is_active"] and ((new["is_mandatory"] and not old["is_mandatory"]) or not old["is_active"])
    if vegan_on or filter_on:
        _confirm_or_raise(_impact(session, i.avoid_item_id, vegan_rule_on=vegan_on, avoid_filter_on=filter_on), data.confirm_impact)
    i.item_name, i.is_animal_product, i.is_mandatory, i.is_active = (new[k] for k in ("item_name", "is_animal_product", "is_mandatory", "is_active"))
    _flush_name(session, _item_taken)
    record(session, Actor.staff(staff_id), "AVOID_ITEM", i.avoid_item_id, "EDIT", old=old, new=new, reason=data.reason)
    return _item_out(i)
