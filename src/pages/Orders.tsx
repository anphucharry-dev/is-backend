import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useOrders } from '../api/buyer'
import type { OrderOut } from '../api/types'
import { Empty, ErrorState, Loading } from '../components/States'
import { vnd, when } from '../lib/format'
import { paymentStatus, shopOrderStatus } from '../lib/labels'

const TABS: { key: string; label: string; match: (o: OrderOut) => boolean }[] = [
  { key: 'all', label: 'Tất cả', match: () => true },
  { key: 'open', label: 'Đang xử lý', match: (o) => o.shop_orders.some((s) => ['PLACED', 'ACCEPTED', 'CANCEL_PENDING'].includes(s.status)) },
  { key: 'ship', label: 'Đang giao', match: (o) => o.shop_orders.some((s) => s.status === 'SHIPPING') },
  { key: 'done', label: 'Đã giao', match: (o) => o.shop_orders.some((s) => ['DELIVERED', 'COMPLETED'].includes(s.status)) },
  { key: 'void', label: 'Đã hủy', match: (o) => o.shop_orders.some((s) => ['CANCELLED', 'REJECTED'].includes(s.status)) },
]

export function Orders() {
  const orders = useOrders()
  const [tab, setTab] = useState('all')
  if (orders.isLoading) return <Loading />
  if (orders.isError) return <ErrorState error={orders.error} retry={() => orders.refetch()} />
  const all = [...(orders.data ?? [])].sort((a, b) => b.order_id - a.order_id)
  const shown = all.filter(TABS.find((t) => t.key === tab)!.match)
  return (
    <div className="wrap narrow">
      <h1>Đơn mua</h1>
      <div className="tabs tabs-5" role="tablist" aria-label="Lọc đơn theo trạng thái">
        {TABS.map((t) => (
          <button key={t.key} type="button" role="tab" aria-selected={tab === t.key} className={tab === t.key ? 'on' : ''} onClick={() => setTab(t.key)}>
            {t.label}
          </button>
        ))}
      </div>
      {all.length === 0 && (
        <Empty title="Bạn chưa có đơn hàng nào">
          <Link className="btn btn-primary" to="/tim-kiem">
            Xem sản phẩm
          </Link>
        </Empty>
      )}
      {all.length > 0 && shown.length === 0 && <Empty title="Không có đơn nào ở mục này" />}
      <ul className="plain">
        {shown.map((o) => (
          <li key={o.order_id} className="panel">
            <div className="order-head">
              <Link to={`/don-hang/${o.order_id}`}>
                <b>Đơn #{o.order_id}</b>
              </Link>
              <span className="muted">{when(o.placed_at)}</span>
            </div>
            <ul className="plain">
              {o.shop_orders.map((s) => (
                <li key={s.shop_order_id} className="order-shop">
                  <span>
                    <b>{s.shop_name}</b>
                    <br />
                    <span className="muted">{s.lines.map((l) => `${l.product_name} x${l.quantity}`).join(', ')}</span>
                  </span>
                  <span className={`status status-${s.status.toLowerCase()}`}>{shopOrderStatus(s.status)}</span>
                </li>
              ))}
            </ul>
            <p className="order-foot">
              <span className="muted">{paymentStatus(o.payment_status)}</span>
              <span>
                Tổng <b className="price">{vnd(o.grand_total)}</b>
              </span>
            </p>
          </li>
        ))}
      </ul>
    </div>
  )
}
