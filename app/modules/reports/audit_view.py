"""UC10 · the audit log as a page reads it: who, about what (by name), and values without private data. Nothing here writes.
The log keeps what was written; private values are taken out on the way to the reader."""

import json
import re
from datetime import date, datetime, time
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    AuditLog,
    AvoidItem,
    Batch,
    BlogPost,
    Category,
    Complaint,
    ComplaintEvidence,
    Document,
    DocumentType,
    Measure,
    OrderLine,
    PaymentTxn,
    Product,
    ProductReview,
    ProductVersion,
    Refund,
    Role,
    Seller,
    SellerApplication,
    Shipment,
    ShopOrder,
    Staff,
)
from app.models.enums import ActorType
from app.modules.reports import schemas
from app.modules.reports.queue_items import latest_name

HIDDEN = "(đã ẩn)"
_PRIVATE = re.compile(r"password|token|secret|hash|id_no|id_number|identity|tax_code|phone|email|address|street|ward|province"
                      r"|recipient|full_name|legal_name|representative|file_url", re.IGNORECASE)


def _clean(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: HIDDEN if _PRIVATE.search(k) else _clean(v) for k, v in value.items()}
    return [_clean(v) for v in value] if isinstance(value, list) else value


def redact(stored: str | None) -> str | None:
    """old_value or new_value with every value under a private key replaced, at any depth. Plain words stay as written."""
    if stored is None:
        return None
    try:
        value = json.loads(stored)
    except ValueError:
        return stored
    return json.dumps(_clean(value), ensure_ascii=False, sort_keys=True) if isinstance(value, dict | list) else stored


def _ids(entity_id: str) -> tuple[int, ...] | None:
    parts = entity_id.split("/")
    return tuple(int(p) for p in parts) if all(re.fullmatch(r"[0-9]{1,9}", p) for p in parts) else None


def _of_product(product_id):
    return lambda stmt: stmt.join(Product, Product.product_id == product_id)


def _shop_order(stmt):
    return stmt.join(ShopOrder).join(Seller, Seller.seller_id == ShopOrder.seller_id)


def _with_batch(name: str, batch: str | None) -> str:
    return f"{name} · lô {batch}" if batch else name


def _part(shop_order_id: int, shop: str) -> str:
    return f"đơn #{shop_order_id} ({shop})"


def _subjects(kind: str):
    """(statement whose first column is the number of the case, how the other columns read as a name)."""
    same = lambda name: name  # noqa: E731
    match kind:
        case "SELLER":
            return select(Seller.seller_id, Seller.shop_name), same
        case "SELLER_APPLICATION":
            return select(SellerApplication.application_id, Seller.shop_name).join(Seller, Seller.seller_id == SellerApplication.seller_id), same
        case "STAFF" | "STAFF_ROLE":
            return select(Staff.staff_id, Staff.full_name), same
        case "ROLE_PERMISSION":
            return select(Role.role_id, Role.role_name), same
        case "PRODUCT":
            return select(Product.product_id, latest_name()), same
        case "PRODUCT_VERSION":
            return select(ProductVersion.version_id, ProductVersion.product_name), same
        case "BATCH":
            return _of_product(Batch.product_id)(select(Batch.batch_id, latest_name(), Batch.batch_code).select_from(Batch)), _with_batch
        case "MEASURE":
            stmt = select(Measure.measure_id, latest_name(), Batch.batch_code).select_from(Measure).outerjoin(Batch, Batch.batch_id == Measure.batch_id)
            return _of_product(func.coalesce(Measure.product_id, Batch.product_id))(stmt), _with_batch
        case "PRODUCT_REVIEW":
            return (select(ProductReview.review_id, ProductVersion.product_name).join(OrderLine, OrderLine.line_id == ProductReview.line_id)
                    .join(ProductVersion, ProductVersion.version_id == OrderLine.version_id)), same
        case "DOCUMENT":
            return (select(Document.document_id, DocumentType.type_name, Seller.shop_name)
                    .join(DocumentType, DocumentType.doc_type_id == Document.doc_type_id).join(Seller, Seller.seller_id == Document.seller_id)), \
                lambda paper, shop: f"{paper} ({shop})"
        case "DOCUMENT_TYPE":
            return select(DocumentType.doc_type_id, DocumentType.type_name), same
        case "AVOID_ITEM":
            return select(AvoidItem.avoid_item_id, AvoidItem.item_name), same
        case "BLOG_POST":
            return select(BlogPost.post_id, BlogPost.title), same
        case "COMPLAINT":
            return select(Complaint.complaint_id, Complaint.tracking_code), same
        case "COMPLAINT_EVIDENCE":
            return select(ComplaintEvidence.evidence_id, Complaint.tracking_code).join(Complaint, Complaint.complaint_id == ComplaintEvidence.complaint_id), same
        case "SHOP_ORDER":
            return select(ShopOrder.shop_order_id, ShopOrder.shop_order_id, Seller.shop_name).join(Seller, Seller.seller_id == ShopOrder.seller_id), _part
        case "REFUND":
            return _shop_order(select(Refund.refund_id, ShopOrder.shop_order_id, Seller.shop_name).select_from(Refund)), _part
        case "SHIPMENT":
            return _shop_order(select(Shipment.shipment_id, ShopOrder.shop_order_id, Seller.shop_name).select_from(Shipment)), _part
        case "PAYMENT_TXN":
            return select(PaymentTxn.txn_id, PaymentTxn.order_id), lambda order_id: f"đơn hàng #{order_id}"
    return None


def _names(session: Session, rows: list[AuditLog]) -> dict[tuple[str, str], str]:
    """(entity_name, entity_id) → name: one statement for each kind on the page. What no longer exists is left out."""
    wanted: dict[str, dict[str, tuple[int, ...]]] = {}
    for r in rows:
        if (ids := _ids(r.entity_id)) is not None:
            wanted.setdefault(r.entity_name, {})[r.entity_id] = ids
    found: dict[tuple[str, str], str] = {}
    for kind, cases in wanted.items():
        if kind == "BUYER":
            found |= {(kind, text): _buyer(ids[0]) for text, ids in cases.items()}
        elif kind == "ORDER":
            found |= {(kind, text): f"#{ids[0]}" for text, ids in cases.items()}
        elif kind == "REQUIRED_DOCUMENT":  # category / paper
            pairs = {(c, d): f"{paper} (nhóm hàng {category})" for c, category, d, paper in session.execute(
                select(Category.category_id, Category.category_name, DocumentType.doc_type_id, DocumentType.type_name)
                .where(Category.category_id.in_({ids[0] for ids in cases.values()}), DocumentType.doc_type_id.in_({ids[-1] for ids in cases.values()})))}
            found |= {(kind, text): pairs[ids] for text, ids in cases.items() if ids in pairs}
        elif (known := _subjects(kind)) is not None:
            stmt, words = known
            names = {i: words(*rest) for i, *rest in session.execute(stmt.where(stmt.selected_columns[0].in_({ids[0] for ids in cases.values()})))}
            found |= {(kind, text): names[ids[0]] for text, ids in cases.items() if names.get(ids[0])}
    return found


def _buyer(buyer_id: int) -> str:
    """A buyer is never named to staff here."""
    return f"Người mua #{buyer_id}"


def _by_id(session: Session, key, name, ids: set[int]) -> dict[int, str]:
    return dict(session.execute(select(key, name).where(key.in_(ids))).all()) if ids else {}


def audit_rows(session: Session, filters, start: date | None, end: date | None, page: int, page_size: int) -> tuple[list[AuditLog], int]:
    """One page of the log, newest first, and how many rows there are. `filters`: (column, value or None); whole days in Vietnam."""
    where = [column == value for column, value in filters if value is not None]
    if start is not None:
        where.append(AuditLog.logged_at >= datetime.combine(start, time.min))
    if end is not None:
        where.append(AuditLog.logged_at <= datetime.combine(end, time(23, 59, 59)))
    total = session.scalar(select(func.count()).select_from(AuditLog).where(*where)) or 0
    rows = session.scalars(select(AuditLog).where(*where).order_by(AuditLog.log_id.desc()).offset((page - 1) * page_size).limit(page_size))
    return list(rows), total


def view(session: Session, *, staff_id: int | None, actor_type: ActorType | None, kind: str | None, start: date | None, end: date | None,
         page: int, page_size: int) -> schemas.AuditViewPage:
    rows, total = audit_rows(session, ((AuditLog.staff_id, staff_id), (AuditLog.actor_type, actor_type and actor_type.value),
                                       (AuditLog.entity_name, kind)), start, end, page, page_size)
    staff = _by_id(session, Staff.staff_id, Staff.full_name, {r.staff_id for r in rows if r.staff_id})
    shops = _by_id(session, Seller.seller_id, Seller.shop_name, {r.seller_id for r in rows if r.seller_id})
    subjects = _names(session, rows)

    def actor(r: AuditLog) -> str | None:
        return _buyer(r.buyer_id) if r.buyer_id else staff.get(r.staff_id) or shops.get(r.seller_id)

    return schemas.AuditViewPage(items=[schemas.AuditViewRow(
        log_id=r.log_id, logged_at=r.logged_at, actor_type=r.actor_type, actor_name=actor(r), entity_name=r.entity_name, entity_id=r.entity_id,
        subject=subjects.get((r.entity_name, r.entity_id)), action=r.action, old_value=redact(r.old_value), new_value=redact(r.new_value),
        reason=r.reason) for r in rows], total=total, page=page, page_size=page_size)


def people(session: Session) -> list[schemas.AuditPerson]:
    """Everyone with a staff account, also those who left: their work is still in the log."""
    return [schemas.AuditPerson(staff_id=i, full_name=n)
            for i, n in session.execute(select(Staff.staff_id, Staff.full_name).order_by(Staff.full_name, Staff.staff_id))]
