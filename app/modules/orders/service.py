"""UC12 (cart, per-shop delivery quotes) and UC05 (place an order).

Order confirmation is one transaction (ERD §8; Decisions 2026-12-15 M4). Lock order: the buyer's CART_ITEM rows, the
PRODUCT rows shared, the quotes, the BATCH rows, the SELLER rows shared (each by id). A suspension or a hide (UC16, UC18)
that commits first refuses the order; one that comes second waits for it. SELLER is last because every other writer reaches
it last too (foreign key of its audit row). Then purchasability, prices, quotes and stock are checked on the locked rows,
ORDER, SHOP_ORDER, ORDER_LINE and STOCK_RESERVATION are written and the cart is emptied."""

import hashlib
import uuid
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import delete, exists, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import clock
from app.core.db import new_session
from app.core.errors import Conflict, Invalid, NotFound
from app.integrations import delivery
from app.models import (
    Address,
    Batch,
    CartItem,
    DeliveryQuote,
    Order,
    OrderLine,
    PaymentTxn,
    Product,
    ProductReview,
    ProductVersion,
    Refund,
    Seller,
    ShopOrder,
    StockReservation,
)
from app.models.enums import (
    FulfillmentType,
    PaymentMethod,
    QuoteStatus,
    ReservationStatus,
    ResultStatus,
    ShopOrderStatus,
    TxnType,
)
from app.modules.orders import schemas
from app.modules.products import rules
from app.shared.audit import Actor, record
from app.shared.notify import notify

QUOTE_LIFETIME = timedelta(minutes=30)  # Decision #36
PAYMENT_WINDOW = timedelta(minutes=30)  # ERD §8 order lifecycle


# --- shared helpers ---------------------------------------------------------------------------------

def _own_address(session: Session, buyer_id: int, address_id: int) -> Address:
    address = session.get(Address, address_id)
    if address is None or address.buyer_id != buyer_id:
        raise NotFound("ADDRESS_NOT_FOUND", "Không tìm thấy địa chỉ.")
    return address


def _cart(session: Session, buyer_id: int, lock: bool = False) -> list[CartItem]:
    stmt = select(CartItem).where(CartItem.buyer_id == buyer_id).order_by(CartItem.product_id)
    if lock:
        stmt = stmt.with_for_update()
    return list(session.scalars(stmt))


def _display_version(session: Session, product_id: int) -> ProductVersion:
    return rules.latest_submitted_version(session, product_id) or rules.latest_version(session, product_id)


def cart_signature(lines: list[tuple[int, int, Decimal]]) -> str:
    """SHA-256 of the sorted product_id:quantity:current_price of one shop's lines (#38)."""
    text = "|".join(f"{p}:{q}:{int(price)}" for p, q, price in sorted(lines))
    return hashlib.sha256(text.encode()).hexdigest()


def _by_shop(session: Session, items: list[CartItem]) -> dict[int, list[tuple[CartItem, Product]]]:
    shops: dict[int, list[tuple[CartItem, Product]]] = defaultdict(list)
    for item in items:
        product = session.get(Product, item.product_id)
        shops[product.seller_id].append((item, product))
    return dict(sorted(shops.items()))


def _hold(session: Session, column, ids: list[int]) -> None:
    """Shared locks by id, rows read again after the wait: checkouts run side by side, whoever changes the row waits."""
    session.scalars(select(column.class_).where(column.in_(ids)).order_by(column).with_for_update(read=True)
                    .execution_options(populate_existing=True)).all()


def _refuse_unavailable(session: Session, shops: dict[int, list[tuple[CartItem, Product]]], today) -> None:
    unavailable = [{"product_id": p.product_id} for lines in shops.values() for _, p in lines
                   if rules.purchase_blocks(session, p, today)]
    if unavailable:
        raise Conflict("CART_HAS_UNAVAILABLE_ITEMS", "Có sản phẩm trong giỏ không còn mua được, vui lòng sửa giỏ hàng.",
                       details=unavailable)


def _signature(lines: list[tuple[CartItem, Product]]) -> str:
    return cart_signature([(p.product_id, i.quantity, p.current_price) for i, p in lines])


def _expire_stale_quotes(buyer_id: int) -> None:
    """Mark this buyer's past-due QUOTED quotes EXPIRED (#36). Own short transaction, so the mark
    stays even when the request that noticed it is refused."""
    s = new_session()
    try:
        s.execute(update(DeliveryQuote).where(DeliveryQuote.buyer_id == buyer_id,
                                              DeliveryQuote.status == QuoteStatus.QUOTED.value,
                                              DeliveryQuote.expires_at <= clock.now())
                  .values(status=QuoteStatus.EXPIRED.value))
        s.commit()
    finally:
        s.close()


# --- cart (UC12) ---------------------------------------------------------------------------------------

def get_cart(session: Session, buyer_id: int) -> schemas.CartOut:
    today = clock.today()
    shops = []
    for seller_id, lines in _by_shop(session, _cart(session, buyer_id)).items():
        out = []
        for item, product in lines:
            blocks = rules.purchase_blocks(session, product, today)
            available = rules.sellable_quantity(session, product.product_id, today)
            out.append(schemas.CartLineOut(
                product_id=product.product_id, product_name=_display_version(session, product.product_id).product_name,
                quantity=item.quantity, price_at_add=int(item.price_at_add), current_price=int(product.current_price),
                price_changed=item.price_at_add != product.current_price, purchasable=not blocks,
                available_quantity=available, short=item.quantity > available))
        shops.append(schemas.CartShopOut(seller_id=seller_id, shop_name=session.get(Seller, seller_id).shop_name,
                                         goods_total=sum(ln.current_price * ln.quantity for ln in out), lines=out))
    return schemas.CartOut(shops=shops, goods_total=sum(s.goods_total for s in shops),
                           item_count=sum(ln.quantity for s in shops for ln in s.lines))


def put_item(session: Session, buyer_id: int, product_id: int, quantity: int) -> schemas.CartOut:
    """Add a product or change its quantity (#41: purchasable, quantity ≤ sellable quantity)."""
    product = session.get(Product, product_id)
    if product is None:
        raise NotFound("PRODUCT_NOT_FOUND", "Không tìm thấy sản phẩm.")
    today = clock.today()
    if rules.purchase_blocks(session, product, today):
        raise Conflict("PRODUCT_NOT_PURCHASABLE", "Sản phẩm hiện không mua được.")
    available = rules.sellable_quantity(session, product_id, today)
    if quantity > available:
        raise Conflict("INSUFFICIENT_STOCK", "Không đủ hàng cho số lượng yêu cầu.",
                       details=[{"product_id": product_id, "requested": quantity, "available": available}])
    item = session.get(CartItem, (buyer_id, product_id))
    if item is None:
        session.add(CartItem(buyer_id=buyer_id, product_id=product_id, quantity=quantity,
                             price_at_add=product.current_price, added_at=clock.now()))
    else:
        item.quantity = quantity
    session.flush()
    return get_cart(session, buyer_id)


def remove_item(session: Session, buyer_id: int, product_id: int) -> schemas.CartOut:
    item = session.get(CartItem, (buyer_id, product_id))
    if item is None:
        raise NotFound("CART_ITEM_NOT_FOUND", "Sản phẩm này không có trong giỏ hàng.")
    session.delete(item)
    session.flush()
    return get_cart(session, buyer_id)


def confirm_prices(session: Session, buyer_id: int) -> schemas.CartOut:
    """YC-05 / #40: the buyer accepts the current prices."""
    for item in _cart(session, buyer_id):
        item.price_at_add = session.get(Product, item.product_id).current_price
    session.flush()
    return get_cart(session, buyer_id)


# --- quotes (UC12 steps 2–4) ----------------------------------------------------------------------------

MIXED = "MIXED"


def summary(kinds) -> str:
    """orders.fulfillment_type: DELIVERY or PICKUP when every shop order has that kind, else MIXED. A derived value
    (controlled redundancy kept for backward compatibility), written only by place_order with the shop orders."""
    kinds = set(kinds)
    return kinds.pop() if len(kinds) == 1 else MIXED


def shop_kinds(shop_ids, default: str, chosen: dict[int, str] | None) -> dict[int, str]:
    """Each shop in the cart gets its chosen kind, else the default; a chosen shop that is not in the cart is refused."""
    chosen = chosen or {}
    unknown = [{"seller_id": s} for s in chosen if s not in shop_ids]
    if unknown:
        raise Invalid("SHOP_NOT_IN_CART", "Có cửa hàng được chọn cách nhận hàng nhưng không có trong giỏ.", details=unknown)
    return {s: chosen.get(s, default) for s in shop_ids}


def request_quotes(session: Session, buyer_id: int, address_id: int, fulfillment_type: str = "DELIVERY",
                   chosen: dict[int, str] | None = None) -> schemas.QuoteSetOut:
    address = _own_address(session, buyer_id, address_id)
    items = _cart(session, buyer_id)
    if not items:
        raise Invalid("CART_EMPTY", "Giỏ hàng đang trống.")
    by_shop = _by_shop(session, items)
    kinds = shop_kinds(by_shop, fulfillment_type, chosen)
    _expire_stale_quotes(buyer_id)
    partner = delivery.get_partner()
    buyer_province = delivery.normalize_province(address.province)
    shops = []
    for seller_id, lines in by_shop.items():
        seller = session.get(Seller, seller_id)
        kind = kinds[seller_id]
        now = clock.now()
        quote = DeliveryQuote(buyer_id=buyer_id, address_id=address_id, seller_id=seller_id, cart_signature=_signature(lines),
                              request_ref=uuid.uuid4().hex, status=QuoteStatus.AWAITING.value, requested_at=now)
        session.add(quote)
        session.flush()  # request_ref is saved before the partner is asked (§8)
        if kind == FulfillmentType.PICKUP.value:
            quote.partner_ref = f"{PICKUP_PREFIX}{quote.request_ref[:16].upper()}"
            quote.status, quote.fee, quote.expires_at = QuoteStatus.QUOTED.value, Decimal(0), now + QUOTE_LIFETIME
        else:
            answer = partner.quote(delivery.QuoteRequest(
                request_ref=quote.request_ref, pickup_province=delivery.pickup_province(seller.pickup_address),
                buyer_province=buyer_province, item_count=sum(i.quantity for i, _ in lines)))
            quote.partner_ref = answer.partner_ref
            if answer.status == QuoteStatus.QUOTED.value:
                quote.status, quote.fee, quote.expires_at = QuoteStatus.QUOTED.value, answer.fee, now + QUOTE_LIFETIME
            else:
                quote.status = answer.status
        session.flush()
        shops.append(schemas.ShopQuoteOut(
            seller_id=seller_id, shop_name=seller.shop_name, quote_id=quote.quote_id, status=quote.status,
            fee=int(quote.fee) if quote.fee is not None else None, expires_at=quote.expires_at,
            goods_total=sum(int(p.current_price) * i.quantity for i, p in lines), fulfillment_type=kind,
            pickup_address=seller.pickup_address if kind == FulfillmentType.PICKUP.value else None))
    ready = all(s.status == QuoteStatus.QUOTED.value for s in shops)
    goods = sum(s.goods_total for s in shops)
    delivery_total = sum(s.fee for s in shops) if ready else None
    return schemas.QuoteSetOut(address_id=address_id, fulfillment_type=summary(kinds.values()), shops=shops, goods_total=goods, delivery_total=delivery_total,
                               grand_total=goods + delivery_total if ready else None, ready=ready)


def delete_unused_quotes(session: Session, address_id: int) -> None:
    """Before an address is deleted: its quotes no shop order uses go with it; a used one keeps the
    address (ADDRESS_IN_USE)."""
    used = session.scalar(select(exists().where(ShopOrder.quote_id == DeliveryQuote.quote_id,
                                                DeliveryQuote.address_id == address_id)))
    if used:
        raise Conflict("ADDRESS_IN_USE", "Địa chỉ đã được dùng để báo phí giao hàng nên không xóa được.")
    session.execute(delete(DeliveryQuote).where(DeliveryQuote.address_id == address_id))


# --- orders (UC05) -----------------------------------------------------------------------------------------

PICKUP_PREFIX = "PICKUP-"


def is_pickup_quote(quote: DeliveryQuote) -> bool:
    return (quote.partner_ref or "").startswith(PICKUP_PREFIX)


def _usable_quote(session: Session, buyer_id: int, address_id: int, seller_id: int, signature: str,
                  fulfillment_type: str = FulfillmentType.DELIVERY.value) -> DeliveryQuote | None:
    """The shop's LATEST quote for this buyer, address and cart_signature not used by a shop order (§8), if it is
    QUOTED, unexpired and of the kind chosen for the shop. An older quote never stands in: after the buyer switches a
    shop's tab only the new quote counts, so a PICKUP quote (fee 0) never pays for a DELIVERY shop order, nor the other
    way round."""
    quote = session.scalars(
        select(DeliveryQuote).where(
            DeliveryQuote.buyer_id == buyer_id, DeliveryQuote.address_id == address_id, DeliveryQuote.seller_id == seller_id,
            DeliveryQuote.cart_signature == signature, ~exists().where(ShopOrder.quote_id == DeliveryQuote.quote_id))
        .order_by(DeliveryQuote.quote_id.desc()).limit(1).with_for_update()
    ).first()
    if quote is None or quote.status != QuoteStatus.QUOTED.value or quote.expires_at is None or quote.expires_at <= clock.now():
        return None
    return quote if is_pickup_quote(quote) == (fulfillment_type == FulfillmentType.PICKUP.value) else None


def _allocate(batches: list[Batch], reserved: dict[int, int], quantity: int, today) -> list[tuple[Batch, int]] | None:
    """FEFO over sellable batches (#39); None when the quantity is not available."""
    plan, left = [], quantity
    for b in sorted(batches, key=lambda b: (b.expiry_date, b.batch_id)):
        r = reserved.get(b.batch_id, 0)
        if left == 0 or not rules.is_sellable(b, r, today):
            continue
        take = min(left, rules.available(b, r))
        plan.append((b, take))
        left -= take
    return plan if left == 0 else None


def _existing(session: Session, buyer_id: int, request_key: str) -> Order | None:
    order = session.scalars(select(Order).where(Order.request_key == request_key)).first()
    if order is not None and order.buyer_id != buyer_id:
        raise Conflict("REQUEST_KEY_TAKEN", "Mã yêu cầu đã được dùng.")
    return order


def place_order(session: Session, buyer_id: int, data: schemas.OrderIn) -> tuple[schemas.OrderOut, bool]:
    """Returns (order, created). A resubmitted request_key of the same buyer returns the order already
    created; another buyer's key is refused."""
    order = _existing(session, buyer_id, data.request_key)
    if order is not None:
        return order_out(session, order), False

    items = _cart(session, buyer_id, lock=True)  # 1st lock: the buyer's cart rows
    if not items:
        order = _existing(session, buyer_id, data.request_key)  # a parallel twin may have just created it
        if order is not None:
            return order_out(session, order), False
        raise Invalid("CART_EMPTY", "Giỏ hàng đang trống.")
    address = _own_address(session, buyer_id, data.address_id)
    today = clock.today()

    product_ids = [i.product_id for i in items]
    _hold(session, Product.product_id, product_ids)  # 2nd lock: products
    shops = _by_shop(session, items)
    kinds = shop_kinds(shops, data.fulfillment_type, data.shops)
    _refuse_unavailable(session, shops, today)
    repriced = [{"product_id": p.product_id, "price_at_add": int(i.price_at_add), "current_price": int(p.current_price)}
                for lines in shops.values() for i, p in lines if i.price_at_add != p.current_price]
    if repriced:
        raise Conflict("PRICE_CHANGED", "Giá đã thay đổi, vui lòng xác nhận lại giá.", details=repriced)

    _expire_stale_quotes(buyer_id)
    quotes = {seller_id: _usable_quote(session, buyer_id, address.address_id, seller_id, _signature(lines), kinds[seller_id])
              for seller_id, lines in shops.items()}
    missing = [{"seller_id": s} for s, q in quotes.items() if q is None]
    if missing:
        raise Conflict("QUOTE_REQUIRED", "Cần lấy lại phí giao hàng cho giỏ hàng và địa chỉ này.", details=missing)

    batches = rules.lock_batches(session, list(session.scalars(  # 4th lock, after the quotes: batches by batch_id, read again after the lock
        select(Batch.batch_id).where(Batch.product_id.in_(product_ids)))))
    _hold(session, Seller.seller_id, list(shops))  # last lock: the shops
    reserved = rules.reserved_quantities(session, [b.batch_id for b in batches])
    plans, short = {}, []
    for item in items:
        mine = [b for b in batches if b.product_id == item.product_id]
        plan = _allocate(mine, reserved, item.quantity, today)
        if plan is None:
            available = sum(rules.available(b, reserved.get(b.batch_id, 0)) for b in mine
                            if rules.is_sellable(b, reserved.get(b.batch_id, 0), today))
            short.append({"product_id": item.product_id, "requested": item.quantity, "available": available})
        else:
            plans[item.product_id] = plan
    if short:
        raise Conflict("INSUFFICIENT_STOCK", "Không đủ hàng cho số lượng yêu cầu.", details=short)
    _refuse_unavailable(session, shops, today)  # again: a shop may have been suspended while the locks were awaited

    now = clock.now()
    order = Order(buyer_id=buyer_id, request_key=data.request_key, ship_name=address.recipient_name, ship_phone=address.phone,
                  ship_address=f"{address.street}, {address.ward}, {address.province}", payment_method=data.payment_method,
                  fulfillment_type=summary(kinds.values()), placed_at=now)  # derived, never updated later
    try:
        with session.begin_nested():
            session.add(order)
            session.flush()
    except IntegrityError:  # same key inserted meanwhile by another buyer's request
        raise Conflict("REQUEST_KEY_TAKEN", "Mã yêu cầu đã được dùng.") from None
    for seller_id, lines in shops.items():
        shop_order = ShopOrder(order_id=order.order_id, seller_id=seller_id, quote_id=quotes[seller_id].quote_id,
                               fulfillment_type=kinds[seller_id], status=ShopOrderStatus.PLACED.value, status_updated_at=now)
        session.add(shop_order)
        session.flush()
        for item, product in lines:
            version = rules.latest_submitted_version(session, product.product_id)
            line = OrderLine(shop_order_id=shop_order.shop_order_id, version_id=version.version_id,
                             quantity=item.quantity, unit_price=product.current_price)
            session.add(line)
            session.flush()
            for batch, qty in plans[product.product_id]:
                session.add(StockReservation(line_id=line.line_id, batch_id=batch.batch_id, quantity=qty,
                                             status=ReservationStatus.RESERVED.value, reserved_at=now))
        notify("SELLER", seller_id, "SHOP_ORDER_PLACED", {"shop_order_id": shop_order.shop_order_id})
    session.execute(delete(CartItem).where(CartItem.buyer_id == buyer_id))
    session.flush()
    out = order_out(session, order)
    record(session, Actor.buyer(buyer_id), "ORDER", order.order_id, "PLACE",
           new={"payment_method": out.payment_method, "fulfillment_type": out.fulfillment_type,
                "shop_fulfillment": {str(s): k for s, k in kinds.items()},
                "grand_total": out.grand_total, "shop_order_ids": [s.shop_order_id for s in out.shop_orders]})
    return out, True


# --- reading orders ---------------------------------------------------------------------------------------

def _pickup_address(session: Session, so: ShopOrder) -> str | None:
    """PICKUP: the shop's ship-from address, the one quotes use (merge/integration C.14)."""
    if so.fulfillment_type != FulfillmentType.PICKUP.value:
        return None
    return session.get(Seller, so.seller_id).pickup_address


def _shop_order_fields(session: Session, so: ShopOrder) -> dict:
    from app.modules.orders import fulfilment  # fulfilment imports this module

    lines = []
    reviewed = set(session.scalars(select(ProductReview.line_id).join(OrderLine, OrderLine.line_id == ProductReview.line_id)
                                   .where(OrderLine.shop_order_id == so.shop_order_id)))
    for line in session.scalars(select(OrderLine).where(OrderLine.shop_order_id == so.shop_order_id).order_by(OrderLine.line_id)):
        version = session.get(ProductVersion, line.version_id)
        lines.append(schemas.OrderLineOut(line_id=line.line_id, product_id=version.product_id, version_id=version.version_id,
                                          product_name=version.product_name, quantity=line.quantity,
                                          unit_price=int(line.unit_price), reviewed=line.line_id in reviewed))
    return {"shop_order_id": so.shop_order_id, "seller_id": so.seller_id,
            "shop_name": session.get(Seller, so.seller_id).shop_name, "status": so.status,
            "fulfillment_type": so.fulfillment_type or FulfillmentType.DELIVERY.value,
            "status_updated_at": so.status_updated_at, "cancelled_by": so.cancelled_by, "cancel_reason": so.cancel_reason, "delivery_fee": int(session.get(DeliveryQuote, so.quote_id).fee),
            "goods_total": sum(ln.unit_price * ln.quantity for ln in lines), "lines": lines,
            "pickup_address": _pickup_address(session, so),
            "refunds": [refund_out(r) for r in session.scalars(
                select(Refund).where(Refund.shop_order_id == so.shop_order_id).order_by(Refund.refund_id))],
            **fulfilment.tracking_fields(session, so)}


def pickup_code(session: Session, so: ShopOrder) -> str | None:
    quote = session.get(DeliveryQuote, so.quote_id)
    return quote.partner_ref if quote is not None and is_pickup_quote(quote) else None


def order_out(session: Session, order: Order, with_pickup_code: bool = False) -> schemas.OrderOut:
    """with_pickup_code: only the buyer's order detail shows the pickup code (merge/integration C.9)."""
    shop_orders = [schemas.ShopOrderOut(**_shop_order_fields(session, so),
                                        pickup_code=pickup_code(session, so) if with_pickup_code else None)
                   for so in session.scalars(
        select(ShopOrder).where(ShopOrder.order_id == order.order_id).order_by(ShopOrder.shop_order_id))]
    goods = sum(s.goods_total for s in shop_orders)
    fees = sum(s.delivery_fee for s in shop_orders)
    charges = list(session.scalars(select(PaymentTxn).where(PaymentTxn.order_id == order.order_id,
                                                            PaymentTxn.txn_type == TxnType.CHARGE.value)
                                   .order_by(PaymentTxn.txn_id)))
    online = order.payment_method == PaymentMethod.ONLINE.value
    return schemas.OrderOut(order_id=order.order_id, request_key=order.request_key, payment_method=order.payment_method,
                            fulfillment_type=order.fulfillment_type or "DELIVERY", placed_at=order.placed_at, ship_name=order.ship_name, ship_phone=order.ship_phone,
                            ship_address=order.ship_address, goods_total=goods, delivery_total=fees, grand_total=goods + fees,
                            payment_status=payment_status(order, charges),
                            pay_before=order.placed_at + PAYMENT_WINDOW if online else None,
                            payments=[payment_out(t) for t in charges], shop_orders=shop_orders)


def refund_out(r: Refund) -> schemas.RefundOut:
    return schemas.RefundOut(refund_id=r.refund_id, shop_order_id=r.shop_order_id, complaint_id=r.complaint_id,
                             amount=int(r.amount), reason=r.reason, status=r.status, opened_at=r.opened_at,
                             decided_at=r.decided_at)


def payment_out(txn: PaymentTxn, page: str | None = None) -> schemas.PaymentOut:
    return schemas.PaymentOut(txn_id=txn.txn_id, request_ref=txn.request_ref, amount=int(txn.amount), send_status=txn.send_status,
                              result_status=txn.result_status, is_simulated=txn.is_simulated, requested_at=txn.requested_at,
                              confirmed_at=txn.confirmed_at, payment_page=page)


def payment_status(order: Order, charges: list[PaymentTxn]) -> str:
    if order.payment_method != PaymentMethod.ONLINE.value:
        return "NOT_REQUIRED"
    statuses = {t.result_status for t in charges}
    for status, label in ((ResultStatus.SUCCESS, "PAID"), (ResultStatus.NEEDS_CHECK, "NEEDS_CHECK"),
                          (ResultStatus.PENDING, "PENDING")):
        if status.value in statuses:
            return label
    return "UNPAID"


def list_orders(session: Session, buyer_id: int) -> list[schemas.OrderOut]:
    return [order_out(session, o) for o in session.scalars(
        select(Order).where(Order.buyer_id == buyer_id).order_by(Order.order_id.desc()))]


def get_order(session: Session, buyer_id: int, order_id: int) -> schemas.OrderOut:
    order = session.get(Order, order_id)
    if order is None or order.buyer_id != buyer_id:
        raise NotFound("ORDER_NOT_FOUND", "Không tìm thấy đơn hàng.")
    return order_out(session, order, with_pickup_code=True)


def seller_orders(session: Session, seller_id: int) -> list[schemas.SellerShopOrderOut]:
    out = []
    for so in session.scalars(select(ShopOrder).where(ShopOrder.seller_id == seller_id).order_by(ShopOrder.shop_order_id.desc())):
        order = session.get(Order, so.order_id)
        out.append(schemas.SellerShopOrderOut(
            **_shop_order_fields(session, so), order_id=order.order_id, payment_method=order.payment_method,
            placed_at=order.placed_at, ship_name=order.ship_name, ship_phone=order.ship_phone, ship_address=order.ship_address))
    return out
