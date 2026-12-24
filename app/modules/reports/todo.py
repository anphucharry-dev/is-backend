"""What one staff member can act on now, per work queue. The badges, the counts and the cards of the start page all read
these rules, so the numbers agree."""

from datetime import date

from sqlalchemy import and_, exists, or_
from sqlalchemy.orm import Session

from app.models import Document, DocumentType, Measure, PaymentTxn, ProductVersion, Refund, Seller, SellerApplication
from app.models.enums import (
    ApplicationStatus,
    AppliesTo,
    CheckStatus,
    MeasureStatus,
    RefundStatus,
    ResultStatus,
    ReviewStatus,
    SellerRequirement,
    SellingStatus,
)
from app.modules.complaints.service import needs_action
from app.modules.measures.service import ESCALATED_PERMISSION
from app.modules.refunds.service import decidable
from app.shared.permissions import permission_limit


def _restorable(today: date):
    """TEMP_SUSPENDED and every mandatory paper VALID and unexpired: rules.missing_for_approval as one condition."""
    held = exists().where(Document.seller_id == Seller.seller_id, Document.doc_type_id == DocumentType.doc_type_id,
                          Document.check_status == CheckStatus.VALID.value, or_(Document.expiry_date.is_(None), Document.expiry_date >= today)) \
        .correlate(DocumentType, Seller)  # two levels up: without this the shop would be any shop
    lacking = exists().where(DocumentType.applies_to == AppliesTo.SELLER.value, ~held,
                             or_(DocumentType.seller_requirement == SellerRequirement.ALL.value,
                                 DocumentType.seller_requirement == Seller.business_type))
    return and_(Seller.selling_status == SellingStatus.TEMP_SUSPENDED.value, or_(Seller.business_type.is_(None), ~lacking))


def _refunds(limit):
    """A payout that failed is sent again by a holder within their limit (refunds.retry)."""
    failed = Refund.status == RefundStatus.FAILED.value
    return or_(Refund.status.in_(decidable(limit)), failed if limit is None else failed & (Refund.amount <= limit))


def rules(session: Session, staff_id: int, permissions: set[str], today: date) -> dict:
    """queue code → WHERE clause, only for the queues this person holds the permission of. A queue that is not listed here
    has nothing narrower than its own condition."""
    out = {}
    if "SELLER_REVIEW" in permissions:
        out["applications_pending"] = SellerApplication.status == ApplicationStatus.PENDING.value
    if "PRODUCT_REVIEW" in permissions:
        out["product_versions_pending"] = ProductVersion.review_status == ReviewStatus.PENDING.value
    if "SELLER_RESTORE" in permissions:
        out["sellers_temp_suspended"] = _restorable(today)
    if "COMPLAINT_HANDLE" in permissions:
        out["complaints_open"] = needs_action(session, staff_id)
    if "REFUND_APPROVE" in permissions:
        out["refunds_to_decide"] = _refunds(permission_limit(session, staff_id, "REFUND_APPROVE"))
    if "MEASURE_DECIDE" in permissions:
        waiting = [MeasureStatus.PROPOSED.value, *([MeasureStatus.ESCALATED.value] if ESCALATED_PERMISSION in permissions else [])]
        out["measures_to_decide"] = Measure.status.in_(waiting)
    if "PAYMENT_RECONCILE" in permissions:
        out["payments_needs_check"] = PaymentTxn.result_status == ResultStatus.NEEDS_CHECK.value
    return out
