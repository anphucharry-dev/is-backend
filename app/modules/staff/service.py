"""UC01 moderator side (AD06): work queue, document check, decision on the current round."""

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.errors import Conflict, Invalid, NotFound
from app.models import (
    Document,
    DocumentType,
    Seller,
    SellerApplication,
    SellerDecision,
    SellerScope,
)
from app.models.enums import (
    ApplicationStatus,
    CheckStatus,
    ScopeStatus,
    SellerDecisionType,
    SellingStatus,
)
from app.modules.sellers import rules, schemas
from app.modules.sellers import service as seller_service
from app.shared.audit import Actor, record
from app.shared.notify import notify
from app.shared.permissions import require_permission
from app.shared.types import ApiDateTime

_RESULT_STATUS = {
    "APPROVE": ApplicationStatus.APPROVED,
    "REQUEST_MORE": ApplicationStatus.NEED_MORE,
    "REJECT": ApplicationStatus.REJECTED,
}


class QueueItem(BaseModel):
    application_id: int
    seller_id: int
    shop_name: str
    round_no: int
    business_type: str
    status: str
    submitted_at: ApiDateTime


class SellerSummary(BaseModel):
    seller_id: int
    shop_name: str
    email: str
    phone: str
    selling_status: str


class ApplicationDetail(schemas.ApplicationOut):
    seller: SellerSummary
    representative_id_no: str
    documents: list[schemas.DocumentOut]
    missing_document_types: list[schemas.DocTypeRef]
    document_needs: list[schemas.DocumentNeed]


def queue(session: Session, actor: Actor, status: str = "PENDING") -> list[QueueItem]:
    require_permission(session, actor.id, "SELLER_REVIEW")
    rows = session.execute(
        select(SellerApplication, Seller.shop_name).join(Seller, Seller.seller_id == SellerApplication.seller_id)
        .where(SellerApplication.status == status).order_by(SellerApplication.submitted_at, SellerApplication.application_id)
    ).all()
    return [QueueItem(application_id=a.application_id, seller_id=a.seller_id, shop_name=name, round_no=a.round_no,
                      business_type=a.business_type, status=a.status, submitted_at=a.submitted_at) for a, name in rows]


def _get_application(session: Session, application_id: int) -> SellerApplication:
    application = session.get(SellerApplication, application_id)
    if application is None:
        raise NotFound("APPLICATION_NOT_FOUND", "Không tìm thấy hồ sơ.")
    return application


def detail(session: Session, actor: Actor, application_id: int) -> ApplicationDetail:
    require_permission(session, actor.id, "SELLER_REVIEW")
    application = _get_application(session, application_id)
    seller = session.get(Seller, application.seller_id)
    missing = rules.missing_for_approval(session, seller.seller_id, application.business_type, clock.today())
    base = seller_service.application_out(session, application)
    return ApplicationDetail(
        **base.model_dump(),
        seller=SellerSummary(seller_id=seller.seller_id, shop_name=seller.shop_name, email=seller.email, phone=seller.phone,
                             selling_status=seller.selling_status),
        representative_id_no=application.representative_id_no,
        documents=seller_service.documents_out(session, seller.seller_id),
        missing_document_types=[schemas.DocTypeRef(doc_type_id=t.doc_type_id, type_name=t.type_name) for t in missing],
        document_needs=[schemas.DocumentNeed(doc_type_id=t.doc_type_id, type_name=t.type_name, state=state) for t, state in
                        rules.document_needs(session, seller.seller_id, application.business_type, clock.today())],
    )


def check_document(session: Session, actor: Actor, document_id: int, data: schemas.DocumentCheckIn) -> schemas.DocumentOut:
    require_permission(session, actor.id, "DOCUMENT_CHECK")
    document = session.scalars(select(Document).where(Document.document_id == document_id).with_for_update()
                               .execution_options(populate_existing=True)).first()
    if document is None:
        raise NotFound("DOCUMENT_NOT_FOUND", "Không tìm thấy giấy tờ.")
    if document.check_status != CheckStatus.UNCHECKED.value:
        raise Conflict("DOCUMENT_ALREADY_CHECKED", "Giấy tờ này đã được kiểm tra.", {"check_status": document.check_status})
    today = clock.today()
    if data.result == "VALID" and document.expiry_date is not None and document.expiry_date < today:
        raise Conflict("DOCUMENT_EXPIRED", "Giấy tờ đã hết hạn, không thể xác nhận hợp lệ.")
    document.check_status = data.result
    document.checked_by = actor.id
    document.checked_at = clock.now()
    document.verify_source = data.verify_source
    session.flush()
    record(session, actor, "DOCUMENT", document_id, f"CHECK_{data.result}",
           old={"check_status": "UNCHECKED"}, new={"check_status": data.result, "verify_source": data.verify_source},
           reason=data.reason if data.result == "INVALID" else None)
    notify("SELLER", document.seller_id, "DOCUMENT_CHECKED", {"document_id": document_id, "result": data.result, "reason": data.reason})
    type_name = session.get(DocumentType, document.doc_type_id).type_name
    return schemas.DocumentOut(
        document_id=document.document_id, doc_type_id=document.doc_type_id, type_name=type_name,
        application_id=document.application_id, document_no=document.document_no, issuer=document.issuer,
        issue_date=document.issue_date, expiry_date=document.expiry_date, review_due_date=document.review_due_date,
        file_url=document.file_url, check_status=document.check_status, checked_at=document.checked_at,
        verify_source=document.verify_source, check_reason=data.reason if data.result == "INVALID" else None)


def _validate_scopes(session: Session, application_id: int, decisions: list[schemas.ScopeDecisionIn] | None) -> dict[int, str]:
    requested = set(session.scalars(select(SellerScope.category_id).where(SellerScope.application_id == application_id)))
    given = {s.category_id: s.status for s in decisions or []}
    if set(given) != requested:
        raise Invalid("SCOPE_DECISION_REQUIRED", "Cần quyết định cấp hoặc từ chối cho đúng từng danh mục nhà bán xin.",
                      {"requested": sorted(requested), "given": sorted(given)})
    if ScopeStatus.GRANTED.value not in given.values():
        raise Invalid("NO_CATEGORY_GRANTED", "Duyệt hồ sơ cần cấp ít nhất một danh mục; nếu không, hãy từ chối hoặc yêu cầu bổ sung.")
    return given


def decide_application(session: Session, actor: Actor, application_id: int, data: schemas.DecisionIn) -> schemas.ApplicationOut:
    require_permission(session, actor.id, "SELLER_REVIEW")
    seller_id = _get_application(session, application_id).seller_id
    # Same lock order as submit_round (seller row first), then re-read the round: a decision is
    # accepted only for the round that is still PENDING (AD06).
    seller = session.scalars(select(Seller).where(Seller.seller_id == seller_id).with_for_update()
                             .execution_options(populate_existing=True)).one()
    application = session.scalars(select(SellerApplication).where(SellerApplication.application_id == application_id)
                                  .with_for_update().execution_options(populate_existing=True)).one()
    if application.status != ApplicationStatus.PENDING.value:
        raise Conflict("APPLICATION_NOT_PENDING", "Hồ sơ này không còn chờ xét; hãy mở vòng hồ sơ hiện tại.",
                       {"status": application.status})
    if data.decision != "APPROVE" and data.scopes:
        raise Invalid("SCOPES_ONLY_ON_APPROVE", "Chỉ cấp phạm vi danh mục khi duyệt.")

    today = clock.today()
    valid_until = None
    old_status = seller.selling_status
    if data.decision == "APPROVE":
        scope_result = _validate_scopes(session, application_id, data.scopes)
        missing = rules.missing_for_approval(session, seller_id, application.business_type, today)
        if missing:
            raise Conflict("MISSING_MANDATORY_DOCUMENTS", "Chưa có đủ giấy tờ bắt buộc hợp lệ, còn hạn.",
                           [{"doc_type_id": t.doc_type_id, "type_name": t.type_name} for t in missing])
        taken = session.scalar(select(func.count()).select_from(Seller).where(
            Seller.tax_code == application.tax_code, Seller.seller_id != seller_id))
        if taken:
            raise Conflict("TAX_CODE_TAKEN", "Mã số thuế đã thuộc về một nhà bán khác.")
        valid_until = rules.valid_until(session, seller_id, application.business_type, today)
        for scope in session.scalars(select(SellerScope).where(SellerScope.application_id == application_id)):
            scope.scope_status = scope_result[scope.category_id]
        old_profile = {"legal_name": seller.legal_name, "tax_code": seller.tax_code, "business_type": seller.business_type,
                       "representative_name": seller.representative_name}
        seller.legal_name = application.legal_name
        seller.tax_code = application.tax_code
        seller.business_type = application.business_type
        seller.representative_name = application.representative_name
        if seller.selling_status in (SellingStatus.PENDING.value, SellingStatus.REJECTED.value):
            seller.selling_status = SellingStatus.ACTIVE.value
        record(session, actor, "SELLER", seller_id, "PROFILE_FROM_ROUND", old=old_profile,
               new={**{k: getattr(seller, k) for k in old_profile}, "application_id": application_id}, reason=data.reason)
    elif data.decision == "REJECT":
        # A first-time applicant becomes REJECTED; an ACTIVE seller keeps selling on the old data (B2).
        if seller.selling_status == SellingStatus.PENDING.value:
            seller.selling_status = SellingStatus.REJECTED.value

    application.status = _RESULT_STATUS[data.decision].value
    session.add(SellerDecision(seller_id=seller_id, application_id=application_id, staff_id=actor.id,
                               decision_type=SellerDecisionType(data.decision).value, reason=data.reason,
                               valid_until=valid_until, decided_at=clock.now()))
    session.flush()
    record(session, actor, "SELLER_APPLICATION", application_id, data.decision,
           old={"status": "PENDING"}, new={"status": application.status, "valid_until": valid_until}, reason=data.reason)
    if seller.selling_status != old_status:
        record(session, actor, "SELLER", seller_id, "STATUS_CHANGE",
               old={"selling_status": old_status}, new={"selling_status": seller.selling_status}, reason=data.reason)
    notify("SELLER", seller_id, "SELLER_APPLICATION_DECIDED",
           {"application_id": application_id, "decision": data.decision, "reason": data.reason})
    return seller_service.application_out(session, application)
