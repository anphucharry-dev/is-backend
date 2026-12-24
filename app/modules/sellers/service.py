"""UC01 seller side: sign-up (account + round 1) and later rounds (resubmit after NEED_MORE,
after REJECTED (#7), or a profile change while ACTIVE (B2))."""

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import clock
from app.core.errors import Conflict, Invalid
from app.core.security import hash_password
from app.models import (
    Category,
    Document,
    DocumentType,
    Seller,
    SellerApplication,
    SellerDecision,
    SellerScope,
)
from app.models.enums import (
    ApplicationStatus,
    AppliesTo,
    CheckStatus,
    ScopeStatus,
    SellerDecisionType,
    SellingStatus,
)
from app.modules.sellers import rules, schemas
from app.shared import storage
from app.shared.audit import Actor, record
from app.shared.notify import notify
from app.shared.storage import IncomingFile


def _check_documents(session: Session, documents: list[schemas.DocumentIn], n_files: int) -> None:
    for i, d in enumerate(documents):
        where = {"document_index": i}
        dtype = session.get(DocumentType, d.doc_type_id)
        if dtype is None:
            raise Invalid("UNKNOWN_DOCUMENT_TYPE", "Loại giấy tờ không tồn tại.", where)
        if dtype.applies_to != AppliesTo.SELLER.value:
            raise Invalid("WRONG_DOCUMENT_KIND", "Giấy tờ này là giấy tờ sản phẩm, không nộp trong hồ sơ nhà bán.", where)
        if dtype.has_expiry and d.expiry_date is None:
            raise Invalid("EXPIRY_REQUIRED", f"Loại giấy '{dtype.type_name}' cần ngày hết hạn.", where)
        if d.expiry_date is not None and d.expiry_date < d.issue_date:
            raise Invalid("EXPIRY_BEFORE_ISSUE", "Ngày hết hạn trước ngày cấp.", where)
        if d.file_index >= n_files:
            raise Invalid("BAD_FILE_INDEX", "Không có tệp tương ứng với giấy tờ.", where)


def _check_categories(session: Session, category_ids: list[int]) -> None:
    found = set(session.scalars(select(Category.category_id).where(Category.category_id.in_(category_ids))))
    unknown = [c for c in category_ids if c not in found]
    if unknown:
        raise Invalid("UNKNOWN_CATEGORY", "Danh mục không tồn tại.", {"category_ids": unknown})


def _create_round(session: Session, seller: Seller, round_no: int, data: schemas.ApplicationIn,
                  documents: list[schemas.DocumentIn], files: list[IncomingFile]) -> SellerApplication:
    now = clock.now()
    application = SellerApplication(
        seller_id=seller.seller_id, round_no=round_no, status=ApplicationStatus.PENDING.value, submitted_at=now,
        **data.model_dump(exclude={"category_ids"}, mode="json"),
    )
    session.add(application)
    session.flush()
    for cid in data.category_ids:
        session.add(SellerScope(application_id=application.application_id, category_id=cid, scope_status=ScopeStatus.REQUESTED.value))
    for d in documents:
        session.add(Document(
            seller_id=seller.seller_id, doc_type_id=d.doc_type_id, application_id=application.application_id,
            document_no=d.document_no, issuer=d.issuer, issue_date=d.issue_date, expiry_date=d.expiry_date,
            review_due_date=d.review_due_date, file_url=storage.save(files[d.file_index], f"documents/seller-{seller.seller_id}"),
            check_status=CheckStatus.UNCHECKED.value, uploaded_at=now,
        ))
    session.flush()
    record(session, Actor.seller(seller.seller_id), "SELLER_APPLICATION", application.application_id, "SUBMIT_APPLICATION",
           new={"round_no": round_no, "business_type": application.business_type, "category_ids": data.category_ids,
                "documents": len(documents)})
    notify("STAFF", None, "SELLER_APPLICATION_SUBMITTED", {"application_id": application.application_id, "seller_id": seller.seller_id})
    return application


def _submission_out(session: Session, seller: Seller, application: SellerApplication) -> schemas.SubmissionOut:
    missing = rules.missing_at_submission(session, seller.seller_id, application.business_type, clock.today())
    return schemas.SubmissionOut(
        seller_id=seller.seller_id, application_id=application.application_id, round_no=application.round_no,
        selling_status=seller.selling_status,
        missing_document_types=[schemas.DocTypeRef(doc_type_id=t.doc_type_id, type_name=t.type_name) for t in missing],
    )


def register(session: Session, data: schemas.SellerRegisterIn, files: list[IncomingFile]) -> schemas.SubmissionOut:
    acc = data.account
    if session.scalar(select(func.count()).select_from(Seller).where(func.lower(Seller.email) == acc.email)):
        raise Conflict("EMAIL_TAKEN", "Email đã được dùng cho một nhà bán khác.")
    if session.scalar(select(func.count()).select_from(Seller).where(Seller.shop_name == acc.shop_name)):
        raise Conflict("SHOP_NAME_TAKEN", "Tên shop đã có người dùng.")
    _check_categories(session, data.application.category_ids)
    _check_documents(session, data.documents, len(files))

    seller = Seller(shop_name=acc.shop_name, email=acc.email, password_hash=hash_password(acc.password), phone=acc.phone,
                    pickup_address=acc.pickup_address, selling_status=SellingStatus.PENDING.value, registered_at=clock.now())
    session.add(seller)
    try:
        session.flush()
    except IntegrityError as exc:  # a parallel sign-up took the email or shop name
        raise Conflict("ACCOUNT_TAKEN", "Email hoặc tên shop vừa được đăng ký.") from exc
    application = _create_round(session, seller, 1, data.application, data.documents, files)
    return _submission_out(session, seller, application)


def submit_round(session: Session, seller_id: int, data: schemas.ApplicationIn,
                 documents: list[schemas.DocumentIn], files: list[IncomingFile]) -> schemas.SubmissionOut:
    # Lock the seller row: rounds of one seller are created one at a time, so at most one stays PENDING.
    seller = session.scalars(select(Seller).where(Seller.seller_id == seller_id).with_for_update().execution_options(populate_existing=True)).one()
    _check_categories(session, data.category_ids)
    _check_documents(session, documents, len(files))

    pending = session.scalars(select(SellerApplication).where(
        SellerApplication.seller_id == seller_id, SellerApplication.status == ApplicationStatus.PENDING.value)).all()
    for old in pending:
        old.status = ApplicationStatus.SUPERSEDED.value
        record(session, Actor.seller(seller_id), "SELLER_APPLICATION", old.application_id, "SUPERSEDE",
               old={"status": "PENDING"}, new={"status": "SUPERSEDED"})
    session.flush()
    last = session.scalar(select(func.max(SellerApplication.round_no)).where(SellerApplication.seller_id == seller_id)) or 0
    application = _create_round(session, seller, last + 1, data, documents, files)
    return _submission_out(session, seller, application)


# --- reads for the seller -------------------------------------------------------------

def category_standing(session: Session, seller: Seller, held: set[int]) -> list[schemas.CategoryStanding]:
    """Each category the shop ever asked for, as its newest round that names it left it. What the shop holds stays GRANTED
    whatever a newer round says."""
    rows = session.execute(
        select(SellerApplication, SellerScope, Category.category_name)
        .join(SellerScope, SellerScope.application_id == SellerApplication.application_id)
        .join(Category, Category.category_id == SellerScope.category_id)
        .where(SellerApplication.seller_id == seller.seller_id, SellerApplication.status != ApplicationStatus.SUPERSEDED.value)
        .order_by(SellerApplication.round_no.desc(), SellerScope.category_id)).all()
    reasons = rules.category_reasons(session, list({a.application_id for a, *_ in rows}))
    found: dict[int, schemas.CategoryStanding] = {}
    for a, scope, name in rows:
        if scope.category_id in found:
            continue
        if scope.category_id in held:
            state = "GRANTED"
        elif a.status == ApplicationStatus.APPROVED.value:
            state = "REFUSED" if scope.scope_status == ScopeStatus.REFUSED.value else "NOT_HELD"
        else:
            state = a.status
        found[scope.category_id] = schemas.CategoryStanding(
            category_id=scope.category_id, category_name=name, state=state,
            reason=None if state in ("GRANTED", "PENDING") else reasons.get((a.application_id, scope.category_id)),
            can_ask_again=state not in ("GRANTED", "PENDING") and seller.selling_status != SellingStatus.SUSPENDED.value)
    return sorted(found.values(), key=lambda c: c.category_id)


def _suspension(session: Session, seller: Seller) -> schemas.SuspensionOut | None:
    """Why the shop cannot sell now: the newest suspension, not the newest decision (papers sent back come after it).
    Who decided is not told to the shop."""
    if seller.selling_status not in (SellingStatus.TEMP_SUSPENDED.value, SellingStatus.SUSPENDED.value):
        return None
    d = session.scalars(select(SellerDecision).where(
        SellerDecision.seller_id == seller.seller_id,
        SellerDecision.decision_type.in_((SellerDecisionType.SUSPEND.value, SellerDecisionType.AUTO_SUSPEND.value)))
        .order_by(SellerDecision.decision_id.desc()).limit(1)).first()
    return schemas.SuspensionOut(decision_type=d.decision_type, reason=d.reason, decided_at=d.decided_at) if d else None


def me(session: Session, seller: Seller) -> schemas.SellerMeOut:
    cats = rules.granted_categories(session, seller.seller_id)
    latest = session.scalars(select(SellerApplication).where(SellerApplication.seller_id == seller.seller_id)
                             .order_by(SellerApplication.round_no.desc()).limit(1)).first()
    missing = (rules.missing_at_submission(session, seller.seller_id, latest.business_type, clock.today())
               if latest is not None else [])
    return schemas.SellerMeOut(
        seller_id=seller.seller_id, shop_name=seller.shop_name, email=seller.email, phone=seller.phone,
        pickup_address=seller.pickup_address, legal_name=seller.legal_name, tax_code=seller.tax_code,
        business_type=seller.business_type, representative_name=seller.representative_name,
        selling_status=seller.selling_status, registered_at=seller.registered_at,
        granted_categories=[schemas.CategoryRef(category_id=c.category_id, category_name=c.category_name) for c in cats],
        category_standing=category_standing(session, seller, {c.category_id for c in cats}),
        missing_document_types=[schemas.DocTypeRef(doc_type_id=t.doc_type_id, type_name=t.type_name) for t in missing],
        suspension=_suspension(session, seller),
    )


def application_out(session: Session, application: SellerApplication) -> schemas.ApplicationOut:
    scopes = session.execute(
        select(SellerScope, Category.category_name).join(Category, Category.category_id == SellerScope.category_id)
        .where(SellerScope.application_id == application.application_id).order_by(SellerScope.category_id)
    ).all()
    reasons = rules.category_reasons(session, [application.application_id])
    decisions = session.scalars(select(SellerDecision).where(SellerDecision.application_id == application.application_id)
                                .order_by(SellerDecision.decision_id)).all()
    return schemas.ApplicationOut(
        application_id=application.application_id, round_no=application.round_no, status=application.status,
        submitted_at=application.submitted_at, legal_name=application.legal_name, tax_code=application.tax_code,
        business_type=application.business_type, business_address=application.business_address,
        representative_name=application.representative_name, attp_exempt_basis=application.attp_exempt_basis,
        scopes=[schemas.ScopeOut(category_id=s.category_id, category_name=name, scope_status=s.scope_status,
                                 reason=reasons.get((application.application_id, s.category_id))) for s, name in scopes],
        decisions=[schemas.DecisionOut(decision_type=d.decision_type, reason=d.reason, decided_at=d.decided_at,
                                       valid_until=d.valid_until) for d in decisions],
    )


def list_rounds(session: Session, seller_id: int) -> list[schemas.ApplicationOut]:
    rounds = session.scalars(select(SellerApplication).where(SellerApplication.seller_id == seller_id)
                             .order_by(SellerApplication.round_no.desc())).all()
    return [application_out(session, a) for a in rounds]


def documents_out(session: Session, seller_id: int) -> list[schemas.DocumentOut]:
    rows = session.execute(
        select(Document, DocumentType.type_name).join(DocumentType, DocumentType.doc_type_id == Document.doc_type_id)
        .where(Document.seller_id == seller_id).order_by(Document.document_id)
    ).all()
    reasons = rules.check_reasons(session, [d for d, _ in rows])
    return [schemas.DocumentOut(
        check_reason=reasons.get(d.document_id), document_id=d.document_id, doc_type_id=d.doc_type_id, type_name=name, application_id=d.application_id,
        document_no=d.document_no, issuer=d.issuer, issue_date=d.issue_date, expiry_date=d.expiry_date,
        review_due_date=d.review_due_date, file_url=d.file_url, check_status=d.check_status,
        checked_at=d.checked_at, verify_source=d.verify_source) for d, name in rows]
