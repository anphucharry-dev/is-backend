import type { CartOut, QuoteSetOut } from '../api/types'

export type Fulfillment = 'DELIVERY' | 'PICKUP'
/** Each shop's tab: seller_id -> DELIVERY / PICKUP. A shop not in the map is DELIVERY. */
export type Choices = Record<number, Fulfillment>
type CartLine = CartOut['shops'][number]['lines'][number]

/** What a shop card may say about its fee: only a value the backend quoted for that shop's chosen kind is a number. */
export type ShopFee = { kind: 'QUOTED'; amount: number } | { kind: 'FAILED' } | { kind: 'PENDING' }

export type ShopCard = {
  sellerId: number
  shopName: string
  goodsTotal: number
  itemCount: number
  lines: CartLine[]
  fulfillment: Fulfillment
  fee: ShopFee
  /** PICKUP only: the shop's ship-from address, as the quote returns it. */
  pickupAddress: string | null
}

export const kindOf = (choices: Choices, sellerId: number): Fulfillment => choices[sellerId] ?? 'DELIVERY'

/** The body for POST /buyers/me/quotes and /orders: every cart shop's choice, spelled out. */
export function fulfillmentBody(cart: CartOut, choices: Choices) {
  return {
    fulfillment_type: 'DELIVERY' as const,
    shops: Object.fromEntries(cart.shops.map((s) => [String(s.seller_id), kindOf(choices, s.seller_id)])) as Record<string, Fulfillment>,
  }
}

/** The quote of one shop, only when it was made for the kind now chosen on that shop's tab. */
const shopQuote = (quote: QuoteSetOut | undefined, sellerId: number, kind: Fulfillment) => {
  const sq = quote?.shops.find((s) => s.seller_id === sellerId)
  return sq && sq.fulfillment_type === kind ? sq : undefined
}

/** One card per shop of the cart, in cart order, with that shop's choice, quoted fee and pickup address. */
export function shopCards(cart: CartOut, quote: QuoteSetOut | undefined, choices: Choices): ShopCard[] {
  return cart.shops.map((shop) => {
    const kind = kindOf(choices, shop.seller_id)
    const sq = shopQuote(quote, shop.seller_id, kind)
    const fee: ShopFee =
      sq?.status === 'QUOTED' && sq.fee !== null ? { kind: 'QUOTED', amount: sq.fee } : sq?.status === 'FAILED' ? { kind: 'FAILED' } : { kind: 'PENDING' }
    return {
      sellerId: shop.seller_id,
      shopName: shop.shop_name,
      goodsTotal: shop.goods_total,
      itemCount: shop.lines.reduce((n, l) => n + l.quantity, 0),
      lines: shop.lines,
      fulfillment: kind,
      fee,
      pickupAddress: kind === 'PICKUP' ? (sq?.pickup_address ?? null) : null,
    }
  })
}

/** True only when the backend's quote is ready and every cart shop's quote has the kind now chosen for it. */
export function quoteMatches(cart: CartOut, quote: QuoteSetOut | undefined, choices: Choices): boolean {
  return !!quote?.ready && cart.shops.every((s) => shopQuote(quote, s.seller_id, kindOf(choices, s.seller_id))?.status === 'QUOTED')
}

/** The summary: the backend's own delivery_total / grand_total, or null until a ready quote matching every tab exists. */
export function orderTotals(cart: CartOut, quote: QuoteSetOut | undefined, choices: Choices) {
  const ok = quoteMatches(cart, quote, choices)
  return {
    goods: quote?.goods_total ?? cart.goods_total,
    delivery: ok ? quote!.delivery_total : null,
    total: ok ? quote!.grand_total : null,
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
