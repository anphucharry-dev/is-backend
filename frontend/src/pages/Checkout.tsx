import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { messageOf } from '../api/client'
import { useBuyerApi } from '../api/buyer'
import { useAddresses, useCart } from '../api/hooks'
import type { OrderOut, QuoteSetOut } from '../api/types'
import { Empty, ErrorState, Loading } from '../components/States'
import { useToast } from '../components/Toast'
import { vnd } from '../lib/format'
import { paymentMethod } from '../lib/labels'
import { AddressForm } from './Addresses'

const newKey = () => `web-${crypto.randomUUID()}`

export function Checkout() {
  const cart = useCart()
  const addresses = useAddresses()
  const call = useBuyerApi()
  const queries = useQueryClient()
  const navigate = useNavigate()
  const toast = useToast()
  const [fulfillment, setFulfillment] = useState<'DELIVERY' | 'PICKUP'>('DELIVERY')
  const [chosen, setChosen] = useState<number | null>(null)
  const [method, setMethod] = useState<'COD' | 'ONLINE'>('COD')
  const [adding, setAdding] = useState(false)
  // One request_key per attempt: pressing the button twice cannot create two orders; a changed choice starts a new attempt.
  const key = useRef(newKey())
  const list = addresses.data ?? []
  const selectedAddr = list.find((a) => a.address_id === chosen) ?? list.find((a) => a.is_default) ?? list[0]
  const addressId = selectedAddr?.address_id ?? null

  const quote = useQuery({
    // A new quote on every change of delivery / pickup: a PICKUP quote (fee 0) only pays for a PICKUP order.
    queryKey: ['quote', addressId, fulfillment, cart.data?.goods_total, cart.data?.item_count],
    queryFn: () => call<QuoteSetOut>('/buyers/me/quotes', { method: 'POST', json: { address_id: addressId, fulfillment_type: fulfillment } }),
    enabled: addressId !== null && !!cart.data && cart.data.item_count > 0,
    staleTime: 0,
    retry: false,
  })
  useEffect(() => {
    key.current = newKey()
  }, [addressId, method, fulfillment])

  const place = useMutation({
    mutationFn: () => call<OrderOut>('/buyers/me/orders', { method: 'POST', json: { address_id: addressId, payment_method: method, fulfillment_type: fulfillment, request_key: key.current } }),
    onSuccess: (order) => {
      queries.invalidateQueries({ queryKey: ['cart'] })
      queries.invalidateQueries({ queryKey: ['orders'] })
      if (method === 'ONLINE')
        navigate(`/thanh-toan/${order.order_id}`, {
          replace: true,
          state: { fulfillment, effectiveShippingFee, finalTotal },
        })
      else {
        toast(fulfillment === 'PICKUP' ? 'Đã đặt hàng. Mã nhận hàng có trong chi tiết đơn.' : 'Đã đặt hàng. Bạn trả tiền khi nhận hàng.')
        navigate(`/don-hang/${order.order_id}`, { replace: true })
      }
    },
  })

  if (cart.isLoading || addresses.isLoading) return <Loading />
  if (cart.isError) return <ErrorState error={cart.error} retry={() => cart.refetch()} />
  if (!cart.data || cart.data.item_count === 0)
    return (
      <Empty title="Giỏ hàng đang trống">
        <Link to="/tim-kiem">Xem sản phẩm</Link>
      </Empty>
    )
  const q = quote.data
  const subtotal = q?.goods_total ?? cart.data.goods_total
  const effectiveShippingFee = q?.delivery_total ?? null
  const finalTotal = effectiveShippingFee !== null ? subtotal + effectiveShippingFee : null
  return (
    <div className="wrap">
      <nav className="crumbs" aria-label="Đường dẫn">
        <Link to="/">Trang chủ</Link>
        <span aria-hidden>/</span>
        <Link to="/gio-hang">Giỏ hàng</Link>
        <span aria-hidden>/</span>
        <span aria-current="page">Đặt hàng</span>
      </nav>
      <h1>Đặt hàng</h1>
      <div className="cart-grid">
        <div>
          <section className="panel" aria-labelledby="co-addr">
            <h2 id="co-addr">1. Hình thức nhận hàng</h2>
            <div role="radiogroup" aria-label="Hình thức nhận hàng" className="fulfill-tabs">
              <label className={`fulfill-tab ${fulfillment === 'DELIVERY' ? 'on' : ''}`}>
                <input type="radio" name="fulfillment" className="sr-only" checked={fulfillment === 'DELIVERY'} onChange={() => setFulfillment('DELIVERY')} />
                Giao tận nơi
              </label>
              <label className={`fulfill-tab ${fulfillment === 'PICKUP' ? 'on' : ''}`}>
                <input type="radio" name="fulfillment" className="sr-only" checked={fulfillment === 'PICKUP'} onChange={() => setFulfillment('PICKUP')} />
                Nhận tại cửa hàng
                <span className="fulfill-badge">Không phí giao</span>
              </label>
            </div>
            {fulfillment === 'PICKUP' && (
              <p className="muted pickup-note">
                Bạn đến địa chỉ của từng cửa hàng (ở mục 2) để nhận hàng và đưa mã nhận hàng có trong chi tiết đơn. Cửa hàng giữ hàng 3 ngày sau khi nhận đơn.
                Thông tin liên hệ lấy từ địa chỉ bạn chọn dưới đây.
              </p>
            )}

            {list.length === 0 || adding ? (
              <AddressForm
                onDone={(saved) => {
                  setChosen(saved.address_id)
                  setAdding(false)
                }}
                onCancel={list.length ? () => setAdding(false) : undefined}
              />
            ) : (
              <>
                <div role="radiogroup" aria-labelledby="co-addr" className="choices">
                  {list.map((a) => (
                    <label key={a.address_id} className={`choice ${addressId === a.address_id ? 'on' : ''}`}>
                      <input type="radio" name="address" checked={addressId === a.address_id} onChange={() => setChosen(a.address_id)} />
                      <span>
                        <b>{a.recipient_name}</b> · {a.phone}
                        <br />
                        <span className="muted">
                          {a.street}, {a.ward}, {a.province}
                        </span>
                      </span>
                    </label>
                  ))}
                </div>
                <button type="button" className="btn btn-ghost" onClick={() => setAdding(true)}>
                  Thêm địa chỉ khác
                </button>
              </>
            )}
          </section>

          <section className="panel" aria-labelledby="co-ship">
            <h2 id="co-ship">{fulfillment === 'PICKUP' ? '2. Nơi nhận hàng theo cửa hàng' : '2. Phí giao hàng theo cửa hàng'}</h2>
            {addressId === null && <p className="muted">Chọn địa chỉ để xem phí giao hàng.</p>}
            {quote.isLoading && addressId !== null && <Loading label="Đang tính phí giao hàng…" />}
            {quote.isError && <ErrorState error={quote.error} retry={() => quote.refetch()} />}
            {q && (
              <ul className="plain">
                {q.shops.map((s) => (
                  <li key={s.seller_id} className="ship-row">
                    <span>
                      <b>{s.shop_name}</b>
                      <br />
                      <span className="muted">Tiền hàng {vnd(s.goods_total)}</span>
                      {s.pickup_address && (
                        <>
                          <br />
                          <span className="muted">Nhận tại: {s.pickup_address}</span>
                        </>
                      )}
                    </span>
                    <span>
                      {s.status === 'QUOTED' && s.fee === 0 && fulfillment === 'PICKUP' ? (
                        <>
                          0đ <span className="ok">(Nhận tại cửa hàng)</span>
                        </>
                      ) : s.status === 'QUOTED' && s.fee !== null ? (
                        vnd(s.fee)
                      ) : s.status === 'FAILED' ? (
                        <span className="err">Không giao được tới địa chỉ này</span>
                      ) : (
                        <span className="muted">Đang tính…</span>
                      )}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="panel" aria-labelledby="co-pay">
            <h2 id="co-pay">3. Cách thanh toán</h2>
            <div role="radiogroup" aria-labelledby="co-pay" className="choices">
              {(['COD', 'ONLINE'] as const).map((m) => (
                <label key={m} className={`choice ${method === m ? 'on' : ''}`}>
                  <input type="radio" name="method" checked={method === m} onChange={() => setMethod(m)} />
                  <span>
                    <b>{paymentMethod(m)}</b>
                    <br />
                    <span className="muted">{m === 'COD'
                        ? fulfillment === 'PICKUP' ? 'Trả tiền mặt khi nhận hàng tại cửa hàng.' : 'Trả tiền mặt cho người giao hàng.'
                        : 'Thanh toán trên cổng mô phỏng trong 30 phút sau khi đặt.'}</span>
                  </span>
                </label>
              ))}
            </div>
          </section>
        </div>

        <aside className="panel summary" aria-label="Tóm tắt đơn hàng">
          <h2>Tóm tắt</h2>
          <dl className="facts">
            <dt>Tiền hàng</dt>
            <dd>{vnd(subtotal)}</dd>
            <dt>Phí giao hàng</dt>
            <dd>
              {effectiveShippingFee !== null ? (
                vnd(effectiveShippingFee)
              ) : (
                '–'
              )}
            </dd>
          </dl>
          <p className="total-line">
            Tổng cộng <b className="price">{finalTotal !== null ? vnd(finalTotal) : '–'}</b>
          </p>
          {place.isError && (
            <p className="err" role="alert">
              {messageOf(place.error)}
            </p>
          )}
          {q && !q.ready && <p className="flag flag-bad">Có cửa hàng chưa báo được phí giao. Đổi địa chỉ hoặc quay lại giỏ hàng.</p>}
          <button type="button" className="btn btn-primary btn-block" disabled={!q?.ready || place.isPending} onClick={() => place.mutate()}>
            {place.isPending ? 'Đang đặt hàng…' : 'Đặt hàng'}
          </button>
          <Link to="/gio-hang" className="btn btn-ghost btn-block">
            Quay lại giỏ hàng
          </Link>
        </aside>
      </div>
    </div>
  )
}
