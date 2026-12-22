import { describe, expect, it } from 'vitest'
import type { CartOut, QuoteSetOut } from '../api/types'
import { deleteConfirm, orderTotals, shopCards } from './checkoutView'

const line = (product_id: number, quantity: number, current_price: number) => ({
  product_id, product_name: `P${product_id}`, quantity, price_at_add: current_price, current_price,
  price_changed: false, purchasable: true, available_quantity: 50, short: false,
})
const CART: CartOut = {
  goods_total: 150000,
  item_count: 4,
  shops: [
    { seller_id: 7, shop_name: 'Vườn Chay An Lạc', goods_total: 68000, lines: [line(7, 1, 32000), line(18, 1, 36000)] },
    { seller_id: 3, shop_name: 'Thiện Tâm Foods', goods_total: 82000, lines: [line(1, 2, 29000), line(9, 1, 24000)] },
  ],
}
const shopQuote = (seller_id: number, shop_name: string, fee: number | null, status: 'QUOTED' | 'AWAITING' | 'FAILED', pickup_address: string | null = null) => ({
  seller_id, shop_name, quote_id: seller_id * 10, status, fee, expires_at: null, goods_total: 0, pickup_address,
})
const DELIVERY: QuoteSetOut = {
  address_id: 1, fulfillment_type: 'DELIVERY', goods_total: 150000, delivery_total: 45000, grand_total: 195000, ready: true,
  // the quote lists shops in its own order
  shops: [shopQuote(3, 'Thiện Tâm Foods', 25000, 'QUOTED'), shopQuote(7, 'Vườn Chay An Lạc', 20000, 'QUOTED')],
}
const PICKUP: QuoteSetOut = {
  address_id: 1, fulfillment_type: 'PICKUP', goods_total: 150000, delivery_total: 0, grand_total: 150000, ready: true,
  shops: [shopQuote(7, 'Vườn Chay An Lạc', 0, 'QUOTED', '12 Lê Lợi, Bến Nghé, TP. Hồ Chí Minh'), shopQuote(3, 'Thiện Tâm Foods', 0, 'QUOTED', '5 Trần Phú, Hải Châu, Đà Nẵng')],
}

describe('shopCards: one card per shop of the cart', () => {
  it('groups lines by shop in cart order with each shop count and goods total', () => {
    const cards = shopCards(CART, DELIVERY, 'DELIVERY')
    expect(cards.map((c) => [c.sellerId, c.shopName, c.lines.map((l) => l.product_id), c.itemCount, c.goodsTotal])).toEqual([
      [7, 'Vườn Chay An Lạc', [7, 18], 2, 68000],
      [3, 'Thiện Tâm Foods', [1, 9], 3, 82000],
    ])
  })

  it('DELIVERY: each shop shows the fee the backend quoted for it, and no pickup address', () => {
    expect(shopCards(CART, DELIVERY, 'DELIVERY').map((c) => [c.fee, c.pickupAddress])).toEqual([
      [{ kind: 'QUOTED', amount: 20000 }, null],
      [{ kind: 'QUOTED', amount: 25000 }, null],
    ])
  })

  it('PICKUP: the pickup address of each shop comes from the quote, fee 0 as quoted', () => {
    expect(shopCards(CART, PICKUP, 'PICKUP').map((c) => [c.fee, c.pickupAddress])).toEqual([
      [{ kind: 'QUOTED', amount: 0 }, '12 Lê Lợi, Bến Nghé, TP. Hồ Chí Minh'],
      [{ kind: 'QUOTED', amount: 0 }, '5 Trần Phú, Hải Châu, Đà Nẵng'],
    ])
  })

  it('never shows a fee from a quote of the other kind (e.g. right after switching DELIVERY -> PICKUP)', () => {
    for (const card of shopCards(CART, DELIVERY, 'PICKUP')) expect(card).toMatchObject({ fee: { kind: 'PENDING' }, pickupAddress: null })
    for (const card of shopCards(CART, PICKUP, 'DELIVERY')) expect(card).toMatchObject({ fee: { kind: 'PENDING' }, pickupAddress: null })
  })

  it('a shop missing from the quote, awaiting or failed is never shown with a made-up fee', () => {
    const partial: QuoteSetOut = { ...DELIVERY, ready: false, delivery_total: null, grand_total: null, shops: [shopQuote(7, 'Vườn Chay An Lạc', null, 'FAILED')] }
    expect(shopCards(CART, partial, 'DELIVERY').map((c) => c.fee)).toEqual([{ kind: 'FAILED' }, { kind: 'PENDING' }])
    expect(shopCards(CART, undefined, 'DELIVERY').map((c) => c.fee)).toEqual([{ kind: 'PENDING' }, { kind: 'PENDING' }])
  })
})

describe('orderTotals: the summary shows exactly what the backend will charge', () => {
  it('uses delivery_total and grand_total of a ready quote of the chosen kind', () => {
    expect(orderTotals(CART, DELIVERY, 'DELIVERY')).toEqual({ goods: 150000, delivery: 45000, total: 195000 })
    expect(orderTotals(CART, PICKUP, 'PICKUP')).toEqual({ goods: 150000, delivery: 0, total: 150000 })
  })
  it('shows no fee or total while the quote is missing, not ready or of the other kind', () => {
    expect(orderTotals(CART, undefined, 'DELIVERY')).toEqual({ goods: 150000, delivery: null, total: null })
    expect(orderTotals(CART, DELIVERY, 'PICKUP')).toEqual({ goods: 150000, delivery: null, total: null })
    expect(orderTotals(CART, { ...DELIVERY, ready: false }, 'DELIVERY')).toEqual({ goods: 150000, delivery: null, total: null })
  })
})

describe('deleteConfirm: "Không hỏi lại cho lần sau" lives in localStorage only', () => {
  const memory = () => {
    const data = new Map<string, string>()
    return { getItem: (k: string) => data.get(k) ?? null, setItem: (k: string, v: string) => void data.set(k, v), data }
  }
  it('asks by default and stops asking once remembered', () => {
    const store = memory()
    const pref = deleteConfirm(store)
    expect(pref.shouldAsk()).toBe(true)
    pref.rememberSkip()
    expect(pref.shouldAsk()).toBe(false)
    expect(deleteConfirm(store).shouldAsk()).toBe(false)
    expect([...store.data.keys()]).toEqual(['sanchay.skip-delete-confirm'])
  })
  it('still asks when storage is unavailable', () => {
    const broken = { getItem: () => { throw new Error('blocked') }, setItem: () => { throw new Error('blocked') } }
    const pref = deleteConfirm(broken)
    pref.rememberSkip()
    expect(pref.shouldAsk()).toBe(true)
  })
})
