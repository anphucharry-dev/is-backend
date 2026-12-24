"""Goods leaving a batch (owner's decision 2026-12-24, open-issues #98).

A reservation that becomes FULFILLED lowers BATCH.quantity_on_hand by its quantity in the same transaction. Each batch
touched gets one AUDIT_LOG row (BATCH / DELIVER) that names the order lines: that row is the proof that a delivery was
subtracted, so the correction of older deliveries can never subtract it again.

Lock order: ... → SHOP_ORDER → SHIPMENT → BATCH (ascending batch_id, `rules.lock_batches`)."""

import json
import logging
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock
from app.models import AuditLog, Batch, OrderLine, Product, ShopOrder, StockReservation
from app.models.enums import ReservationStatus
from app.modules.products import rules
from app.shared.audit import Actor, record

logger = logging.getLogger(__name__)


def fulfil(session: Session, so: ShopOrder, actor: Actor, now: datetime) -> None:
    """RESERVED → FULFILLED for every line of the shop order, and the goods leave their batches. The caller holds the
    SHOP_ORDER lock and has re-read its status, so a repeated delivery finds nothing RESERVED and changes nothing."""
    held = session.scalars(
        select(StockReservation).join(OrderLine, OrderLine.line_id == StockReservation.line_id)
        .where(OrderLine.shop_order_id == so.shop_order_id, StockReservation.status == ReservationStatus.RESERVED.value)
        .order_by(StockReservation.batch_id, StockReservation.line_id).execution_options(populate_existing=True)).all()
    by_batch: dict[int, list[StockReservation]] = defaultdict(list)
    for r in held:
        by_batch[r.batch_id].append(r)
    for batch in rules.lock_batches(session, list(by_batch)):
        rows = by_batch[batch.batch_id]
        delivered, before = sum(r.quantity for r in rows), batch.quantity_on_hand
        batch.quantity_on_hand = max(before - delivered, 0)
        batch.updated_at = now
        for r in rows:
            r.status, r.closed_at = ReservationStatus.FULFILLED.value, now
        new = {"quantity_on_hand": batch.quantity_on_hand, "delivered": delivered, "shop_order_id": so.shop_order_id,
               "line_ids": [r.line_id for r in rows]}
        if before < delivered:  # quantity_on_hand never drops below RESERVED, so this means the data was changed outside the app
            new["shortage"] = delivered - before
            logger.warning("batch %s: delivered %s but only %s on hand", batch.batch_id, delivered, before)
        session.flush()
        record(session, actor, "BATCH", batch.batch_id, "DELIVER", old={"quantity_on_hand": before}, new=new)


# --- deliveries made before the change ---------------------------------------------------------------------

@dataclass
class Correction:
    batch_id: int
    batch_code: str
    product_id: int
    on_hand: int
    reserved: int
    missing: int = 0                                   # delivered, never subtracted
    line_ids: list[int] = field(default_factory=list)
    counted: int = 0                                   # delivered before the shop last typed the quantity itself

    @property
    def corrected(self) -> int:
        """Never below what open orders still hold (so never below zero either)."""
        return max(self.on_hand - self.missing, self.reserved)

    @property
    def oversold(self) -> int:
        return self.corrected - (self.on_hand - self.missing)


def find_corrections(session: Session, include_edited: bool = False, lock: bool = False) -> list[Correction]:
    """Batches with FULFILLED lines that no BATCH audit row accounts for.

    A delivery that is older than the last quantity typed by the shop is left alone unless `include_edited`: the shop
    counted after it, so its number may already be without those goods."""
    batch_ids = list(session.scalars(select(StockReservation.batch_id).where(
        StockReservation.status == ReservationStatus.FULFILLED.value).distinct()))
    if lock:
        rules.lock_batches(session, batch_ids)
    done: dict[int, set[int]] = defaultdict(set)
    typed: dict[int, int] = {}
    for row in session.scalars(select(AuditLog).where(
            AuditLog.entity_name == "BATCH", AuditLog.action.in_(("DELIVER", "CORRECT_STOCK", "UPDATE"))).order_by(AuditLog.log_id)):
        new = json.loads(row.new_value or "{}")
        if row.action != "UPDATE":
            done[int(row.entity_id)].update(new["line_ids"])
        elif "quantity_on_hand" in new:
            typed[int(row.entity_id)] = row.log_id
    delivered_at = {int(e): i for e, i in session.execute(select(AuditLog.entity_id, AuditLog.log_id).where(
        AuditLog.entity_name == "SHOP_ORDER", AuditLog.action.in_(("DELIVER", "PICKUP_CONFIRM"))).order_by(AuditLog.log_id))}
    found: dict[int, Correction] = {}
    reserved = rules.reserved_quantities(session, batch_ids)
    for line_id, quantity, shop_order_id, batch in session.execute(
            select(StockReservation.line_id, StockReservation.quantity, OrderLine.shop_order_id, Batch)
            .join(OrderLine, OrderLine.line_id == StockReservation.line_id).join(Batch, Batch.batch_id == StockReservation.batch_id)
            .where(StockReservation.status == ReservationStatus.FULFILLED.value).order_by(Batch.batch_id, StockReservation.line_id)
            .execution_options(populate_existing=True)):
        if line_id in done[batch.batch_id]:
            continue
        c = found.setdefault(batch.batch_id, Correction(batch.batch_id, batch.batch_code, batch.product_id, batch.quantity_on_hand,
                                                        reserved.get(batch.batch_id, 0)))
        if not include_edited and typed.get(batch.batch_id, 0) > delivered_at.get(shop_order_id, 0):
            c.counted += quantity
        else:
            c.missing += quantity
            c.line_ids.append(line_id)
    return list(found.values())


def apply_corrections(session: Session, include_edited: bool = False) -> list[Correction]:
    """Locks the batches, looks again, then subtracts. A delivery that commits meanwhile has its own DELIVER row."""
    changed = [c for c in find_corrections(session, include_edited, lock=True) if c.missing]
    for c in changed:
        batch = session.get(Batch, c.batch_id)
        batch.quantity_on_hand, batch.updated_at = c.corrected, clock.now()
        session.flush()
        new = {"quantity_on_hand": c.corrected, "delivered": c.missing, "line_ids": c.line_ids}
        if c.oversold:
            new["shortage"] = c.oversold
        record(session, Actor.system(), "BATCH", c.batch_id, "CORRECT_STOCK", old={"quantity_on_hand": c.on_hand}, new=new,
               reason="Trừ hàng của các đơn đã giao trước khi hệ thống tự trừ tồn")
    return changed


def shop_names(session: Session, product_ids: list[int]) -> dict[int, str]:
    """product_id → shop, for the list the command prints."""
    from app.models import Seller

    return dict(session.execute(select(Product.product_id, Seller.shop_name).join(Seller, Seller.seller_id == Product.seller_id)
                                .where(Product.product_id.in_(product_ids))).all())
