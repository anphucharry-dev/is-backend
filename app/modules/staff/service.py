"""UC01 moderator side (AD06): work queue, document check, decision on the current round."""

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import clock
from app.core.errors import Conflict, Invalid, NotFound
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
    CheckStatus,
    ScopeStatus,
    SellerDecisionType,
    SellingStatus,
)
from app.modules.sellers import decision_text, rules, schemas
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


class TaxCodeOwner(BaseModel):
    seller_id: int
    shop_name: str


class ApplicationDetail(schemas.ApplicationOut):
    seller: SellerSummary
    held_categories: list[schemas.CategoryRef] = Field(description="Danh mục cửa hàng đang được bán; duyệt hồ sơ này không lấy lại")
    tax_code_owner: TaxCodeOwner | None = Field(description="Cửa hàng khác đã được duyệt với cùng mã số thuế: không duyệt được hồ sơ này")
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
    owner = rules.tax_code_owner(session, application.tax_code, seller.seller_id)
    return ApplicationDetail(
        **base.model_dump(),
        seller=SellerSummary(seller_id=seller.seller_id, shop_name=seller.shop_name, email=seller.email, phone=seller.phone,
                             selling_status=seller.selling_status),
        held_categories=[schemas.CategoryRef(category_id=c.category_id, category_name=c.category_name)
                         for c in rules.granted_categories(session, seller.seller_id)],
        tax_code_owner=TaxCodeOwner(seller_id=owner.seller_id, shop_name=owner.shop_name) if owner else None,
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


def _validate_scopes(requested: set[int], held: set[int], data: schemas.DecisionIn) -> dict[int, schemas.ScopeDecisionIn]:
    """The moderator's choice per category, checked. `held` are the categories the shop already sells in: a new round never
    takes them back, so they need no choice and cannot be refused here (a measure or a suspension does that)."""
    given = {s.category_id: s for s in data.scopes or []}
    refused = [c for c, s in given.items() if s.status == ScopeStatus.REFUSED.value]
    if data.decision == "APPROVE":
        if not requested - held <= set(given) <= requested:
            raise Invalid("SCOPE_DECISION_REQUIRED", "Cần quyết định cấp hoặc từ chối cho đúng từng danh mục nhà bán xin.",
                          {"requested": sorted(requested - held), "given": sorted(given)})
        if len(refused) == len(given) and not held:
            raise Invalid("NO_CATEGORY_GRANTED", "Duyệt hồ sơ cần cấp ít nhất một danh mục; nếu không, hãy từ chối hoặc yêu cầu bổ sung.")
    elif len(refused) != len(given):
        raise Invalid("SCOPES_ONLY_ON_APPROVE", "Chỉ cấp phạm vi danh mục khi duyệt.")
    elif not set(given) <= requested:
        raise Invalid("SCOPE_DECISION_REQUIRED", "Danh mục không có trong hồ sơ này.", {"requested": sorted(requested), "given": sorted(given)})
    if set(refused) & held:
        raise Invalid("CATEGORY_ALREADY_GRANTED", "Danh mục đã cấp cho cửa hàng thì giữ nguyên, không từ chối ở hồ sơ mới.",
                      {"category_ids": sorted(set(refused) & held)})
    silent = sorted(c for c in refused if given[c].reason is None)
    if silent:
        raise Invalid("SCOPE_REASON_REQUIRED", "Danh mục chưa cấp cần có lý do.", {"category_ids": silent})
    if data.decision != "APPROVE" and data.reason is None and not refused:
        raise Invalid("DECISION_REASON_REQUIRED", "Cần ghi chú gửi người bán, hoặc lý do ở ít nhất một danh mục.")
    return given


def _tax_code_taken() -> Conflict:
    return Conflict("TAX_CODE_TAKEN", "Mã số thuế đã thuộc về một nhà bán khác.")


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
    scopes = {s.category_id: s for s in session.scalars(select(SellerScope).where(SellerScope.application_id == application_id))}
    held = {c.category_id for c in rules.granted_categories(session, seller_id)}
    given = _validate_scopes(set(scopes), held, data)
    names = dict(session.execute(select(Category.category_id, Category.category_name).where(Category.category_id.in_(set(scopes) | held))).all())
    label = lambda ids: [names[c] for c in sorted(ids)]  # noqa: E731
    refused = {c for c, s in given.items() if s.status == ScopeStatus.REFUSED.value}
    reason = data.reason or decision_text.sentence(data.decision, label(set(given) - refused - held), label(refused), label(held))

    today = clock.today()
    valid_until = None
    old_status = seller.selling_status
    if data.decision == "APPROVE":
        missing = rules.missing_for_approval(session, seller_id, application.business_type, today)
        if missing:
            raise Conflict("MISSING_MANDATORY_DOCUMENTS", "Chưa có đủ giấy tờ bắt buộc hợp lệ, còn hạn.",
                           [{"doc_type_id": t.doc_type_id, "type_name": t.type_name} for t in missing])
        if rules.tax_code_owner(session, application.tax_code, seller_id) is not None:
            raise _tax_code_taken()
        valid_until = rules.valid_until(session, seller_id, application.business_type, today)
        # The current scope is the GRANTED rows of the latest approved round, so what the shop already holds is granted in this
        # round too, also when the shop did not name it: asking for one more category never takes another one away.
        for category_id in held - set(scopes):
            session.add(SellerScope(application_id=application_id, category_id=category_id, scope_status=ScopeStatus.GRANTED.value))
        for category_id, scope in scopes.items():
            scope.scope_status = ScopeStatus.REFUSED.value if category_id in refused else ScopeStatus.GRANTED.value
        old_profile = {"legal_name": seller.legal_name, "tax_code": seller.tax_code, "business_type": seller.business_type,
                       "representative_name": seller.representative_name}
        seller.legal_name = application.legal_name
        seller.tax_code = application.tax_code
        seller.business_type = application.business_type
        seller.representative_name = application.representative_name
        if seller.selling_status in (SellingStatus.PENDING.value, SellingStatus.REJECTED.value):
            seller.selling_status = SellingStatus.ACTIVE.value
        try:
            session.flush()
        except IntegrityError as exc:  # another shop with the same tax code was approved at this very moment
            raise _tax_code_taken() from exc
        record(session, actor, "SELLER", seller_id, "PROFILE_FROM_ROUND", old=old_profile,
               new={**{k: getattr(seller, k) for k in old_profile}, "application_id": application_id}, reason=reason)
    elif data.decision == "REJECT":
        # A first-time applicant becomes REJECTED; an ACTIVE seller keeps selling on the old data (B2).
        if seller.selling_status == SellingStatus.PENDING.value:
            seller.selling_status = SellingStatus.REJECTED.value

    application.status = _RESULT_STATUS[data.decision].value
    session.add(SellerDecision(seller_id=seller_id, application_id=application_id, staff_id=actor.id,
                               decision_type=SellerDecisionType(data.decision).value, reason=reason,
                               valid_until=valid_until, decided_at=clock.now()))
    session.flush()
    record(session, actor, "SELLER_APPLICATION", application_id, data.decision,
           old={"status": "PENDING"}, new={"status": application.status, "valid_until": valid_until, "kept_category_ids": sorted(held),
                "categories": [{"category_id": c, "status": x.status, "reason": x.reason} for c, x in sorted(given.items())]}, reason=reason)
    if seller.selling_status != old_status:
        record(session, actor, "SELLER", seller_id, "STATUS_CHANGE",
               old={"selling_status": old_status}, new={"selling_status": seller.selling_status}, reason=reason)
    notify("SELLER", seller_id, "SELLER_APPLICATION_DECIDED",
           {"application_id": application_id, "decision": data.decision, "reason": reason})
    return seller_service.application_out(session, application)
