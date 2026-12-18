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

const PICKUP_STORES = [
  { id: 'bhx-td', name: 'BHX 2 Đường Số 9', address: '2 Đường số 9, Khu phố 4, Phường Thủ Đức, TP. Hồ Chí Minh' },
  { id: 'bhx-q1', name: 'BHX 145 Nguyễn Thị Minh Khai', address: '145 Nguyễn Thị Minh Khai, Phường Bến Thành, Quận 1, TP. Hồ Chí Minh' },
  { id: 'bhx-q3', name: 'BHX 312 Lê Văn Sỹ', address: '312 Lê Văn Sỹ, Phường 14, Quận 3, TP. Hồ Chí Minh' },
] as const

export function Checkout() {
  const cart = useCart()
  const addresses = useAddresses()
  const call = useBuyerApi()
  const queries = useQueryClient()
  const navigate = useNavigate()
  const toast = useToast()
  const [fulfillment, setFulfillment] = useState<'DELIVERY' | 'PICKUP'>('DELIVERY')
  const [pickupStoreId, setPickupStoreId] = useState<string>(PICKUP_STORES[0].id)
  const [pickupName, setPickupName] = useState('')
  const [pickupPhone, setPickupPhone] = useState('')
  const [chosen, setChosen] = useState<number | null>(null)
  const [method, setMethod] = useState<'COD' | 'ONLINE'>('COD')
  const [adding, setAdding] = useState(false)
  // One request_key per attempt: pressing the button twice cannot create two orders; a changed choice starts a new attempt.
  const key = useRef(newKey())
  const list = addresses.data ?? []
  const selectedAddr = list.find((a) => a.address_id === chosen) ?? list.find((a) => a.is_default) ?? list[0]
  const addressId = selectedAddr?.address_id ?? null

  useEffect(() => {
    if (selectedAddr && !pickupName && !pickupPhone) {
      setPickupName(selectedAddr.recipient_name)
      setPickupPhone(selectedAddr.phone)
    }
  }, [selectedAddr, pickupName, pickupPhone])

  const quote = useQuery({
    queryKey: ['quote', addressId, cart.data?.goods_total, cart.data?.item_count],
    queryFn: () => call<QuoteSetOut>('/buyers/me/quotes', { method: 'POST', json: { address_id: addressId } }),
    enabled: addressId !== null && !!cart.data && cart.data.item_count > 0,
    staleTime: 0,
    retry: false,
  })
  useEffect(() => {
    key.current = newKey()
  }, [addressId, method])

  const place = useMutation({
    mutationFn: () => call<OrderOut>('/buyers/me/orders', { method: 'POST', json: { address_id: addressId, payment_method: method, request_key: key.current } }),
    onSuccess: (order) => {
      queries.invalidateQueries({ queryKey: ['cart'] })
      queries.invalidateQueries({ queryKey: ['orders'] })
      if (method === 'ONLINE')
        navigate(`/thanh-toan/${order.order_id}`, {
          replace: true,
          state: { fulfillment, effectiveShippingFee, finalTotal },
        })
      else {
        toast('Đã đặt hàng. Bạn trả tiền khi nhận hàng.')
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
  const effectiveShippingFee = fulfillment === 'PICKUP' ? 0 : (q?.delivery_total ?? null)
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
            <h2 id="co-addr">1. Địa chỉ nhận hàng</h2>
            <div role="tablist" aria-label="Hình thức nhận hàng" className="fulfill-tabs">
              <button
                type="button"
                role="tab"
                aria-selected={fulfillment === 'DELIVERY'}
                onClick={() => setFulfillment('DELIVERY')}
                className={`fulfill-tab ${fulfillment === 'DELIVERY' ? 'on' : ''}`}
              >
                Giao hàng tận nhà
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={fulfillment === 'PICKUP'}
                onClick={() => setFulfillment('PICKUP')}
                className={`fulfill-tab ${fulfillment === 'PICKUP' ? 'on' : ''}`}
              >
                Nhận tại cửa hàng
                <span className="fulfill-badge">Không phí SHIP</span>
              </button>
            </div>

            {fulfillment === 'PICKUP' ? (
              <div>
                <div className="pickup-grid">
                  <div className="inner-field">
                    <label htmlFor="pk-name" className="inner-field-label">
                      Tên người nhận *
                    </label>
                    <input
                      id="pk-name"
                      className="inner-field-input"
                      value={pickupName}
                      onChange={(e) => setPickupName(e.target.value)}
                      placeholder="Nhập họ tên người nhận"
                    />
                  </div>
                  <div className="inner-field">
                    <label htmlFor="pk-phone" className="inner-field-label">
                      Số điện thoại *
                    </label>
                    <input
                      id="pk-phone"
                      className="inner-field-input"
                      inputMode="tel"
                      value={pickupPhone}
                      onChange={(e) => setPickupPhone(e.target.value)}
                      placeholder="0901234567"
                    />
                  </div>
                </div>
                <div className="pickup-store-wrap">
                  <label htmlFor="pk-store" className="pickup-store-label">
                    Cửa hàng nhận
                  </label>
                  <select
                    id="pk-store"
                    value={pickupStoreId}
                    onChange={(e) => setPickupStoreId(e.target.value)}
                    className="pickup-store-select"
                  >
                    {PICKUP_STORES.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.name} ({s.address})
                      </option>
                    ))}
                  </select>
                </div>
                {addressId === null && (
                  <p className="pickup-warn">
                    Vui lòng thêm ít nhất một địa chỉ trong tab &ldquo;Giao hàng tận nhà&rdquo; để hoàn tất đặt hàng.
                  </p>
                )}
              </div>
            ) : list.length === 0 || adding ? (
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
            <h2 id="co-ship">2. Phí giao hàng theo cửa hàng</h2>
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
                    </span>
                    <span>
                      {fulfillment === 'PICKUP' ? (
                        <>
                          0đ <span className="ok">(Miễn phí)</span>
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
                    <span className="muted">{m === 'COD' ? 'Trả tiền mặt cho người giao hàng.' : 'Thanh toán trên cổng mô phỏng trong 30 phút sau khi đặt.'}</span>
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
              {fulfillment === 'PICKUP' ? (
                <>
                  0đ <span className="ok">(Miễn phí)</span>
                </>
              ) : effectiveShippingFee !== null ? (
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
