"""UC15 · the page of the refunds: which to decide, which are on their way, which ended. Buyers are never named here."""

from collections import defaultdict

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Complaint, PaymentTxn, Refund, Seller, ShopOrder, Staff
from app.modules.complaints.service import product_names, viewer
from app.modules.orders import service as orders
from app.modules.orders.fulfilment import REFUND_REASONS
from app.modules.payments.service import LATE_REFUND_REASON
from app.modules.refunds import board_schemas as schemas
from app.modules.refunds.service import DECIDABLE, R

TABS = {"todo": tuple(DECIDABLE), "moving": (R.APPROVED.value,), "done": (R.COMPLETED.value, R.REJECTED.value), "failed": (R.FAILED.value,)}
# A refund the system opened is told apart by its fixed sentence.
_SOURCES = {REFUND_REASONS["BUYER"]: "BUYER_CANCELLED", REFUND_REASONS["REJECT"]: "SHOP_REFUSED", REFUND_REASONS["FAILED"]: "DELIVERY_FAILED",
            REFUND_REASONS["NO_SHOW"]: "PICKUP_MISSED", LATE_REFUND_REASON: "LATE_PAYMENT"}


def board(session: Session, staff_id: int, tab: str, page: int, page_size: int) -> schemas.RefundBoard:
    """What ended: the newest first. The other tabs: the oldest first."""
    per_status = dict(session.execute(select(Refund.status, func.count()).group_by(Refund.status)).all())
    counts = {name: sum(per_status.get(s, 0) for s in statuses) for name, statuses in TABS.items()}
    order = (Refund.decided_at.desc(), Refund.refund_id.desc()) if tab == "done" else (Refund.refund_id,)
    rows = session.execute(
        select(Refund, ShopOrder.order_id, Seller.shop_name, Staff.full_name, Complaint.tracking_code, Complaint.line_id).select_from(Refund)
        .join(ShopOrder, ShopOrder.shop_order_id == Refund.shop_order_id).join(Seller, Seller.seller_id == ShopOrder.seller_id)
        .outerjoin(Staff, Staff.staff_id == Refund.decided_by).outerjoin(Complaint, Complaint.complaint_id == Refund.complaint_id)
        .where(Refund.status.in_(TABS[tab])).order_by(*order).limit(page_size).offset((page - 1) * page_size)).all()
    tries = defaultdict(list)
    for t in session.scalars(select(PaymentTxn).where(PaymentTxn.refund_id.in_([r.refund_id for r, *_ in rows])).order_by(PaymentTxn.txn_id)):
        tries[t.refund_id].append(orders.payment_out(t))
    names = product_names(session, [(r.shop_order_id, line) for r, *_, line in rows])
    return schemas.RefundBoard(
        total=counts[tab], page=page, page_size=page_size, counts=schemas.RefundCounts(**counts), viewer=viewer(session, staff_id),
        items=[schemas.RefundBoardItem(
            **orders.refund_out(r).model_dump(), order_id=order_id, shop_name=shop, decided_by_name=decided_by, tracking_code=tracking, product_names=products,
            source="COMPLAINT" if r.complaint_id is not None else _SOURCES.get(r.reason, "OTHER"), payments=tries[r.refund_id])
            for (r, order_id, shop, decided_by, tracking, _), products in zip(rows, names, strict=True)])
