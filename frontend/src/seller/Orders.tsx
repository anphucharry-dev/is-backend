import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { messageOf } from '../api/client'
import { useSellerApi, useShopOrders } from '../api/seller'
import type { SellerShopOrderOut } from '../api/types'
import { Count, LimitedText, WhyClosed } from '../components/LimitedText'
import { Empty, ErrorState, Loading } from '../components/States'
import { useToast } from '../components/Toast'
import { vnd, when } from '../lib/format'
import { LIMITS, tooShort } from '../lib/limits'
import { milestone, paymentMethod, shopOrderStatus } from '../lib/labels'

function OrderCard({ order }: { order: SellerShopOrderOut }) {
  const call = useSellerApi()
  const queries = useQueryClient()
  const toast = useToast()
  const [rejecting, setRejecting] = useState(false)
  const [reason, setReason] = useState('')
  const [code, setCode] = useState('')
  const pickup = order.fulfillment_type === 'PICKUP'
  const refresh = () => queries.invalidateQueries({ queryKey: ['seller', 'orders'] })
  const base = `/sellers/me/shop-orders/${order.shop_order_id}`
  const accept = useMutation({ mutationFn: () => call(`${base}/accept`, { method: 'POST' }), onSuccess: () => { refresh(); toast('Đã nhận đơn.') }, onError: (e) => toast(messageOf(e), 'error') })
  const reject = useMutation({
    mutationFn: () => call(`${base}/reject`, { method: 'POST', json: { reason: reason.trim() } }),
    onSuccess: () => { setRejecting(false); refresh(); toast('Đã từ chối đơn.') },
  })
  const waybill = useMutation({
    mutationFn: () => call(`${base}/shipments`, { method: 'POST', json: { request_ref: `web-${order.shop_order_id}-${crypto.randomUUID()}` } }),
    onSuccess: () => { refresh(); toast('Đã tạo vận đơn.') },
    onError: (e) => toast(messageOf(e), 'error'),
  })
  const event = useMutation({
    mutationFn: ({ shipmentId, kind, demo }: { shipmentId: number; kind: string; demo?: boolean }) =>
      call(demo ? `/demo/shipments/${shipmentId}/events` : `/sellers/me/shipments/${shipmentId}/events`, { method: 'POST', json: { milestone: kind } }),
    onSuccess: () => { refresh(); toast('Đã cập nhật vận chuyển.') },
    onError: (e) => toast(messageOf(e), 'error'),
  })
  const collected = useMutation({
    mutationFn: () => call(`${base}/pickup-confirm`, { method: 'POST', json: { code: code.trim() } }),
    onSuccess: () => { setCode(''); refresh(); toast('Đã xác nhận khách đã nhận hàng.') },
  })
  const codeStop = tooShort(code, LIMITS.pickup_code, 'Mã nhận hàng')
  const rejectStop = tooShort(reason, LIMITS.order_reason, 'Lý do từ chối')
  const shipments = order.shipments ?? []
  const live = shipments.find((s) => ['REQUESTED', 'CREATED', 'IN_TRANSIT'].includes(s.status))
  const last = live?.events?.[live.events.length - 1]?.milestone
  return (
    <li className="panel">
      <div className="order-head">
        <b>Đơn #{order.order_id} · phần của cửa hàng #{order.shop_order_id}</b>
        <span className={`status status-${order.status.toLowerCase()}`}>{shopOrderStatus(order.status)}</span>
      </div>
      <p className="muted">Đặt {when(order.placed_at)} · {paymentMethod(order.payment_method)} · {pickup ? <b>Nhận tại cửa hàng</b> : 'Giao tận nơi'}</p>
      <p>{order.ship_name} · {order.ship_phone}{!pickup && <><br /><span className="muted">{order.ship_address}</span></>}</p>
      <ul className="plain">
        {order.lines.map((l) => (<li key={l.line_id} className="order-line"><span>{l.product_name}</span><span className="muted">{vnd(l.unit_price)} x {l.quantity}</span><b>{vnd(l.unit_price * l.quantity)}</b></li>))}
      </ul>
      <p className="subtotal">Tiền hàng {vnd(order.goods_total)} · Phí giao {vnd(order.delivery_fee)}</p>
      {order.status === 'CANCEL_PENDING' && <p className="flag flag-warn">Người mua xin hủy: {order.cancel_reason}. Chờ đơn vị vận chuyển trả lời.</p>}
      {order.reject_reason && <p className="muted">Lý do từ chối: {order.reject_reason}</p>}
      {shipments.map((s) => (
        <p key={s.shipment_id} className="muted">Vận đơn {s.waybill_code ?? '(đang tạo)'}: {s.events.length ? s.events.map((e) => milestone(e.milestone)).join(' → ') : 'chưa có cập nhật'}</p>
      ))}
      <div className="actions">
        {order.status === 'PLACED' && !rejecting && (
          <>
            <button type="button" className="btn btn-primary" onClick={() => accept.mutate()} disabled={accept.isPending}>Nhận đơn</button>
            <button type="button" className="btn btn-ghost" onClick={() => setRejecting(true)}>Từ chối</button>
          </>
        )}
        {order.status === 'ACCEPTED' && !live && !pickup && (
          <button type="button" className="btn btn-primary" onClick={() => waybill.mutate()} disabled={waybill.isPending}>Tạo vận đơn</button>
        )}
        {order.status === 'ACCEPTED' && live && !last && (
          <button type="button" className="btn btn-primary" onClick={() => event.mutate({ shipmentId: live.shipment_id, kind: 'PICKED_UP' })} disabled={event.isPending}>Đã giao cho đơn vị vận chuyển (lấy hàng)</button>
        )}
        {live && last === 'PICKED_UP' && (
          <button type="button" className="btn btn-ghost" onClick={() => event.mutate({ shipmentId: live.shipment_id, kind: 'IN_TRANSIT', demo: true })} disabled={event.isPending}>Mô phỏng: đang vận chuyển</button>
        )}
        {live && last === 'IN_TRANSIT' && (
          <button type="button" className="btn btn-ghost" onClick={() => event.mutate({ shipmentId: live.shipment_id, kind: 'DELIVERED', demo: true })} disabled={event.isPending}>Mô phỏng: đã giao</button>
        )}
      </div>
      {pickup && order.status === 'ACCEPTED' && (
        <form className="form inline-form" onSubmit={(e) => { e.preventDefault(); collected.mutate() }}>
          <label htmlFor={`pk-${order.shop_order_id}`}>Mã nhận hàng khách đưa ra</label>
          <input id={`pk-${order.shop_order_id}`} value={code} onChange={(e) => setCode(e.target.value)} placeholder="PICKUP-..." required maxLength={LIMITS.pickup_code.max} autoComplete="off" aria-describedby={`pkc-${order.shop_order_id}`} />
          <Count id={`pkc-${order.shop_order_id}`} value={code} limit={LIMITS.pickup_code} />
          {collected.isError && <p className="err" role="alert">{messageOf(collected.error)}</p>}
          <WhyClosed id={`pkw-${order.shop_order_id}`} reason={codeStop} />
          <button type="submit" className="btn btn-primary" disabled={collected.isPending || !!codeStop} aria-describedby={`pkw-${order.shop_order_id}`}>Xác nhận khách đã nhận</button>
          <p className="muted">{order.payment_method === 'COD' ? 'Thu tiền mặt của khách trước khi xác nhận. ' : ''}Đơn chưa được nhận sau 3 ngày kể từ lúc nhận đơn sẽ tự hủy.</p>
        </form>
      )}
      {rejecting && (
        <form className="form" onSubmit={(e) => { e.preventDefault(); reject.mutate() }}>
          <LimitedText id={`rj-${order.shop_order_id}`} label="Lý do từ chối (người mua sẽ thấy)" value={reason} onChange={setReason} limit={LIMITS.order_reason} />
          {reject.isError && <p className="err" role="alert">{messageOf(reject.error)}</p>}
          <WhyClosed id={`rjw-${order.shop_order_id}`} reason={rejectStop} />
          <div className="actions">
            <button type="submit" className="btn btn-primary" disabled={reject.isPending || !!rejectStop} aria-describedby={`rjw-${order.shop_order_id}`}>Xác nhận từ chối</button>
            <button type="button" className="btn btn-ghost" onClick={() => setRejecting(false)}>Quay lại</button>
          </div>
        </form>
      )}
    </li>
  )
}

export function ShopOrders() {
  const orders = useShopOrders()
  const [tab, setTab] = useState('new')
  if (orders.isLoading) return <Loading />
  if (orders.isError) return <ErrorState error={orders.error} retry={() => orders.refetch()} />
  const all = [...(orders.data ?? [])].sort((a, b) => b.shop_order_id - a.shop_order_id)
  const tabs = [
    { key: 'new', label: 'Chờ nhận', test: (o: SellerShopOrderOut) => o.status === 'PLACED' },
    { key: 'ship', label: 'Cần giao', test: (o: SellerShopOrderOut) => ['ACCEPTED', 'CANCEL_PENDING', 'SHIPPING'].includes(o.status) },
    { key: 'done', label: 'Đã giao', test: (o: SellerShopOrderOut) => ['DELIVERED', 'COMPLETED'].includes(o.status) },
    { key: 'void', label: 'Đã hủy / từ chối', test: (o: SellerShopOrderOut) => ['CANCELLED', 'REJECTED'].includes(o.status) },
  ]
  const shown = all.filter(tabs.find((t) => t.key === tab)!.test)
  return (
    <div className="wrap narrow">
      <h1>Đơn hàng</h1>
      <div className="tabs tabs-4" role="tablist" aria-label="Lọc đơn">
        {tabs.map((t) => (<button key={t.key} type="button" role="tab" aria-selected={tab === t.key} className={tab === t.key ? 'on' : ''} onClick={() => setTab(t.key)}>{t.label} ({all.filter(t.test).length})</button>))}
      </div>
      {shown.length === 0 && <Empty title="Không có đơn nào ở mục này" />}
      <ul className="plain">{shown.map((o) => (<OrderCard key={o.shop_order_id} order={o} />))}</ul>
    </div>
  )
}
