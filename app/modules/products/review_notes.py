"""Moderator's notes next to single fields of a version (owner's decision 2026-12-24).

There is no column for them: they are written once, as structured JSON, in AUDIT_LOG.new_value of the REQUEST_MORE or
REJECT decision, next to the values they are about that are not kept in the version (the price and the category). They are read back for
the refused version and for the versions opened after it, until the next decision. A note counts as handled ("changed")
when the field now differs from the version the moderator looked at."""

import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import Invalid
from app.models import (
    AuditLog,
    AvoidItem,
    Document,
    DocumentType,
    Product,
    ProductVersion,
    VersionAvoidStatus,
    VersionDecision,
    VersionDocument,
    VersionImage,
)
from app.models.enums import AppliesTo, VersionDecisionType
from app.modules.products import schemas
from app.modules.products.field_checks import CONTENT_LABELS, FACE_LABELS, OTHER_LABELS

NOTABLE = {VersionDecisionType.REQUEST_MORE.value, VersionDecisionType.REJECT.value}


def field_label(session: Session, field: str) -> str | None:
    """The name of a field a note may stand next to; None when there is no such field."""
    kind, _, key = field.partition(":")
    if not key:
        return {**CONTENT_LABELS, "category": OTHER_LABELS["category"], "price": OTHER_LABELS["price"]}.get(field)
    if kind == "image":
        return FACE_LABELS.get(key)
    if not (key.isascii() and key.isdigit() and len(key) <= 9):
        return None
    if kind == "avoid":
        item = session.get(AvoidItem, int(key))
        return item.item_name if item else None
    if kind == "doc":
        dtype = session.get(DocumentType, int(key))
        return dtype.type_name if dtype and dtype.applies_to == AppliesTo.PRODUCT.value else None
    return None


def audit_value(session: Session, notes: list[schemas.FieldNoteIn], product: Product) -> dict[str, Any]:
    """What the decision's audit row gets besides the new status."""
    if not notes:
        return {}
    unknown = [n.field for n in notes if field_label(session, n.field) is None]
    if unknown:
        raise Invalid("UNKNOWN_NOTE_FIELD", "Ghi chú gắn với một ô không có trong bản khai báo.", {"fields": unknown})
    return {"field_notes": [n.model_dump() for n in notes], "current_price": int(product.current_price),
            "category_id": product.category_id}


def _state(session: Session, version: ProductVersion, field: str) -> Any:
    kind, _, key = field.partition(":")
    if kind == "image":  # a copied photo keeps its file, so the files tell whether the photos were replaced
        return sorted(session.scalars(select(VersionImage.file_url).where(VersionImage.version_id == version.version_id, VersionImage.face == key)))
    if kind == "avoid":
        return session.scalar(select(VersionAvoidStatus.status).where(VersionAvoidStatus.version_id == version.version_id,
                                                                     VersionAvoidStatus.avoid_item_id == int(key)))
    if kind == "doc":
        return sorted(session.scalars(select(Document.document_id).join(VersionDocument, VersionDocument.document_id == Document.document_id)
                                      .where(VersionDocument.version_id == version.version_id, Document.doc_type_id == int(key))))
    return getattr(version, field)


def _changed(session: Session, field: str, noted: ProductVersion, version: ProductVersion, product: Product, then: dict[str, Any]) -> bool:
    now = {"price": ("current_price", int(product.current_price)), "category": ("category_id", product.category_id)}.get(field)
    if now is not None:  # kept on the product, so compared with what the decision wrote down
        return then.get(now[0]) is not None and then[now[0]] != now[1]
    if noted.version_id == version.version_id:
        return False
    return _state(session, noted, field) != _state(session, version, field)


def last_review(session: Session, version: ProductVersion, product: Product) -> schemas.LastReviewOut | None:
    """The latest decision on this version or on an earlier one, when it asked for changes."""
    row = session.execute(
        select(VersionDecision, ProductVersion).join(ProductVersion, ProductVersion.version_id == VersionDecision.version_id)
        .where(ProductVersion.product_id == version.product_id, ProductVersion.version_no <= version.version_no)
        .order_by(ProductVersion.version_no.desc(), VersionDecision.decision_id.desc()).limit(1)).first()
    if row is None or row[0].decision_type not in NOTABLE:
        return None
    decision, noted = row
    raw = session.scalar(select(AuditLog.new_value).where(
        AuditLog.entity_name == "PRODUCT_VERSION", AuditLog.entity_id == str(noted.version_id), AuditLog.action == decision.decision_type)
        .order_by(AuditLog.log_id.desc()).limit(1))
    data = json.loads(raw) if raw else {}
    return schemas.LastReviewOut(
        version_id=noted.version_id, version_no=noted.version_no, decision_type=decision.decision_type, reason=decision.reason,
        decided_at=decision.decided_at,
        notes=[schemas.FieldNoteOut(field=n["field"], label=field_label(session, n["field"]) or n["field"], note=n["note"],
                                    changed=_changed(session, n["field"], noted, version, product, data))
               for n in data.get("field_notes", [])])
