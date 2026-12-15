import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Trash2 } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { messageOf } from '../api/client'
import { useBuyerApi } from '../api/buyer'
import { useCartLine } from '../api/cart'
import { useCart } from '../api/hooks'
import type { CartLineOut } from '../api/types'
import { AddControl } from '../components/AddControl'
import { Empty, ErrorState, Loading } from '../components/States'
import { useToast } from '../components/Toast'
import { vnd } from '../lib/format'

function Line({ line }: { line: CartLineOut }) {
  const { set, pending } = useCartLine(line.product_id)
  return (
    <li className="cart-line">
      <div className="cart-line-main">
        <Link to={`/san-pham/${line.product_id}`} className="cart-name">
          {line.product_name}
        </Link>
        {!line.purchasable && <p className="flag flag-bad">Sản phẩm không còn bán. Hãy xóa khỏi giỏ để tiếp tục.</p>}
        {line.purchasable && line.short && <p className="flag flag-bad">Chỉ còn {line.available_quantity} sản phẩm. Hãy giảm số lượng.</p>}
        {line.price_changed && (
          <p className="flag flag-warn">
            Giá đã đổi từ {vnd(line.price_at_add)} thành <b>{vnd(line.current_price)}</b>.
          </p>
        )}
      </div>
      <div className="cart-qty">
        {line.purchasable ? <AddControl productId={line.product_id} max={line.available_quantity} /> : null}
      </div>
      <p className="cart-sum">{vnd(line.current_price * line.quantity)}</p>
      <button type="button" className="icon-btn" aria-label={`Xóa ${line.product_name} khỏi giỏ`} onClick={() => set(0)} disabled={pending}>
        <Trash2 size={18} aria-hidden />
      </button>
    </li>
  )
}

export function Cart() {
  const cart = useCart()
  const call = useBuyerApi()
  const queries = useQueryClient()
  const toast = useToast()
  const navigate = useNavigate()
  const confirm = useMutation({
    mutationFn: () => call('/buyers/me/cart/confirm-prices', { method: 'POST' }),
    onSuccess: () => {
      queries.invalidateQueries({ queryKey: ['cart'] })
      toast('Đã cập nhật giá mới trong giỏ.')
    },
    onError: (e) => toast(messageOf(e), 'error'),
  })
  if (cart.isLoading) return <Loading />
  if (cart.isError) return <ErrorState error={cart.error} retry={() => cart.refetch()} />
  const data = cart.data!
  if (data.shops.length === 0)
    return (
      <Empty title="Giỏ hàng đang trống">
        <Link className="btn btn-primary" to="/tim-kiem">
          Xem sản phẩm
        </Link>
      </Empty>
    )
  const lines = data.shops.flatMap((s) => s.lines)
  const changed = lines.some((l) => l.price_changed)
  const blocked = lines.some((l) => !l.purchasable || l.short)
  return (
    <div className="wrap">
      <h1>Giỏ hàng</h1>
      <p className="muted">{data.item_count} sản phẩm từ {data.shops.length} cửa hàng</p>
      <div className="cart-grid">
        <div>
          {changed && (
            <div className="notice" role="alert">
              <span>Giá của một số sản phẩm đã đổi từ lúc bạn thêm vào giỏ. Xem lại rồi xác nhận giá mới để đặt hàng.</span>
              <button type="button" className="btn btn-primary" onClick={() => confirm.mutate()} disabled={confirm.isPending}>
                Xác nhận giá mới
              </button>
            </div>
          )}
          {data.shops.map((shop) => (
            <section key={shop.seller_id} className="panel" aria-label={shop.shop_name}>
              <h2>{shop.shop_name}</h2>
              <ul className="plain">
                {shop.lines.map((l) => (
                  <Line key={l.product_id} line={l} />
                ))}
              </ul>
              <p className="subtotal">
                Tạm tính của cửa hàng: <b>{vnd(shop.goods_total)}</b>
              </p>
            </section>
          ))}
        </div>
        <aside className="panel summary" aria-label="Tóm tắt đơn hàng">
          <h2>Tóm tắt</h2>
          <dl className="facts">
            <dt>Tiền hàng</dt>
            <dd>{vnd(data.goods_total)}</dd>
            <dt>Phí giao hàng</dt>
            <dd className="muted">Tính ở bước sau, theo từng cửa hàng</dd>
          </dl>
          <p className="total-line">
            Tạm tính <b className="price">{vnd(data.goods_total)}</b>
          </p>
          {blocked && <p className="flag flag-bad">Có sản phẩm không đặt được. Xử lý các dòng báo đỏ trước.</p>}
          <button type="button" className="btn btn-primary btn-block" disabled={blocked || changed} onClick={() => navigate('/thanh-toan')}>
            Tiến hành đặt hàng
          </button>
          {changed && <p className="muted">Cần xác nhận giá mới trước khi đặt hàng.</p>}
        </aside>
      </div>
    </div>
  )
}
