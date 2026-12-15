"""UC11 · Manage account and addresses."""

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import clock
from app.core.errors import Conflict, Forbidden, NotFound
from app.core.security import hash_password, verify_password
from app.models import Address, Buyer
from app.models.enums import AccountStatus
from app.modules.buyers import schemas
from app.shared.audit import Actor, record


def register(session: Session, data: schemas.BuyerRegisterIn) -> Buyer:
    if session.scalar(select(func.count()).select_from(Buyer).where(func.lower(Buyer.email) == data.email)):
        raise Conflict("EMAIL_TAKEN", "Email đã được dùng cho một tài khoản người mua khác.")
    buyer = Buyer(full_name=data.full_name, email=data.email, phone=data.phone, password_hash=hash_password(data.password),
                  account_status=AccountStatus.ACTIVE.value, created_at=clock.now())
    session.add(buyer)
    try:
        session.flush()
    except IntegrityError as exc:  # a parallel registration won the UNIQUE(email)
        raise Conflict("EMAIL_TAKEN", "Email đã được dùng cho một tài khoản người mua khác.") from exc
    record(session, Actor.buyer(buyer.buyer_id), "BUYER", buyer.buyer_id, "REGISTER",
           new={"full_name": buyer.full_name, "email": buyer.email, "phone": buyer.phone})
    return buyer


def update_profile(session: Session, buyer: Buyer, data: schemas.BuyerUpdateIn) -> Buyer:
    changes = data.model_dump(exclude_unset=True)
    old = {k: getattr(buyer, k) for k in changes}
    for k, v in changes.items():
        if k == "full_name" and v is None:
            continue
        setattr(buyer, k, v)
    new = {k: getattr(buyer, k) for k in changes}
    if old != new:
        record(session, Actor.buyer(buyer.buyer_id), "BUYER", buyer.buyer_id, "UPDATE_PROFILE", old=old, new=new)
    return buyer


def change_password(session: Session, buyer: Buyer, data: schemas.PasswordChangeIn) -> None:
    if not verify_password(data.current_password, buyer.password_hash):
        raise Forbidden("WRONG_PASSWORD", "Mật khẩu hiện tại không đúng.")
    buyer.password_hash = hash_password(data.new_password)
    record(session, Actor.buyer(buyer.buyer_id), "BUYER", buyer.buyer_id, "CHANGE_PASSWORD")


# --- addresses ---------------------------------------------------------------------

def _lock_buyer(session: Session, buyer_id: int) -> None:
    """Serialises address changes of one buyer, so at most one address stays default."""
    session.execute(select(Buyer.buyer_id).where(Buyer.buyer_id == buyer_id).with_for_update())


def list_addresses(session: Session, buyer_id: int) -> list[Address]:
    return list(session.scalars(select(Address).where(Address.buyer_id == buyer_id).order_by(Address.address_id)))


def _own_address(session: Session, buyer_id: int, address_id: int) -> Address:
    address = session.get(Address, address_id)
    if address is None or address.buyer_id != buyer_id:  # another buyer's address looks like a missing one
        raise NotFound("ADDRESS_NOT_FOUND", "Không tìm thấy địa chỉ.")
    return address


def _clear_default(session: Session, buyer_id: int, except_id: int | None = None) -> None:
    stmt = update(Address).where(Address.buyer_id == buyer_id, Address.is_default.is_(True))
    if except_id is not None:
        stmt = stmt.where(Address.address_id != except_id)
    session.execute(stmt.values(is_default=False))


def add_address(session: Session, buyer_id: int, data: schemas.AddressIn) -> Address:
    _lock_buyer(session, buyer_id)
    has_any = bool(session.scalar(select(func.count()).select_from(Address).where(Address.buyer_id == buyer_id)))
    make_default = data.is_default or not has_any
    if make_default:
        _clear_default(session, buyer_id)
    address = Address(buyer_id=buyer_id, **data.model_dump(exclude={"is_default"}), is_default=make_default)
    session.add(address)
    session.flush()
    record(session, Actor.buyer(buyer_id), "ADDRESS", address.address_id, "CREATE",
           new=schemas.AddressOut.model_validate(address).model_dump())
    return address


def update_address(session: Session, buyer_id: int, address_id: int, data: schemas.AddressUpdateIn) -> Address:
    _lock_buyer(session, buyer_id)
    address = _own_address(session, buyer_id, address_id)
    old = schemas.AddressOut.model_validate(address).model_dump()
    changes = {k: v for k, v in data.model_dump(exclude_unset=True).items() if v is not None}
    if changes.get("is_default") is True:
        _clear_default(session, buyer_id, except_id=address_id)
    elif changes.get("is_default") is False and address.is_default:
        changes.pop("is_default")  # the default can only move by choosing another address
    for k, v in changes.items():
        setattr(address, k, v)
    session.flush()
    new = schemas.AddressOut.model_validate(address).model_dump()
    if old != new:
        record(session, Actor.buyer(buyer_id), "ADDRESS", address_id, "UPDATE", old=old, new=new)
    return address


def delete_address(session: Session, buyer_id: int, address_id: int) -> None:
    _lock_buyer(session, buyer_id)
    address = _own_address(session, buyer_id, address_id)
    old = schemas.AddressOut.model_validate(address).model_dump()
    was_default = address.is_default
    from app.modules.orders.service import delete_unused_quotes  # orders imports nothing from buyers
    delete_unused_quotes(session, address_id)
    try:
        with session.begin_nested():
            session.delete(address)
            session.flush()
    except IntegrityError as exc:  # already used by a delivery quote; past orders keep their own snapshot
        raise Conflict("ADDRESS_IN_USE", "Địa chỉ đã được dùng để báo phí giao hàng nên không xóa được.") from exc
    if was_default:
        nxt = session.scalars(select(Address).where(Address.buyer_id == buyer_id).order_by(Address.address_id)).first()
        if nxt is not None:
            nxt.is_default = True
    record(session, Actor.buyer(buyer_id), "ADDRESS", address_id, "DELETE", old=old)
