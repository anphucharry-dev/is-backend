"""Public reference data for forms (UC01): categories and document types, read from the DB."""

from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.core.errors import VALIDATION, error_responses
from app.models import Category, DocumentType
from app.models.enums import BusinessType
from app.modules.sellers import rules

router = APIRouter(tags=["reference data"])


class CategoryOut(BaseModel):
    category_id: int
    category_name: str


class DocumentTypeOut(BaseModel):
    doc_type_id: int
    type_name: str
    applies_to: str
    has_expiry: bool
    required_for: list[BusinessType]


@router.get("/categories", response_model=list[CategoryOut])
def categories(session: Session = Depends(get_session, scope="function")):
    return [CategoryOut(category_id=c.category_id, category_name=c.category_name)
            for c in session.scalars(select(Category).order_by(Category.category_id))]


@router.get("/document-types", response_model=list[DocumentTypeOut], responses=error_responses(VALIDATION))
def document_types(applies_to: Literal["SELLER", "PRODUCT"] | None = None,
                   session: Session = Depends(get_session, scope="function")):
    # required_for uses the same rule as submission and approval (rules.mandatory_seller_doc_types).
    required: dict[int, list[BusinessType]] = {}
    for bt in BusinessType:
        for t in rules.mandatory_seller_doc_types(session, bt.value):
            required.setdefault(t.doc_type_id, []).append(bt)
    stmt = select(DocumentType).order_by(DocumentType.doc_type_id)
    if applies_to is not None:
        stmt = stmt.where(DocumentType.applies_to == applies_to)
    return [DocumentTypeOut(doc_type_id=t.doc_type_id, type_name=t.type_name, applies_to=t.applies_to,
                            has_expiry=t.has_expiry, required_for=required.get(t.doc_type_id, []))
            for t in session.scalars(stmt)]
