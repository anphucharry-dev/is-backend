import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link, useParams } from 'react-router-dom'
import { messageOf } from '../api/client'
import { useBuyerApi, useOrder } from '../api/buyer'
import type { OrderLineOut, ShopOrderOut } from '../api/types'
import { LimitedText, WhyClosed } from '../components/LimitedText'
import { StarInput } from '../components/Stars'
import { Empty, ErrorState, Loading } from '../components/States'
import { useToast } from '../components/Toast'
import { vnd, when } from '../lib/format'
import { LIMITS, tooShort } from '../lib/limits'
import { milestone, paymentMethod, paymentStatus, refundStatus, shopOrderStatus } from '../lib/labels'

function Timeline({ shop: full }: { shop: ShopOrderOut }) {
  const shop = { ...full, shipments: full.shipments ?? [] }
  const events = shop.shipments.flatMap((s) => s.events.map((e) => ({ ...e, waybill: s.waybill_code, partner: s.partner_name })))
  const steps = [{ key: 'placed', text: 'Đã gửi đơn', time: null as string | null }]
  events.sort((a, b) => a.event_time.localeCompare(b.event_time))
  return (
    <div className="tracking">
      {shop.shipments.map((s) => (
        <p key={s.shipment_id} className="muted">
          Vận đơn {s.waybill_code ?? '(đang tạo)'} · {s.partner_name}
          {s.promised_at && <> · dự kiến {when(s.promised_at)}</>}
        </p>
      ))}
      {events.length === 0 ? (
        <p className="muted">{shop.shipments.length ? 'Chưa có cập nhật vận chuyển.' : steps[0].text + '. Chưa có vận đơn.'}</p>
      ) : (
        <ol className="timeline">
          {events.map((e) => (
            <li key={e.event_id}>
              <b>{milestone(e.milestone)}</b>
              <span className="muted">{when(e.event_time)}</span>
            </li>
          ))}
        </ol>
      )}
    </div>
  )
}

function ReviewForm({ line, onDone }: { line: OrderLineOut; onDone: () => void }) {
  const call = useBuyerApi()
  const toast = useToast()
  const [rating, setRating] = useState<number | null>(null)
  const [comment, setComment] = useState('')
  const send = useMutation({
    mutationFn: () => call(`/buyers/me/order-lines/${line.line_id}/review`, { method: 'POST', json: { rating, comment: comment.trim() || null } }),
    onSuccess: () => {
      toast('Đã gửi đánh giá.')
      onDone()
    },
  })
  function submit(e: FormEvent) {
    e.preventDefault()
    send.mutate()
  }
  return (
    <form className="form inline-form" onSubmit={submit}>
      <StarInput name={`rt-${line.line_id}`} legend={`Đánh giá ${line.product_name}`} value={rating} onChange={setRating} />
      <label htmlFor={`cm-${line.line_id}`}>Nhận xét (không bắt buộc)</label>
      <textarea id={`cm-${line.line_id}`} value={comment} onChange={(e) => setComment(e.target.value)} maxLength={1000} rows={3} />
      {send.isError && (
        <p className="err" role="alert">
          {messageOf(send.error)}
        </p>
      )}
      <WhyClosed id={`rw-${line.line_id}`} reason={rating === null && 'Chọn số sao để gửi đánh giá.'} />
      <div className="actions">
        <button type="submit" className="btn btn-primary" disabled={send.isPending || rating === null} aria-describedby={`rw-${line.line_id}`}>
          Gửi đánh giá
        </button>
        <button type="button" className="btn btn-ghost" onClick={onDone}>
          Đóng
        </button>
      </div>
    </form>
  )
}

function ShopBlock({ shop, orderId, pickup }: { shop: ShopOrderOut; orderId: number; pickup: boolean }) {
  const call = useBuyerApi()
  const queries = useQueryClient()
  const toast = useToast()
  const [cancelling, setCancelling] = useState(false)
  const [reason, setReason] = useState('')
  const [reviewing, setReviewing] = useState<number | null>(null)
  const refresh = () => {
    queries.invalidateQueries({ queryKey: ['order', orderId] })
    queries.invalidateQueries({ queryKey: ['orders'] })
    queries.invalidateQueries({ queryKey: ['refunds'] })
  }
  const cancel = useMutation({
    mutationFn: () => call(`/buyers/me/shop-orders/${shop.shop_order_id}/cancel`, { method: 'POST', json: { reason: reason.trim() } }),
    onSuccess: () => {
      setCancelling(false)
      refresh()
      toast('Đã gửi yêu cầu hủy.')
    },
  })
  const receive = useMutation({
    mutationFn: () => call(`/buyers/me/shop-orders/${shop.shop_order_id}/confirm-receipt`, { method: 'POST' }),
    onSuccess: () => {
      refresh()
      toast('Đã xác nhận nhận hàng.')
    },
    onError: (e) => toast(messageOf(e), 'error'),
  })
  const cancelStop = tooShort(reason, LIMITS.order_reason, 'Lý do hủy')
  const canCancel = shop.status === 'PLACED' || shop.status === 'ACCEPTED'
  const delivered = shop.status === 'DELIVERED' || shop.status === 'COMPLETED'
  const canComplain = delivered || (!pickup && shop.status === 'SHIPPING')
  const waitingPickup = pickup && (shop.status === 'PLACED' || shop.status === 'ACCEPTED')
  return (
    <section className="panel" aria-label={`Đơn của ${shop.shop_name}`}>
      <div className="order-head">
        <h2>{shop.shop_name}</h2>
        <span className={`status status-${shop.status.toLowerCase()}`}>{shopOrderStatus(shop.status)}</span>
      </div>
      <p className="muted">
        {pickup && <span className="status">Nhận tại cửa hàng</span>} Cập nhật {when(shop.status_updated_at)}
      </p>
      {pickup && (
        <div className="pickup-box">
          <p>
            Nhận tại: <b>{shop.pickup_address ?? 'cửa hàng chưa ghi địa chỉ lấy hàng'}</b>
          </p>
          {waitingPickup && shop.pickup_code && (
            <p>
              Mã nhận hàng: <span className="pickup-code">{shop.pickup_code}</span>
              <br />
              <span className="muted">
                Đưa mã này cho cửa hàng khi đến nhận. {shop.status === 'ACCEPTED' ? 'Cửa hàng giữ hàng 3 ngày kể từ khi nhận đơn.' : 'Chờ cửa hàng nhận đơn.'}
              </span>
            </p>
          )}
        </div>
      )}
      {shop.reject_reason && <p className="flag flag-bad">Lý do từ chối: {shop.reject_reason}</p>}
      {shop.cancel_reason && <p className="muted">Lý do hủy: {shop.cancel_reason}</p>}
      {shop.status === 'CANCEL_PENDING' && <p className="flag flag-warn">Yêu cầu hủy đang chờ đơn vị vận chuyển trả lời.</p>}
      <ul className="plain">
        {shop.lines.map((l) => (
          <li key={l.line_id} className="order-line">
            <Link to={`/san-pham/${l.product_id}`}>{l.product_name}</Link>
            <span className="muted">
              {vnd(l.unit_price)} x {l.quantity}
            </span>
            <b>{vnd(l.unit_price * l.quantity)}</b>
            {delivered && l.reviewed && <span className="muted">Đã đánh giá</span>}
            {delivered && !l.reviewed && (
              <button type="button" className="btn btn-ghost" onClick={() => setReviewing(reviewing === l.line_id ? null : l.line_id)}>
                Đánh giá
              </button>
            )}
            {reviewing === l.line_id && (
              <div className="line-extra">
                <ReviewForm line={l} onDone={() => setReviewing(null)} />
              </div>
            )}
          </li>
        ))}
      </ul>
      <p className="subtotal">
        Tiền hàng {vnd(shop.goods_total)} · Phí giao {vnd(shop.delivery_fee)}
      </p>
      {!pickup && (
        <>
          <h3>Theo dõi giao hàng</h3>
          <Timeline shop={shop} />
        </>
      )}
      {(shop.refunds ?? []).length > 0 && (
        <>
          <h3>Hoàn tiền</h3>
          <ul className="plain">
            {(shop.refunds ?? []).map((r) => (
              <li key={r.refund_id}>
                {vnd(r.amount)} · {refundStatus(r.status)} · mở {when(r.opened_at)}
              </li>
            ))}
          </ul>
        </>
      )}
      <div className="actions">
        {shop.status === 'DELIVERED' && (
          <button type="button" className="btn btn-primary" onClick={() => receive.mutate()} disabled={receive.isPending}>
            Đã nhận hàng
          </button>
        )}
        {canCancel && !cancelling && (
          <button type="button" className="btn btn-ghost" onClick={() => setCancelling(true)}>
            Hủy đơn của cửa hàng này
          </button>
        )}
        {canComplain && (
          <Link className="btn btn-ghost" to={`/khieu-nai/moi?don=${shop.shop_order_id}`}>
            Khiếu nại
          </Link>
        )}
      </div>
      {cancelling && (
        <form
          className="form"
          onSubmit={(e) => {
            e.preventDefault()
            cancel.mutate()
          }}
        >
          <LimitedText id={`cr-${shop.shop_order_id}`} label="Lý do hủy" value={reason} onChange={setReason} limit={LIMITS.order_reason} />
          {cancel.isError && (
            <p className="err" role="alert">
              {messageOf(cancel.error)}
            </p>
          )}
          <WhyClosed id={`cw-${shop.shop_order_id}`} reason={cancelStop} />
          <div className="actions">
            <button type="submit" className="btn btn-primary" disabled={cancel.isPending || !!cancelStop} aria-describedby={`cw-${shop.shop_order_id}`}>
              Xác nhận hủy
            </button>
            <button type="button" className="btn btn-ghost" onClick={() => setCancelling(false)}>
              Không hủy
            </button>
          </div>
        </form>
      )}
    </section>
  )
}

export function OrderDetail() {
  const id = Number(useParams().id)
  const order = useOrder(id)
  if (!Number.isFinite(id)) return <Empty title="Không tìm thấy đơn hàng" />
  if (order.isLoading) return <Loading />
  if (order.isError) return <ErrorState error={order.error} retry={() => order.refetch()} />
  const o = order.data!
  // Each shop order has its own kind; the order's own value is only a summary (DELIVERY / PICKUP / MIXED).
  const pickup = o.fulfillment_type === 'PICKUP'
  const unpaid = o.payment_method === 'ONLINE' && ['UNPAID', 'PENDING'].includes(o.payment_status) && o.shop_orders.some((s) => s.status === 'PLACED')
  return (
    <div className="wrap narrow">
      <nav className="crumbs" aria-label="Đường dẫn">
        <Link to="/don-hang">Đơn mua</Link>
        <span aria-hidden>/</span>
        <span aria-current="page">Đơn #{o.order_id}</span>
      </nav>
      <h1>Đơn #{o.order_id}</h1>
      <section className="panel">
        <dl className="facts wide">
          <dt>Đặt lúc</dt>
          <dd>{when(o.placed_at)}</dd>
          <dt>Hình thức</dt>
          <dd>{pickup ? 'Nhận tại cửa hàng' : o.fulfillment_type === 'MIXED' ? 'Giao tận nơi và nhận tại cửa hàng (theo từng cửa hàng)' : 'Giao tận nơi'}</dd>
          <dt>Người nhận</dt>
          <dd>
            {o.ship_name} · {o.ship_phone}
          </dd>
          {!pickup && (
            <>
              <dt>Địa chỉ</dt>
              <dd>{o.ship_address}</dd>
            </>
          )}
          <dt>Thanh toán</dt>
          <dd>
            {paymentMethod(o.payment_method)} · {paymentStatus(o.payment_status)}
          </dd>
          <dt>Tiền hàng</dt>
          <dd>{vnd(o.goods_total)}</dd>
          <dt>Phí giao hàng</dt>
          <dd>{vnd(o.delivery_total)}</dd>
          <dt>Tổng cộng</dt>
          <dd>
            <b className="price">{vnd(o.grand_total)}</b>
          </dd>
        </dl>
        {unpaid && (
          <p className="notice">
            <span>{o.pay_before ? `Thanh toán trước ${when(o.pay_before)}.` : 'Đơn đang chờ thanh toán.'}</span>
            <Link className="btn btn-primary" to={`/thanh-toan/${o.order_id}`}>
              Thanh toán
            </Link>
          </p>
        )}
      </section>
      {o.shop_orders.map((s) => (
        <ShopBlock key={s.shop_order_id} shop={s} orderId={o.order_id} pickup={s.fulfillment_type === 'PICKUP'} />
      ))}
    </div>
  )
}
