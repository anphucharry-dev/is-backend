"""Seller document requirements and the current scope (ERD §8; Decisions B2)."""

import json
from datetime import date

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import AuditLog, Category, Document, DocumentType, Seller, SellerApplication, SellerScope
from app.models.enums import (
    ApplicationStatus,
    AppliesTo,
    CheckStatus,
    ScopeStatus,
    SellerRequirement,
)


def mandatory_seller_doc_types(session: Session, business_type: str) -> list[DocumentType]:
    """DOCUMENT_TYPEs a seller of this business_type must hold: seller_requirement ALL or equal to it."""
    return list(session.scalars(
        select(DocumentType)
        .where(DocumentType.applies_to == AppliesTo.SELLER.value,
               DocumentType.seller_requirement.in_([SellerRequirement.ALL.value, business_type]))
        .order_by(DocumentType.doc_type_id)
    ))


def _unexpired(today: date):
    return or_(Document.expiry_date.is_(None), Document.expiry_date >= today)


def missing_for_approval(session: Session, seller_id: int, business_type: str, today: date) -> list[DocumentType]:
    """Mandatory types without a VALID, unexpired document of this seller (blocks APPROVE)."""
    return _missing(session, seller_id, business_type, today, [CheckStatus.VALID.value])


def missing_at_submission(session: Session, seller_id: int, business_type: str, today: date) -> list[DocumentType]:
    """Mandatory types the seller has not supplied at all (or only invalid/expired copies).
    Shown to the seller when submitting; submission itself is not blocked (UC01 alt flow)."""
    return _missing(session, seller_id, business_type, today, [CheckStatus.VALID.value, CheckStatus.UNCHECKED.value])


def _missing(session: Session, seller_id: int, business_type: str, today: date, statuses: list[str]) -> list[DocumentType]:
    required = mandatory_seller_doc_types(session, business_type)
    held = set(session.scalars(
        select(Document.doc_type_id).where(Document.seller_id == seller_id, Document.check_status.in_(statuses), _unexpired(today))
    ))
    return [t for t in required if t.doc_type_id not in held]


def need_state(documents: list[Document], today: date) -> str:
    """Why these papers of one mandatory type do not allow approval (none of them is VALID and unexpired).
    A paper still to be checked comes first, because checking it is the next step; else the newest paper decides."""
    if not documents:
        return "NOT_SUBMITTED"
    if any(d.check_status == CheckStatus.UNCHECKED.value and (d.expiry_date is None or d.expiry_date >= today) for d in documents):
        return "UNCHECKED"
    newest = max(documents, key=lambda d: d.document_id)
    return "INVALID" if newest.check_status == CheckStatus.INVALID.value else "EXPIRED"


def document_needs(session: Session, seller_id: int, business_type: str, today: date) -> list[tuple[DocumentType, str]]:
    """Mandatory seller papers that block APPROVE, each with its state."""
    return [(t, need_state(list(session.scalars(select(Document).where(
        Document.seller_id == seller_id, Document.doc_type_id == t.doc_type_id))), today))
        for t in missing_for_approval(session, seller_id, business_type, today)]


def check_reasons(session: Session, documents: list[Document]) -> dict[int, str]:
    """document_id -> why a moderator marked it INVALID (kept in AUDIT_LOG.reason)."""
    ids = [str(d.document_id) for d in documents if d.check_status == CheckStatus.INVALID.value]
    if not ids:
        return {}
    rows = session.execute(select(AuditLog.entity_id, AuditLog.reason).where(
        AuditLog.entity_name == "DOCUMENT", AuditLog.action == "CHECK_INVALID", AuditLog.entity_id.in_(ids), AuditLog.reason.is_not(None)))
    return {int(i): r for i, r in rows}


def category_reasons(session: Session, application_ids: list[int]) -> dict[tuple[int, int], str]:
    """(application_id, category_id) → why the moderator did not grant it (AUDIT_LOG.new_value of the decision)."""
    if not application_ids:
        return {}
    rows = session.execute(select(AuditLog.entity_id, AuditLog.new_value).where(
        AuditLog.entity_name == "SELLER_APPLICATION", AuditLog.action.in_(("APPROVE", "REQUEST_MORE", "REJECT")),
        AuditLog.entity_id.in_([str(i) for i in application_ids])).order_by(AuditLog.log_id))
    return {(int(i), c["category_id"]): c["reason"] for i, new in rows for c in json.loads(new or "{}").get("categories", []) if c.get("reason")}


def tax_code_owner(session: Session, tax_code: str, seller_id: int) -> Seller | None:
    """Another shop that was approved with this tax code (SELLER.tax_code is only written by an approval)."""
    return session.scalars(select(Seller).where(Seller.tax_code == tax_code, Seller.seller_id != seller_id)).first()


def valid_until(session: Session, seller_id: int, business_type: str, today: date) -> date | None:
    """Earliest expiry among the mandatory documents, taking for each type the VALID copy that lasts longest.
    NULL when no mandatory document has an expiry date."""
    expiries: list[date] = []
    for t in mandatory_seller_doc_types(session, business_type):
        docs = session.scalars(select(Document).where(
            Document.seller_id == seller_id, Document.doc_type_id == t.doc_type_id,
            Document.check_status == CheckStatus.VALID.value, _unexpired(today))).all()
        if any(d.expiry_date is None for d in docs):
            continue
        expiries.append(max(d.expiry_date for d in docs))  # type: ignore[type-var]
    return min(expiries) if expiries else None


def latest_approved_round(session: Session, seller_id: int) -> SellerApplication | None:
    return session.scalars(
        select(SellerApplication)
        .where(SellerApplication.seller_id == seller_id, SellerApplication.status == ApplicationStatus.APPROVED.value)
        .order_by(SellerApplication.round_no.desc())
    ).first()


def granted_categories(session: Session, seller_id: int) -> list[Category]:
    """Current scope = GRANTED rows of the latest APPROVED round (ERD rel. 25)."""
    approved = latest_approved_round(session, seller_id)
    if approved is None:
        return []
    return list(session.scalars(
        select(Category).join(SellerScope, SellerScope.category_id == Category.category_id)
        .where(SellerScope.application_id == approved.application_id, SellerScope.scope_status == ScopeStatus.GRANTED.value)
        .order_by(Category.category_id)
    ))
