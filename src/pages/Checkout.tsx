import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Minus, Plus, Store, Trash2, X } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, imageUrl, messageOf } from '../api/client'
import { useBuyerApi } from '../api/buyer'
import { useAddresses, useCart } from '../api/hooks'
import type { CartLineOut, CatalogDetail, CatalogItem, CatalogPage, OrderOut, QuoteSetOut } from '../api/types'
import { Empty, ErrorState, Loading } from '../components/States'
import { useToast } from '../components/Toast'
import { vnd } from '../lib/format'
import { paymentMethod } from '../lib/labels'
import { AddressForm } from './Addresses'

const newKey = () => `web-${crypto.randomUUID()}`
const SKIP_DELETE_KEY = 'sanchay_skip_delete_confirm'

const PICKUP_STORES = [
  { id: 'bhx-td', name: 'BHX 2 Đường Số 9', address: '2 Đường số 9, Khu phố 4, Phường Thủ Đức, TP. Hồ Chí Minh' },
  { id: 'bhx-q1', name: 'BHX 145 Nguyễn Thị Minh Khai', address: '145 Nguyễn Thị Minh Khai, Phường Bến Thành, Quận 1, TP. Hồ Chí Minh' },
  { id: 'bhx-q3', name: 'BHX 312 Lê Văn Sỹ', address: '312 Lê Văn Sỹ, Phường 14, Quận 3, TP. Hồ Chí Minh' },
] as const

type ProductThumbInfo = {
  front_image_id: number | null
  fallback_url?: string
  category_name?: string
}

function getSkipDeleteConfirm(): boolean {
  try {
    return localStorage.getItem(SKIP_DELETE_KEY) === '1'
  } catch {
    return false
  }
}

function setSkipDeleteConfirm(skip: boolean) {
  try {
    if (skip) localStorage.setItem(SKIP_DELETE_KEY, '1')
    else localStorage.removeItem(SKIP_DELETE_KEY)
  } catch {
    // ignore storage errors
  }
}

function DeleteConfirmDialog({
  open,
  productName,
  pending,
  onCancel,
  onConfirm,
}: {
  open: boolean
  productName: string
  pending: boolean
  onCancel: () => void
  onConfirm: (dontAskAgain: boolean) => void
}) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const [dontAskAgain, setDontAskAgain] = useState(false)

  useEffect(() => {
    if (open) {
      setDontAskAgain(false)
      if (dialogRef.current && !dialogRef.current.open) dialogRef.current.showModal()
    } else if (dialogRef.current?.open) {
      dialogRef.current.close()
    }
  }, [open])

  if (!open) return null

  return (
    <dialog
      ref={dialogRef}
      className="dialog del-confirm-modal"
      onClose={onCancel}
      onClick={(e) => {
        if (e.target === dialogRef.current) onCancel()
      }}
      aria-labelledby="del-confirm-title"
    >
      <div className="del-confirm-body">
        <div className="del-confirm-icon" aria-hidden>
          <Trash2 size={32} strokeWidth={1.8} />
        </div>
        <h2 id="del-confirm-title">Bạn có muốn xóa sản phẩm</h2>
        <p className="del-confirm-name">{productName}</p>

        <label className="del-confirm-check">
          <input
            type="checkbox"
            checked={dontAskAgain}
            onChange={(e) => setDontAskAgain(e.target.checked)}
          />
          <span>Không hỏi lại cho lần sau</span>
        </label>

        <div className="del-confirm-actions">
          <button
            type="button"
            className="del-btn-cancel"
            onClick={onCancel}
            disabled={pending}
          >
            Hủy
          </button>
          <button
            type="button"
            className="del-btn-ok"
            onClick={() => onConfirm(dontAskAgain)}
            disabled={pending}
          >
            {pending ? 'Đang xóa…' : 'Xóa'}
          </button>
        </div>
      </div>
    </dialog>
  )
}

function CheckoutProductRow({
  line,
  thumb,
  busy,
  onChangeQty,
  onRequestDelete,
}: {
  line: CartLineOut
  thumb?: ProductThumbInfo
  busy: boolean
  onChangeQty: (nextQty: number) => void
  onRequestDelete: () => void
}) {
  const imgSrc = thumb?.front_image_id
    ? imageUrl(thumb.front_image_id)
    : thumb?.fallback_url

  return (
    <li className="co-prod-row">
      <div className="co-prod-thumb-wrap">
        <Link to={`/san-pham/${line.product_id}`} className="co-prod-thumb">
          {imgSrc ? (
            <img src={imgSrc} alt={line.product_name} loading="lazy" />
          ) : (
            <div className="co-prod-thumb-fallback">
              {thumb?.category_name ?? line.product_name.slice(0, 2).toUpperCase()}
            </div>
          )}
        </Link>
        <button
          type="button"
          className="co-prod-remove"
          aria-label={`Xóa ${line.product_name} khỏi giỏ`}
          onClick={onRequestDelete}
          disabled={busy}
        >
          <X size={12} strokeWidth={2.5} aria-hidden />
        </button>
      </div>

      <div className="co-prod-mid">
        <Link to={`/san-pham/${line.product_id}`} className="co-prod-name">
          {line.product_name}
        </Link>
        {!line.purchasable && (
          <p className="flag flag-bad">Sản phẩm không còn bán. Hãy xóa khỏi giỏ để tiếp tục.</p>
        )}
        {line.purchasable && line.short && (
          <p className="flag flag-bad">Chỉ còn {line.available_quantity} sản phẩm. Hãy giảm số lượng.</p>
        )}
        {line.price_changed && (
          <p className="flag flag-warn">
            Giá đã đổi từ {vnd(line.price_at_add)} thành <b>{vnd(line.current_price)}</b>.
          </p>
        )}
      </div>

      <div className="co-prod-right">
        <div className="co-prod-price">{vnd(line.current_price * line.quantity)}</div>
        {line.purchasable && (
          <div className="co-qty-stepper" role="group" aria-label={`Số lượng ${line.product_name}`}>
            <button
              type="button"
              disabled={busy}
              aria-label="Giảm số lượng"
              onClick={() => {
                if (line.quantity <= 1) onRequestDelete()
                else onChangeQty(line.quantity - 1)
              }}
            >
              <Minus size={14} aria-hidden />
            </button>
            <span>{line.quantity}</span>
            <button
              type="button"
              disabled={busy || line.quantity >= line.available_quantity}
              aria-label="Tăng số lượng"
              onClick={() => onChangeQty(line.quantity + 1)}
            >
              <Plus size={14} aria-hidden />
            </button>
          </div>
        )}
      </div>
    </li>
  )
}

export function Checkout() {
  const cart = useCart()
  const addresses = useAddresses()
  const call = useBuyerApi()
  const queries = useQueryClient()
  const navigate = useNavigate()
  const toast = useToast()

  const [fulfillmentBySeller, setFulfillmentBySeller] = useState<Record<number, 'DELIVERY' | 'PICKUP'>>({})
  const [pickupStoreBySeller, setPickupStoreBySeller] = useState<Record<number, string>>({})
  const [pickupName, setPickupName] = useState('')
  const [pickupPhone, setPickupPhone] = useState('')
  const [chosen, setChosen] = useState<number | null>(null)
  const [method, setMethod] = useState<'COD' | 'ONLINE'>('COD')
  const [adding, setAdding] = useState(false)
  const [pendingDelete, setPendingDelete] = useState<CartLineOut | null>(null)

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

  const allLineIds = useMemo(
    () => (cart.data?.shops.flatMap((s) => s.lines.map((l) => l.product_id)) ?? []),
    [cart.data],
  )

  const thumbsQuery = useQuery({
    queryKey: ['checkout-thumbs', allLineIds],
    queryFn: async () => {
      const map: Record<number, ProductThumbInfo> = {}
      const page = await api<CatalogPage>('/products/search', { query: { page_size: 100 } }).catch(() => null)
      if (page) {
        for (const item of page.items as CatalogItem[]) {
          map[item.product_id] = {
            front_image_id: item.front_image_id,
            category_name: item.category.category_name,
          }
        }
      }
      const missingIds = allLineIds.filter((id) => !map[id])
      if (missingIds.length > 0) {
        const details = await Promise.all(
          missingIds.map((id) => api<CatalogDetail>(`/products/${id}`).catch(() => null)),
        )
        for (const d of details) {
          if (!d) continue
          const front = d.images?.find((img) => img.face === 'FRONT') ?? d.images?.[0]
          map[d.product_id] = {
            front_image_id: front?.image_id ?? null,
            category_name: d.category.category_name,
          }
        }
      }
      return map
    },
    enabled: allLineIds.length > 0,
    staleTime: 5 * 60 * 1000,
  })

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

  const updateCartItem = useMutation({
    mutationFn: ({ productId, quantity }: { productId: number; quantity: number }) =>
      quantity > 0
        ? call(`/buyers/me/cart/items/${productId}`, { method: 'PUT', json: { quantity } })
        : call(`/buyers/me/cart/items/${productId}`, { method: 'DELETE' }),
    onSuccess: () => {
      queries.invalidateQueries({ queryKey: ['cart'] })
      setPendingDelete(null)
    },
    onError: (error) => toast(messageOf(error), 'error'),
  })

  const confirmPrices = useMutation({
    mutationFn: () => call('/buyers/me/cart/confirm-prices', { method: 'POST' }),
    onSuccess: () => {
      queries.invalidateQueries({ queryKey: ['cart'] })
      toast('Đã cập nhật giá mới trong giỏ.')
    },
    onError: (e) => toast(messageOf(e), 'error'),
  })

  const shops = cart.data?.shops ?? []
  const getSellerFulfillment = (sellerId: number): 'DELIVERY' | 'PICKUP' =>
    fulfillmentBySeller[sellerId] ?? 'DELIVERY'

  const hasAnyDelivery = shops.some((s) => getSellerFulfillment(s.seller_id) === 'DELIVERY')
  const allPickup = shops.length > 0 && !hasAnyDelivery

  const q = quote.data
  const subtotal = q?.goods_total ?? cart.data?.goods_total ?? 0

  const effectiveShippingFee = useMemo(() => {
    if (shops.length === 0) return 0
    if (allPickup) return 0
    if (!q) return null
    let total = 0
    for (const shop of shops) {
      if (getSellerFulfillment(shop.seller_id) === 'PICKUP') continue
      const sq = q.shops.find((x) => x.seller_id === shop.seller_id)
      if (!sq || sq.status !== 'QUOTED' || sq.fee === null) return null
      total += sq.fee
    }
    return total
  }, [shops, allPickup, q, fulfillmentBySeller])

  const finalTotal = effectiveShippingFee !== null ? subtotal + effectiveShippingFee : null

  const place = useMutation({
    mutationFn: () =>
      call<OrderOut>('/buyers/me/orders', {
        method: 'POST',
        json: { address_id: addressId, payment_method: method, request_key: key.current },
      }),
    onSuccess: (order) => {
      queries.invalidateQueries({ queryKey: ['cart'] })
      queries.invalidateQueries({ queryKey: ['orders'] })
      if (method === 'ONLINE') {
        navigate(`/thanh-toan/${order.order_id}`, {
          replace: true,
          state: {
            fulfillment: allPickup ? 'PICKUP' : 'DELIVERY',
            effectiveShippingFee,
            finalTotal,
          },
        })
      } else {
        toast('Đã đặt hàng. Bạn trả tiền khi nhận hàng.')
        navigate(`/don-hang/${order.order_id}`, { replace: true })
      }
    },
  })

  if (cart.isLoading || addresses.isLoading) return <Loading />
  if (cart.isError) return <ErrorState error={cart.error} retry={() => cart.refetch()} />
  if (!cart.data || cart.data.item_count === 0) {
    return (
      <Empty title="Giỏ hàng đang trống">
        <Link className="btn btn-primary" to="/tim-kiem">
          Xem sản phẩm
        </Link>
      </Empty>
    )
  }

  const allLines = shops.flatMap((s) => s.lines)
  const priceChanged = allLines.some((l) => l.price_changed)
  const hasBlockedLine = allLines.some((l) => !l.purchasable || l.short)

  const deliveryShopsReady = shops.every((shop) => {
    if (getSellerFulfillment(shop.seller_id) === 'PICKUP') return true
    const sq = q?.shops.find((x) => x.seller_id === shop.seller_id)
    return sq?.status === 'QUOTED' && sq.fee !== null
  })
  const canPlaceOrder =
    !priceChanged &&
    !hasBlockedLine &&
    addressId !== null &&
    (allPickup || (!!q && deliveryShopsReady)) &&
    !place.isPending

  function handleRequestDelete(line: CartLineOut) {
    if (getSkipDeleteConfirm()) {
      updateCartItem.mutate({ productId: line.product_id, quantity: 0 })
    } else {
      setPendingDelete(line)
    }
  }

  return (
    <div className="wrap co-page">
      <nav className="crumbs" aria-label="Đường dẫn">
        <Link to="/">Trang chủ</Link>
        <span aria-hidden>/</span>
        <span aria-current="page">Đặt hàng</span>
      </nav>
      <div className="co-head-row">
        <h1>Đặt hàng</h1>
        <span className="muted">
          {cart.data.item_count} sản phẩm từ {shops.length} cửa hàng
        </span>
      </div>

      {priceChanged && (
        <div className="notice" role="alert">
          <span>Giá của một số sản phẩm đã đổi từ lúc bạn thêm vào giỏ. Xem lại rồi xác nhận giá mới để đặt hàng.</span>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => confirmPrices.mutate()}
            disabled={confirmPrices.isPending}
          >
            Xác nhận giá mới
          </button>
        </div>
      )}

      <div className="cart-grid">
        <div className="co-main-col">
          {/* 1. Từng thẻ cửa hàng với lựa chọn Giao hàng / Nhận tại cửa hàng riêng */}
          {shops.map((shop) => {
            const shopMode = getSellerFulfillment(shop.seller_id)
            const sq = q?.shops.find((x) => x.seller_id === shop.seller_id)
            const selectedStoreId = pickupStoreBySeller[shop.seller_id] ?? PICKUP_STORES[0].id

            return (
              <section key={shop.seller_id} className="panel co-shop-card" aria-label={shop.shop_name}>
                <div className="co-shop-head">
                  <div className="co-shop-title">
                    <Store size={18} className="co-shop-ico" aria-hidden />
                    <h2>{shop.shop_name}</h2>
                  </div>
                  <span className="co-shop-count">{shop.lines.length} mặt hàng</span>
                </div>

                <div role="tablist" aria-label={`Hình thức nhận hàng tại ${shop.shop_name}`} className="fulfill-tabs">
                  <button
                    type="button"
                    role="tab"
                    aria-selected={shopMode === 'DELIVERY'}
                    onClick={() =>
                      setFulfillmentBySeller((prev) => ({ ...prev, [shop.seller_id]: 'DELIVERY' }))
                    }
                    className={`fulfill-tab ${shopMode === 'DELIVERY' ? 'on' : ''}`}
                  >
                    Giao hàng tận nhà
                  </button>
                  <button
                    type="button"
                    role="tab"
                    aria-selected={shopMode === 'PICKUP'}
                    onClick={() =>
                      setFulfillmentBySeller((prev) => ({ ...prev, [shop.seller_id]: 'PICKUP' }))
                    }
                    className={`fulfill-tab ${shopMode === 'PICKUP' ? 'on' : ''}`}
                  >
                    Nhận tại cửa hàng
                    <span className="fulfill-badge">Không phí SHIP</span>
                  </button>
                </div>

                {shopMode === 'PICKUP' && (
                  <div className="co-pickup-box">
                    <div className="pickup-grid">
                      <div className="inner-field">
                        <label htmlFor={`pk-name-${shop.seller_id}`} className="inner-field-label">
                          Tên người nhận *
                        </label>
                        <input
                          id={`pk-name-${shop.seller_id}`}
                          className="inner-field-input"
                          value={pickupName}
                          onChange={(e) => setPickupName(e.target.value)}
                          placeholder="Nhập họ tên người nhận"
                        />
                      </div>
                      <div className="inner-field">
                        <label htmlFor={`pk-phone-${shop.seller_id}`} className="inner-field-label">
                          Số điện thoại *
                        </label>
                        <input
                          id={`pk-phone-${shop.seller_id}`}
                          className="inner-field-input"
                          inputMode="tel"
                          value={pickupPhone}
                          onChange={(e) => setPickupPhone(e.target.value)}
                          placeholder="0901234567"
                        />
                      </div>
                    </div>
                    <div className="pickup-store-wrap">
                      <label htmlFor={`pk-store-${shop.seller_id}`} className="pickup-store-label">
                        Điểm nhận hàng
                      </label>
                      <select
                        id={`pk-store-${shop.seller_id}`}
                        value={selectedStoreId}
                        onChange={(e) =>
                          setPickupStoreBySeller((prev) => ({ ...prev, [shop.seller_id]: e.target.value }))
                        }
                        className="pickup-store-select"
                      >
                        {PICKUP_STORES.map((s) => (
                          <option key={s.id} value={s.id}>
                            {s.name} ({s.address})
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>
                )}

                <ul className="co-prod-list">
                  {shop.lines.map((line) => (
                    <CheckoutProductRow
                      key={line.product_id}
                      line={line}
                      thumb={thumbsQuery.data?.[line.product_id]}
                      busy={updateCartItem.isPending}
                      onChangeQty={(nextQty) =>
                        updateCartItem.mutate({ productId: line.product_id, quantity: nextQty })
                      }
                      onRequestDelete={() => handleRequestDelete(line)}
                    />
                  ))}
                </ul>

                <div className="co-shop-foot">
                  <div className="co-shop-foot-row">
                    <span>Tiền hàng ({shop.shop_name})</span>
                    <b>{vnd(shop.goods_total)}</b>
                  </div>
                  <div className="co-shop-foot-row">
                    <span>Phí giao hàng</span>
                    <span>
                      {shopMode === 'PICKUP' ? (
                        <b className="ok">0đ (Miễn phí)</b>
                      ) : addressId === null ? (
                        <span className="muted">Chọn địa chỉ để tính</span>
                      ) : quote.isLoading ? (
                        <span className="muted">Đang tính…</span>
                      ) : sq?.status === 'QUOTED' && sq.fee !== null ? (
                        <b>{vnd(sq.fee)}</b>
                      ) : sq?.status === 'FAILED' ? (
                        <span className="err">Không giao được tới địa chỉ này</span>
                      ) : (
                        <span className="muted">Đang tính…</span>
                      )}
                    </span>
                  </div>
                </div>
              </section>
            )
          })}

          {/* 2. Địa chỉ giao hàng (chỉ hiện khi có ít nhất 1 cửa hàng chọn Giao hàng tận nhà, hoặc chưa có địa chỉ nào) */}
          {(hasAnyDelivery || addressId === null) && (
            <section className="panel" aria-labelledby="co-addr">
              <h2 id="co-addr">Địa chỉ giao hàng</h2>
              {!hasAnyDelivery && addressId === null && (
                <p className="pickup-warn">
                  Vui lòng thêm ít nhất một địa chỉ nhận hàng mặc định để hoàn tất đặt đơn.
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
                        <input
                          type="radio"
                          name="address"
                          checked={addressId === a.address_id}
                          onChange={() => setChosen(a.address_id)}
                        />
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
          )}

          {/* 3. Cách thanh toán */}
          <section className="panel" aria-labelledby="co-pay">
            <h2 id="co-pay">Cách thanh toán</h2>
            <div role="radiogroup" aria-labelledby="co-pay" className="choices">
              {(['COD', 'ONLINE'] as const).map((m) => (
                <label key={m} className={`choice ${method === m ? 'on' : ''}`}>
                  <input type="radio" name="method" checked={method === m} onChange={() => setMethod(m)} />
                  <span>
                    <b>{paymentMethod(m)}</b>
                    <br />
                    <span className="muted">
                      {m === 'COD'
                        ? 'Trả tiền mặt cho người giao hàng.'
                        : 'Thanh toán trên cổng mô phỏng trong 30 phút sau khi đặt.'}
                    </span>
                  </span>
                </label>
              ))}
            </div>
          </section>
        </div>

        {/* Tóm tắt */}
        <aside className="panel summary" aria-label="Tóm tắt đơn hàng">
          <h2>Tóm tắt</h2>
          <dl className="facts">
            <dt>Tiền hàng</dt>
            <dd>{vnd(subtotal)}</dd>
            <dt>Phí giao hàng</dt>
            <dd>
              {allPickup ? (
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
            Tổng thanh toán <b className="price">{finalTotal !== null ? vnd(finalTotal) : '–'}</b>
          </p>
          {place.isError && (
            <p className="err" role="alert">
              {messageOf(place.error)}
            </p>
          )}
          {hasAnyDelivery && q && !deliveryShopsReady && (
            <p className="flag flag-bad">
              Có cửa hàng chưa báo được phí giao. Hãy đổi địa chỉ hoặc chọn nhận tại cửa hàng.
            </p>
          )}
          {hasBlockedLine && (
            <p className="flag flag-bad">
              Có sản phẩm không khả dụng hoặc vượt tồn kho. Hãy điều chỉnh để tiếp tục.
            </p>
          )}
          <button
            type="button"
            className="btn btn-primary btn-block co-submit-btn"
            disabled={!canPlaceOrder}
            onClick={() => place.mutate()}
          >
            {place.isPending ? 'Đang đặt hàng…' : `Đặt hàng${finalTotal !== null ? ` · ${vnd(finalTotal)}` : ''}`}
          </button>
          <Link to="/tim-kiem" className="btn btn-ghost btn-block">
            Tiếp tục mua sắm
          </Link>
        </aside>
      </div>

      <DeleteConfirmDialog
        open={!!pendingDelete}
        productName={pendingDelete?.product_name ?? ''}
        pending={updateCartItem.isPending}
        onCancel={() => setPendingDelete(null)}
        onConfirm={(dontAskAgain) => {
          if (dontAskAgain) setSkipDeleteConfirm(true)
          if (pendingDelete) {
            updateCartItem.mutate({ productId: pendingDelete.product_id, quantity: 0 })
          }
        }}
      />
    </div>
  )
}
