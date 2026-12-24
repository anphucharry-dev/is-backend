import { useMutation, useQueries, useQuery, useQueryClient } from '@tanstack/react-query'
import { MapPin, Minus, Plus, Store, Trash2, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, imageUrl, messageOf } from '../api/client'
import { useBuyerApi } from '../api/buyer'
import { useCartLine } from '../api/cart'
import { useAddresses, useCart } from '../api/hooks'
import type { CatalogDetail, OrderOut, QuoteSetOut } from '../api/types'
import { Empty, ErrorState, Loading } from '../components/States'
import { useToast } from '../components/Toast'
import { deleteConfirm, fulfillmentBody, orderTotals, quoteMatches, shopCards, type Choices, type Fulfillment, type ShopCard, type ShopFee } from '../lib/checkoutView'
import { vnd } from '../lib/format'
import { paymentMethod } from '../lib/labels'
import { AddressForm } from './Addresses'
import './Checkout.css'

const newKey = () => `web-${crypto.randomUUID()}`
const skipPref = () => deleteConfirm(localStorage)
type Line = ShopCard['lines'][number]

/** Layout from origin/frontend-fix 70a9789 (shop cards, thumbnails, delete confirm), on our cart / quote / order API. */
function DeleteConfirmDialog({ line, onCancel, onConfirm }: { line: Line | null; onCancel: () => void; onConfirm: (dontAskAgain: boolean) => void }) {
  const ref = useRef<HTMLDialogElement>(null)
  const [dontAskAgain, setDontAskAgain] = useState(false)
  useEffect(() => {
    if (line) {
      setDontAskAgain(false)
      if (ref.current && !ref.current.open) ref.current.showModal()
    } else if (ref.current?.open) ref.current.close()
  }, [line])
  if (!line) return null
  return (
    <dialog ref={ref} className="dialog del-confirm-modal" onClose={onCancel} onClick={(e) => e.target === ref.current && onCancel()} aria-labelledby="del-confirm-title">
      <div className="del-confirm-body">
        <div className="del-confirm-icon" aria-hidden>
          <Trash2 size={32} strokeWidth={1.8} />
        </div>
        <h2 id="del-confirm-title">Bạn có muốn xóa sản phẩm</h2>
        <p className="del-confirm-name">{line.product_name}</p>
        <label className="del-confirm-check">
          <input type="checkbox" checked={dontAskAgain} onChange={(e) => setDontAskAgain(e.target.checked)} />
          <span>Không hỏi lại cho lần sau</span>
        </label>
        <div className="del-confirm-actions">
          <button type="button" className="del-btn-cancel" onClick={onCancel}>
            Hủy
          </button>
          <button type="button" className="del-btn-ok" onClick={() => onConfirm(dontAskAgain)}>
            Xóa
          </button>
        </div>
      </div>
    </dialog>
  )
}

function ProductRow({ line, detail, onRequestDelete }: { line: Line; detail?: CatalogDetail; onRequestDelete: (line: Line) => void }) {
  const { set, pending } = useCartLine(line.product_id)
  const shown = detail ? (detail.display_image_id ?? detail.front_image_id) : null
  return (
    <li className="co-prod-row">
      <div className="co-prod-thumb-wrap">
        <Link to={`/san-pham/${line.product_id}`} className="co-prod-thumb">
          {shown ? <img src={imageUrl(shown)} alt={line.product_name} loading="lazy" /> : <div className="co-prod-thumb-fallback">{detail?.category.category_name ?? line.product_name.slice(0, 2).toUpperCase()}</div>}
        </Link>
        <button type="button" className="co-prod-remove" aria-label={`Xóa ${line.product_name} khỏi giỏ`} onClick={() => onRequestDelete(line)} disabled={pending}>
          <X size={12} strokeWidth={2.5} aria-hidden />
        </button>
      </div>
      <div className="co-prod-mid">
        <Link to={`/san-pham/${line.product_id}`} className="co-prod-name">
          {line.product_name}
        </Link>
        <span className="muted">
          {vnd(line.current_price)} × {line.quantity}
        </span>
        {!line.purchasable && <p className="flag flag-bad">Sản phẩm không còn bán. Hãy xóa khỏi giỏ để tiếp tục.</p>}
        {line.purchasable && line.short && <p className="flag flag-bad">Chỉ còn {line.available_quantity} sản phẩm. Hãy giảm số lượng.</p>}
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
            <button type="button" disabled={pending} aria-label="Giảm số lượng" onClick={() => (line.quantity <= 1 ? onRequestDelete(line) : set(line.quantity - 1))}>
              <Minus size={14} aria-hidden />
            </button>
            <span>{line.quantity}</span>
            <button type="button" disabled={pending || line.quantity >= line.available_quantity} aria-label="Tăng số lượng" onClick={() => set(line.quantity + 1)}>
              <Plus size={14} aria-hidden />
            </button>
          </div>
        )}
      </div>
    </li>
  )
}

/** Removes a line after the dialog (or straight away once "Không hỏi lại" was ticked). */
function useRemoveLine() {
  const call = useBuyerApi()
  const queries = useQueryClient()
  const toast = useToast()
  return useMutation({
    mutationFn: (productId: number) => call(`/buyers/me/cart/items/${productId}`, { method: 'DELETE' }),
    onSuccess: () => queries.invalidateQueries({ queryKey: ['cart'] }),
    onError: (error) => toast(messageOf(error), 'error'),
  })
}

function FeeText({ fee, fulfillment, hasAddress, loading, failed }: { fee: ShopFee; fulfillment: Fulfillment; hasAddress: boolean; loading: boolean; failed: boolean }) {
  if (failed) return <span className="err">Chưa lấy được báo giá</span>
  if (!hasAddress) return <span className="muted">Chọn địa chỉ để tính</span>
  if (fee.kind === 'QUOTED')
    return fee.amount === 0 && fulfillment === 'PICKUP' ? (
      <b className="ok">0đ (Nhận tại cửa hàng)</b>
    ) : (
      <b>{vnd(fee.amount)}</b>
    )
  if (fee.kind === 'FAILED') return <span className="err">Không giao được tới địa chỉ này</span>
  return <span className="muted">{loading ? 'Đang tính…' : 'Đang chờ báo giá…'}</span>
}

export function Checkout() {
  const cart = useCart()
  const addresses = useAddresses()
  const call = useBuyerApi()
  const queries = useQueryClient()
  const navigate = useNavigate()
  const toast = useToast()
  // Each shop card's own tab (seller_id -> DELIVERY / PICKUP); the order stores the choice per shop.
  const [choices, setChoices] = useState<Choices>({})
  const [chosen, setChosen] = useState<number | null>(null)
  const [method, setMethod] = useState<'COD' | 'ONLINE'>('COD')
  const [adding, setAdding] = useState(false)
  const [pendingDelete, setPendingDelete] = useState<Line | null>(null)
  const remove = useRemoveLine()
  // One request_key per attempt: pressing the button twice cannot create two orders; a changed choice starts a new attempt.
  const key = useRef(newKey())
  const list = addresses.data ?? []
  const selectedAddr = list.find((a) => a.address_id === chosen) ?? list.find((a) => a.is_default) ?? list[0]
  const addressId = selectedAddr?.address_id ?? null

  const body = cart.data ? fulfillmentBody(cart.data, choices) : null
  const choiceKey = JSON.stringify(body?.shops ?? {})
  const quote = useQuery({
    // A new quote whenever any shop's tab changes: a PICKUP quote (fee 0) only pays for that shop's PICKUP order.
    queryKey: ['quote', addressId, choiceKey, cart.data?.goods_total, cart.data?.item_count],
    queryFn: () => call<QuoteSetOut>('/buyers/me/quotes', { method: 'POST', json: { address_id: addressId, ...body } }),
    enabled: addressId !== null && !!cart.data && cart.data.item_count > 0,
    staleTime: 0,
    retry: false,
  })
  useEffect(() => {
    key.current = newKey()
  }, [addressId, method, choiceKey])

  // Thumbnails: the same /products/{id} detail (and cache) the product page uses.
  const productIds = cart.data?.shops.flatMap((s) => s.lines.map((l) => l.product_id)) ?? []
  const details = useQueries({
    queries: productIds.map((id) => ({ queryKey: ['product', id], queryFn: () => api<CatalogDetail>(`/products/${id}`), staleTime: 5 * 60 * 1000 })),
  })
  const detailOf = (id: number) => details[productIds.indexOf(id)]?.data

  const confirmPrices = useMutation({
    mutationFn: () => call('/buyers/me/cart/confirm-prices', { method: 'POST' }),
    onSuccess: () => {
      queries.invalidateQueries({ queryKey: ['cart'] })
      toast('Đã cập nhật giá mới trong giỏ.')
    },
    onError: (e) => toast(messageOf(e), 'error'),
  })

  const totals = cart.data ? orderTotals(cart.data, quote.data, choices) : null
  const kinds = Object.values(body?.shops ?? {})
  const anyPickup = kinds.includes('PICKUP')
  const allPickup = kinds.length > 0 && kinds.every((k) => k === 'PICKUP')
  const summary = allPickup ? 'PICKUP' : anyPickup ? 'MIXED' : 'DELIVERY'
  const place = useMutation({
    mutationFn: () => call<OrderOut>('/buyers/me/orders', { method: 'POST', json: { address_id: addressId, payment_method: method, ...body, request_key: key.current } }),
    onSuccess: (order) => {
      queries.invalidateQueries({ queryKey: ['cart'] })
      queries.invalidateQueries({ queryKey: ['orders'] })
      if (method === 'ONLINE')
        navigate(`/thanh-toan/${order.order_id}`, {
          replace: true,
          state: { fulfillment: summary, effectiveShippingFee: totals?.delivery ?? null, finalTotal: totals?.total ?? null },
        })
      else {
        toast(anyPickup ? 'Đã đặt hàng. Mã nhận hàng có trong chi tiết đơn.' : 'Đã đặt hàng. Bạn trả tiền khi nhận hàng.')
        navigate(`/don-hang/${order.order_id}`, { replace: true })
      }
    },
  })

  if (cart.isLoading || addresses.isLoading) return <Loading />
  if (cart.isError) return <ErrorState error={cart.error} retry={() => cart.refetch()} />
  if (!cart.data || cart.data.item_count === 0 || !totals)
    return (
      <Empty title="Giỏ hàng đang trống">
        <Link to="/tim-kiem">Xem sản phẩm</Link>
      </Empty>
    )

  const cards = shopCards(cart.data, quote.data, choices)
  const lines = cards.flatMap((c) => c.lines)
  const priceChanged = lines.some((l) => l.price_changed)
  const blocked = lines.some((l) => !l.purchasable || l.short)
  const matches = quoteMatches(cart.data, quote.data, choices)
  const canPlace = matches && !priceChanged && !blocked && !place.isPending

  function requestDelete(line: Line) {
    if (skipPref().shouldAsk()) setPendingDelete(line)
    else remove.mutate(line.product_id)
  }

  return (
    <div className="wrap co-page">
      <nav className="crumbs" aria-label="Đường dẫn">
        <Link to="/">Trang chủ</Link>
        <span aria-hidden>/</span>
        <Link to="/gio-hang">Giỏ hàng</Link>
        <span aria-hidden>/</span>
        <span aria-current="page">Đặt hàng</span>
      </nav>
      <div className="co-head-row">
        <h1>Đặt hàng</h1>
        <span className="muted">
          {cart.data.item_count} sản phẩm từ {cards.length} cửa hàng
        </span>
      </div>

      {priceChanged && (
        <div className="notice" role="alert">
          <span>Giá của một số sản phẩm đã đổi từ lúc bạn thêm vào giỏ. Xem lại rồi xác nhận giá mới để đặt hàng.</span>
          <button type="button" className="btn btn-primary" onClick={() => confirmPrices.mutate()} disabled={confirmPrices.isPending}>
            Xác nhận giá mới
          </button>
        </div>
      )}

      <div className="cart-grid">
        <div className="co-main-col">
          {cards.map((card) => (
            <section key={card.sellerId} className="panel co-shop-card" aria-label={card.shopName}>
              <div className="co-shop-head">
                <div className="co-shop-title">
                  <Store size={18} className="co-shop-ico" aria-hidden />
                  <h2>{card.shopName}</h2>
                </div>
                <span className="co-shop-count">{card.itemCount} sản phẩm</span>
              </div>
              <div role="radiogroup" aria-label={`Cách nhận hàng của ${card.shopName}`} className="fulfill-tabs">
                {(['DELIVERY', 'PICKUP'] as const).map((kind) => (
                  <label key={kind} className={`fulfill-tab ${card.fulfillment === kind ? 'on' : ''}`}>
                    <input
                      type="radio"
                      name={`fulfillment-${card.sellerId}`}
                      className="sr-only"
                      checked={card.fulfillment === kind}
                      onChange={() => setChoices((prev) => ({ ...prev, [card.sellerId]: kind }))}
                    />
                    {kind === 'DELIVERY' ? 'Giao hàng tận nhà' : 'Nhận tại cửa hàng'}
                    {kind === 'PICKUP' && <span className="fulfill-badge">Không phí giao</span>}
                  </label>
                ))}
              </div>
              {card.fulfillment === 'PICKUP' && (
                <div className="co-pickup-box">
                  <MapPin size={16} aria-hidden /> <b>Nhận tại:</b> {card.pickupAddress ?? (quote.isFetching ? 'Đang lấy địa chỉ cửa hàng…' : '–')}
                  <p className="muted pickup-note">Đưa mã nhận hàng (trong chi tiết đơn) cho cửa hàng khi đến nhận. Cửa hàng giữ hàng 3 ngày sau khi nhận đơn.</p>
                </div>
              )}
              <ul className="co-prod-list">
                {card.lines.map((line) => (
                  <ProductRow key={line.product_id} line={line} detail={detailOf(line.product_id)} onRequestDelete={requestDelete} />
                ))}
              </ul>
              <div className="co-shop-foot">
                <div className="co-shop-foot-row">
                  <span>Tiền hàng</span>
                  <b>{vnd(card.goodsTotal)}</b>
                </div>
                <div className="co-shop-foot-row">
                  <span>{card.fulfillment === 'PICKUP' ? 'Phí nhận tại cửa hàng' : 'Phí giao hàng'}</span>
                  <span>
                    <FeeText fee={card.fee} fulfillment={card.fulfillment} hasAddress={addressId !== null} loading={quote.isFetching} failed={quote.isError && !quote.isFetching} />
                  </span>
                </div>
              </div>
            </section>
          ))}

          <section className="panel" aria-labelledby="co-addr">
            <h2 id="co-addr">{allPickup ? 'Thông tin người nhận' : 'Địa chỉ giao hàng'}</h2>
            {allPickup && <p className="muted">Tên và số điện thoại lấy từ địa chỉ bạn chọn; cửa hàng dùng để liên hệ khi bạn đến nhận.</p>}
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
                        ? allPickup
                          ? 'Trả tiền mặt khi nhận hàng tại cửa hàng.'
                          : anyPickup
                            ? 'Trả tiền mặt cho người giao hàng, hoặc tại cửa hàng khi bạn đến nhận.'
                            : 'Trả tiền mặt cho người giao hàng.'
                        : 'Thanh toán trên cổng mô phỏng trong 30 phút sau khi đặt.'}
                    </span>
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
            <dd>{vnd(totals.goods)}</dd>
            <dt>Phí giao hàng</dt>
            <dd>{totals.delivery !== null ? vnd(totals.delivery) : '–'}</dd>
          </dl>
          <p className="total-line">
            Tổng cộng <b className="price">{totals.total !== null ? vnd(totals.total) : '–'}</b>
          </p>
          {place.isError && (
            <p className="err" role="alert">
              {messageOf(place.error)}
            </p>
          )}
          {quote.isError && !quote.isFetching && (
            <div className="flag flag-bad" role="alert">
              <p>Chưa lấy được phí giao hàng: {messageOf(quote.error)}</p>
              <button type="button" className="btn btn-ghost" onClick={() => quote.refetch()}>Thử lại</button>
            </div>
          )}
          {quote.data && !quote.isError && !quote.isFetching && !matches && (
            <div className="flag flag-bad" role="alert">
              <p>Có cửa hàng chưa báo được phí giao. Thử lại, đổi địa chỉ hoặc chọn nhận tại cửa hàng.</p>
              <button type="button" className="btn btn-ghost" onClick={() => quote.refetch()}>Thử lại</button>
            </div>
          )}
          {quote.isFetching && !matches && <p className="muted" role="status">Đang lấy phí giao hàng…</p>}
          {blocked && <p className="flag flag-bad">Có sản phẩm không còn bán hoặc vượt số lượng còn lại. Hãy điều chỉnh để tiếp tục.</p>}
          <button type="button" className="btn btn-primary btn-block co-submit-btn" disabled={!canPlace} onClick={() => place.mutate()}>
            {place.isPending ? 'Đang đặt hàng…' : `Đặt hàng${totals.total !== null ? ` · ${vnd(totals.total)}` : ''}`}
          </button>
          <Link to="/gio-hang" className="btn btn-ghost btn-block">
            Quay lại giỏ hàng
          </Link>
          <Link to="/tim-kiem" className="btn btn-ghost btn-block">
            Tiếp tục mua sắm
          </Link>
        </aside>
      </div>

      <DeleteConfirmDialog
        line={pendingDelete}
        onCancel={() => setPendingDelete(null)}
        onConfirm={(dontAskAgain) => {
          if (dontAskAgain) skipPref().rememberSkip()
          if (pendingDelete) remove.mutate(pendingDelete.product_id)
          setPendingDelete(null)
        }}
      />
    </div>
  )
}
