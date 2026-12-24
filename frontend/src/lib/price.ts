import { vnd } from './format'

/** What the seller has typed so far, written as money; null while it is not a whole positive amount. */
export function typedPrice(text: string): string | null {
  const n = Number(text)
  return text.trim() !== '' && Number.isInteger(n) && n > 0 ? vnd(n) : null
}

export type PriceGuide = { usual_price: number | null; warn_above: number }

/** The question before saving an unusually high price; null when there is nothing to ask. Never a block. */
export function highPriceQuestion(price: number, guide: PriceGuide | null): string | null {
  if (!guide || price <= guide.warn_above) return null
  const usual = guide.usual_price ? `Giá thường gặp của ngành hàng này khoảng ${vnd(guide.usual_price)}.` : 'Giá này rất cao so với thực phẩm đóng gói.'
  return `Giá ${vnd(price)} cao bất thường. ${usual} Có gõ thừa số 0 không?`
}
