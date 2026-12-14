"""AUDIT_LOG writer. Call it inside the same transaction as the change it records (ERD §7b)."""

import json
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from app.core import clock
from app.models import AuditLog
from app.models.enums import ActorType


@dataclass(frozen=True)
class Actor:
    type: ActorType
    id: int | None = None

    @classmethod
    def buyer(cls, buyer_id: int) -> "Actor":
        return cls(ActorType.BUYER, buyer_id)

    @classmethod
    def seller(cls, seller_id: int) -> "Actor":
        return cls(ActorType.SELLER, seller_id)

    @classmethod
    def staff(cls, staff_id: int) -> "Actor":
        return cls(ActorType.STAFF, staff_id)

    @classmethod
    def system(cls) -> "Actor":
        return cls(ActorType.SYSTEM)

    @classmethod
    def partner(cls) -> "Actor":
        return cls(ActorType.PARTNER)


def _dump(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, default=str, sort_keys=True)


def record(session: Session, actor: Actor, entity_name: str, entity_id: Any, action: str,
           old: Any = None, new: Any = None, reason: str | None = None) -> AuditLog:
    row = AuditLog(
        actor_type=actor.type.value,
        buyer_id=actor.id if actor.type is ActorType.BUYER else None,
        seller_id=actor.id if actor.type is ActorType.SELLER else None,
        staff_id=actor.id if actor.type is ActorType.STAFF else None,
        entity_name=entity_name,
        entity_id=str(entity_id),
        action=action,
        old_value=_dump(old),
        new_value=_dump(new),
        reason=reason,
        logged_at=clock.now(),
    )
    session.add(row)
    return row
