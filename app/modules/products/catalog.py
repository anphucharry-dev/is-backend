"""UC03 · Search products and the public product page (ERD §8 dietary filter; Decisions
2026-12-15 M3 #31–#34). Purchasability comes from rules.purchase_blocks, never re-implemented here."""

from datetime import date, timedelta

from sqlalchemy import and_, case, exists, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.core import clock
from app.core.errors import Invalid, NotFound
from app.models import (
    AvoidItem,
    Category,
    Document,
    DocumentType,
    OrderLine,
    Product,
    ProductVersion,
    Seller,
    ShopOrder,
    VersionAvoidStatus,
    VersionDecision,
    VersionDocument,
    VersionImage,
)
from app.models.enums import (
    AvoidStatus,
    CheckStatus,
    DietType,
    ReviewStatus,
    SellingStatus,
    ShopOrderStatus,
    VersionDecisionType,
)
from app.modules.products import rules, schemas
from app.modules.reviews import service as reviews

COLLATION = "utf8mb4_0900_ai_ci"  # case- and accent-insensitive; "đ" sorts and compares as "d"
NEW_DAYS = 14  # "Mới lên sàn": approved within this many days
SOLD_STATUSES = (ShopOrderStatus.DELIVERED.value, ShopOrderStatus.COMPLETED.value)


def ci(column):
    return column.collate(COLLATION)


def like_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _on_sale_version():
    """The latest submitted version of each product, when it is APPROVED (§8)."""
    newer = aliased(ProductVersion)
    return and_(
        ProductVersion.product_id == Product.product_id,
        ProductVersion.submitted_at.is_not(None),
        ProductVersion.review_status == ReviewStatus.APPROVED.value,
        ~exists().where(newer.product_id == ProductVersion.product_id, newer.submitted_at.is_not(None),
                        newer.version_no > ProductVersion.version_no),
    )


def _sold_query(product_id):
    """Units sold of a product, over every version: lines of shop orders DELIVERED or COMPLETED."""
    return (select(func.coalesce(func.sum(OrderLine.quantity), 0))
            .join(ShopOrder, ShopOrder.shop_order_id == OrderLine.shop_order_id)
            .join(ProductVersion, ProductVersion.version_id == OrderLine.version_id)
            .where(ProductVersion.product_id == product_id, ShopOrder.status.in_(SOLD_STATUSES)))


def _approved_at_query(version_id):
    return (select(func.max(VersionDecision.decided_at))
            .where(VersionDecision.version_id == version_id,
                   VersionDecision.decision_type == VersionDecisionType.APPROVE.value))


def _approved_at():
    return _approved_at_query(ProductVersion.version_id).scalar_subquery()


def _is_vegan(session: Session, version: ProductVersion) -> bool:
    """The diet=VEGAN rule for one version: declared VEGAN and no animal item PRESENT, UNKNOWN or missing."""
    if version.diet_type != DietType.VEGAN.value:
        return False
    animal_ids = list(session.scalars(select(AvoidItem.avoid_item_id).where(AvoidItem.is_animal_product.is_(True),
                                                                            AvoidItem.is_active.is_(True))))
    ok = set(session.scalars(select(VersionAvoidStatus.avoid_item_id)
                             .where(VersionAvoidStatus.version_id == version.version_id,
                                    VersionAvoidStatus.status.in_([AvoidStatus.ABSENT.value, AvoidStatus.MAY_CONTAIN.value]))))
    return all(i in ok for i in animal_ids)


def _passes(item_id_expr, statuses: list[str], *outer):
    """A VERSION_AVOID_STATUS row with one of the statuses exists; a missing row never passes.
    Correlated to the version being searched (and to any enclosing AVOID_ITEM alias)."""
    return (select(VersionAvoidStatus.version_id)
            .where(VersionAvoidStatus.version_id == ProductVersion.version_id,
                   VersionAvoidStatus.avoid_item_id == item_id_expr, VersionAvoidStatus.status.in_(statuses))
            .correlate(ProductVersion, *outer).exists())


def _check_avoid_ids(session: Session, avoid: list[int]) -> None:
    known = set(session.scalars(select(AvoidItem.avoid_item_id).where(AvoidItem.avoid_item_id.in_(avoid),
                                                                      AvoidItem.is_active.is_(True))))
    unknown = sorted(set(avoid) - known)
    if unknown:
        raise Invalid("UNKNOWN_AVOID_ITEM", "Nguyên liệu cần tránh không tồn tại hoặc đã ngừng dùng.",
                      details={"avoid_item_ids": unknown})


def check_avoid_items(session: Session, avoid: list[int]) -> None:
    if avoid:
        _check_avoid_ids(session, avoid)


def search(session: Session, *, q: str | None, barcode: str | None, category_id: int | None, diet: str | None,
           avoid: list[int], sort: str, page: int, page_size: int) -> schemas.CatalogPage:
    if avoid:
        _check_avoid_ids(session, avoid)
    approved_at = _approved_at().label("approved_at")
    rank = None
    stmt = (select(Product, ProductVersion, approved_at)
            .join(ProductVersion, _on_sale_version())
            .join(Seller, Seller.seller_id == Product.seller_id)
            .where(Seller.selling_status == SellingStatus.ACTIVE.value,
                   Product.seller_hidden.is_(False), Product.staff_hidden.is_(False)))
    if category_id is not None:
        stmt = stmt.where(Product.category_id == category_id)
    if barcode:
        stmt = stmt.where(ProductVersion.barcode == barcode)
    keyword = " ".join((q or "").split())  # names are stored with single spaces
    if keyword:
        k = like_escape(keyword)
        name, brand, maker = ci(ProductVersion.product_name), ci(ProductVersion.brand), ci(ProductVersion.manufacturer)
        contains, prefix = f"%{k}%", f"{k}%"
        stmt = stmt.where(or_(name.like(contains, escape="\\"), brand.like(contains, escape="\\"),
                              maker.like(contains, escape="\\"), ProductVersion.barcode == keyword))
        rank = case((ProductVersion.barcode == keyword, 0), (name.like(prefix, escape="\\"), 1),
                    (name.like(contains, escape="\\"), 2), else_=3)
    if diet == "VEGAN":
        animal = aliased(AvoidItem)
        failing_animal_item = (select(animal.avoid_item_id)
                               .where(animal.is_animal_product.is_(True), animal.is_active.is_(True),
                                      ~_passes(animal.avoid_item_id, [AvoidStatus.ABSENT.value, AvoidStatus.MAY_CONTAIN.value], animal))
                               .correlate(ProductVersion).exists())
        stmt = stmt.where(ProductVersion.diet_type == DietType.VEGAN.value, ~failing_animal_item)
    elif diet == "NON_VEGAN":
        stmt = stmt.where(ProductVersion.diet_type.in_([DietType.VEGAN.value, DietType.VEGETARIAN.value]))
    for item_id in avoid:
        stmt = stmt.where(_passes(item_id, [AvoidStatus.ABSENT.value]))
    if sort == "price_asc":
        stmt = stmt.order_by(Product.current_price.asc(), Product.product_id)
    elif sort == "price_desc":
        stmt = stmt.order_by(Product.current_price.desc(), Product.product_id)
    elif sort == "best_selling":
        stmt = stmt.order_by(_sold_query(Product.product_id).correlate(Product).scalar_subquery().desc(),
                             approved_at.desc(), Product.product_id)
    else:
        keys = [approved_at.desc(), Product.product_id]
        stmt = stmt.order_by(*([rank] if rank is not None else []), *keys)

    today = clock.today()
    rows = [r for r in session.execute(stmt).all() if not rules.purchase_blocks(session, r[0], today)]
    start = (page - 1) * page_size
    items = [_item(session, p, v, at) for p, v, at in rows[start:start + page_size]]
    return schemas.CatalogPage(items=items, total=len(rows), page=page, page_size=page_size)


def _item_fields(session: Session, product: Product, version: ProductVersion, approved_at) -> dict:
    seller = session.get(Seller, product.seller_id)
    category = session.get(Category, product.category_id)
    may = session.scalars(select(AvoidItem.item_name).join(VersionAvoidStatus, VersionAvoidStatus.avoid_item_id == AvoidItem.avoid_item_id)
                          .where(VersionAvoidStatus.version_id == version.version_id,
                                 VersionAvoidStatus.status == AvoidStatus.MAY_CONTAIN.value)
                          .order_by(AvoidItem.avoid_item_id)).all()
    front = session.scalars(select(VersionImage.image_id).where(VersionImage.version_id == version.version_id,
                                                                VersionImage.face == "FRONT")
                            .order_by(VersionImage.image_id).limit(1)).first()
    photo = session.scalars(select(VersionImage.image_id).where(VersionImage.version_id == version.version_id,
                                                                VersionImage.face == "OTHER")
                            .order_by(VersionImage.image_id).limit(1)).first()
    return {"product_id": product.product_id, "product_name": version.product_name, "brand": version.brand,
            "pack_size": version.pack_size, "diet_type": version.diet_type, "current_price": int(product.current_price),
            "category": {"category_id": category.category_id, "category_name": category.category_name},
            "shop": {"seller_id": seller.seller_id, "shop_name": seller.shop_name},
            "may_contain": list(may), "front_image_id": front, "display_image_id": photo or front, "approved_at": approved_at,
            "sold_count": int(session.scalar(_sold_query(product.product_id))),
            "is_new": approved_at is not None and approved_at >= clock.now() - timedelta(days=NEW_DAYS),
            "is_vegan": _is_vegan(session, version)}


def _item(session, product, version, approved_at) -> schemas.CatalogItem:
    return schemas.CatalogItem(**_item_fields(session, product, version, approved_at))


def on_sale_version(session: Session, product_id: int) -> tuple[Product, ProductVersion] | None:
    """The product and the version buyers see, or None when it is not purchasable now."""
    product = session.get(Product, product_id)
    if product is None or rules.purchase_blocks(session, product, clock.today()):
        return None
    return product, rules.latest_submitted_version(session, product_id)


def detail(session: Session, product_id: int) -> schemas.CatalogDetail:
    found = on_sale_version(session, product_id)
    if found is None:
        raise NotFound("PRODUCT_NOT_FOUND", "Không tìm thấy sản phẩm.")
    product, version = found
    today = clock.today()
    approved_at = session.execute(_approved_at_query(version.version_id)).scalar()
    sellable = [(b, r) for b, r in rules.batches_with_reserved(session, product_id) if rules.is_sellable(b, r, today)]
    docs = session.execute(
        select(DocumentType.type_name, Document.issuer, Document.expiry_date, Document.checked_at)
        .join(VersionDocument, VersionDocument.document_id == Document.document_id)
        .join(DocumentType, DocumentType.doc_type_id == Document.doc_type_id)
        .where(VersionDocument.version_id == version.version_id, Document.check_status == CheckStatus.VALID.value,
               or_(Document.expiry_date.is_(None), Document.expiry_date >= today))
        .order_by(Document.document_id)).all()
    statuses = session.execute(
        select(AvoidItem.avoid_item_id, AvoidItem.item_name, AvoidItem.is_animal_product, VersionAvoidStatus.status)
        .join(VersionAvoidStatus, VersionAvoidStatus.avoid_item_id == AvoidItem.avoid_item_id)
        .where(VersionAvoidStatus.version_id == version.version_id).order_by(AvoidItem.avoid_item_id)).all()
    # Product photos (OTHER) first, then the labels in upload order.
    images = session.execute(select(VersionImage.image_id, VersionImage.face)
                             .where(VersionImage.version_id == version.version_id)
                             .order_by(case((VersionImage.face == "OTHER", 0), else_=1), VersionImage.image_id)).all()
    review_average, review_count = reviews.summary(session, product_id)
    return schemas.CatalogDetail(
        **_item_fields(session, product, version, approved_at),
        manufacturer=version.manufacturer, origin=version.origin, barcode=version.barcode,
        ingredients_text=version.ingredients_text, warnings_text=version.warnings_text,
        storage_instructions=version.storage_instructions,
        earliest_expiry_date=min(b.expiry_date for b, _ in sellable),
        available_quantity=sum(rules.available(b, r) for b, r in sellable),
        review_average=review_average, review_count=review_count,
        verified_documents=[{"type_name": t, "issuer": i, "expiry_date": e, "checked_at": c} for t, i, e, c in docs],
        avoid_statuses=[{"avoid_item_id": a, "item_name": n, "is_animal_product": an, "status": s} for a, n, an, s in statuses],
        images=[{"image_id": i, "face": f} for i, f in images])


def count_on_sale(session: Session, seller: Seller, today: date) -> int:
    """How many products of this shop a buyer can find now: the same products as search()."""
    if seller.selling_status != SellingStatus.ACTIVE.value:
        return 0
    rows = session.scalars(select(Product).join(ProductVersion, _on_sale_version()).where(
        Product.seller_id == seller.seller_id, Product.seller_hidden.is_(False), Product.staff_hidden.is_(False)))
    return sum(not rules.purchase_blocks(session, p, today) for p in rows.all())


def image_is_public(session: Session, image: VersionImage) -> bool:
    """Photos of the version on sale are public (UC03); every other photo stays private (#30)."""
    version = session.get(ProductVersion, image.version_id)
    found = on_sale_version(session, version.product_id)
    return found is not None and found[1].version_id == version.version_id
