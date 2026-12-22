import type { CartOut, QuoteSetOut } from '../api/types'

export type Fulfillment = 'DELIVERY' | 'PICKUP'
type CartLine = CartOut['shops'][number]['lines'][number]

/** What a shop card may say about its fee: only a value the backend quoted for the chosen kind is a number. */
export type ShopFee = { kind: 'QUOTED'; amount: number } | { kind: 'FAILED' } | { kind: 'PENDING' }

export type ShopCard = {
  sellerId: number
  shopName: string
  goodsTotal: number
  itemCount: number
  lines: CartLine[]
  fee: ShopFee
  /** PICKUP only: the shop's ship-from address, as the quote returns it. */
  pickupAddress: string | null
}

/** A quote counts only when it was made for the delivery / pickup choice now on screen. */
const usable = (quote: QuoteSetOut | undefined, fulfillment: Fulfillment) => (quote && quote.fulfillment_type === fulfillment ? quote : undefined)

/** One card per shop of the cart, in cart order, with that shop's quoted fee and pickup address. */
export function shopCards(cart: CartOut, quote: QuoteSetOut | undefined, fulfillment: Fulfillment): ShopCard[] {
  const q = usable(quote, fulfillment)
  return cart.shops.map((shop) => {
    const sq = q?.shops.find((s) => s.seller_id === shop.seller_id)
    const fee: ShopFee =
      sq?.status === 'QUOTED' && sq.fee !== null ? { kind: 'QUOTED', amount: sq.fee } : sq?.status === 'FAILED' ? { kind: 'FAILED' } : { kind: 'PENDING' }
    return {
      sellerId: shop.seller_id,
      shopName: shop.shop_name,
      goodsTotal: shop.goods_total,
      itemCount: shop.lines.reduce((n, l) => n + l.quantity, 0),
      lines: shop.lines,
      fee,
      pickupAddress: fulfillment === 'PICKUP' ? (sq?.pickup_address ?? null) : null,
    }
  })
}

/** The summary: the backend's own delivery_total / grand_total, or null until a ready quote of the chosen kind exists. */
export function orderTotals(cart: CartOut, quote: QuoteSetOut | undefined, fulfillment: Fulfillment) {
  const q = usable(quote, fulfillment)
  const ready = !!q?.ready
  return {
    goods: q?.goods_total ?? cart.goods_total,
    delivery: ready ? q!.delivery_total : null,
    total: ready ? q!.grand_total : null,
  }
}

type Store = { getItem: (key: string) => string | null; setItem: (key: string, value: string) => void }
const SKIP_KEY = 'sanchay.skip-delete-confirm'

/** "Không hỏi lại cho lần sau" for removing a cart line, kept in this browser's localStorage only. */
export function deleteConfirm(store: Store) {
  return {
    shouldAsk(): boolean {
      try {
        return store.getItem(SKIP_KEY) !== '1'
      } catch {
        return true
      }
    },
    rememberSkip(): void {
      try {
        store.setItem(SKIP_KEY, '1')
      } catch {
        // storage blocked: keep asking
      }
    },
  }
}
