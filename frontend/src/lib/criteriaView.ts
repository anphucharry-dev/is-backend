/** What a change of the review criteria does, in words. No React here. */
import { ApiError } from '../api/client'
import type { CriteriaItem, CriteriaPaper } from '../api/types'
import { pick } from './labels'

export const PAPERS_NOTE = 'Không sửa giấy tờ đã nộp và không gỡ sản phẩm đang bán. Áp dụng cho mọi lần duyệt từ bây giờ, kể cả hồ sơ đang chờ.'
export const SHOP_PAPERS_NOTE = 'Giấy bắt buộc cũng được xét khi khôi phục cửa hàng tạm dừng hoặc bị đình chỉ: còn thiếu giấy thì chưa khôi phục được.'
export const ITEMS_NOTE = 'Bộ lọc của người mua đổi ngay. Lời khai của sản phẩm đã nộp không bị sửa.'

export const NEEDS = ['NONE', 'ALL', 'HOUSEHOLD', 'ENTERPRISE'] as const
export type Need = (typeof NEEDS)[number]
export const sellerNeed = pick({ NONE: 'Không bắt buộc', ALL: 'Bắt buộc với mọi người bán', HOUSEHOLD: 'Bắt buộc với hộ kinh doanh', ENTERPRISE: 'Bắt buộc với doanh nghiệp' })
export const paperFacts = (t: Pick<CriteriaPaper, 'applies_to' | 'seller_requirement' | 'has_expiry'>) =>
  [...(t.applies_to === 'SELLER' ? [sellerNeed(t.seller_requirement)] : []), t.has_expiry ? 'Có ngày hết hạn' : 'Không có ngày hết hạn'].join(' · ')

export type ItemFields = Pick<CriteriaItem, 'item_name' | 'is_animal_product' | 'is_mandatory' | 'is_active'>
export const itemFacts = (i: ItemFields) =>
  `${i.is_animal_product ? 'Có nguồn gốc động vật' : 'Không có nguồn gốc động vật'} · ${i.is_mandatory ? 'Người bán bắt buộc khai' : 'Người bán không bắt buộc khai'}`

/** Only what is different: an ingredient has no version, so a field nobody touched must not overwrite a colleague's change. */
export function changed(before: ItemFields, after: ItemFields): Partial<ItemFields> {
  const keys = (Object.keys(after) as (keyof ItemFields)[]).filter((k) => after[k] !== before[k])
  return Object.fromEntries(keys.map((k) => [k, after[k]]))
}

/** What happens at once; `before` is null for a new ingredient. */
export function itemEffects(before: ItemFields | null, after: ItemFields): string[] {
  const was = before?.is_active ? before : null
  const now = after.is_active ? after : null
  const out: string[] = []
  if (now && !was) out.push('Người mua chọn tránh được nguyên liệu này ngay.')
  if (was && !now) out.push('Người mua không còn chọn tránh được nguyên liệu này.')
  if (now?.is_mandatory && !was?.is_mandatory) out.push('Sản phẩm nộp duyệt từ bây giờ phải khai mục này.')
  if (was?.is_mandatory && !now?.is_mandatory) out.push('Sản phẩm nộp duyệt từ bây giờ không phải khai mục này nữa.')
  if (now?.is_animal_product && !was?.is_animal_product) out.push('Bộ lọc Thuần chay chỉ còn hiện sản phẩm đã khai không có hoặc chỉ có thể chứa nguyên liệu này.')
  if (was?.is_animal_product && !now?.is_animal_product) out.push('Bộ lọc Thuần chay không xét nguyên liệu này nữa, nên có thể hiện thêm sản phẩm.')
  return out
}

export type Impact = { leaving: number; missing: number }
/** The numbers of IMPACT_CONFIRM_REQUIRED, or null for any other answer. */
export function impactOf(error: unknown): Impact | null {
  if (!(error instanceof ApiError) || error.code !== 'IMPACT_CONFIRM_REQUIRED') return null
  const d = (error.details ?? {}) as Record<string, unknown>
  const n = (key: string) => (typeof d[key] === 'number' ? d[key] : 0)
  return { leaving: n('products_leaving_vegan_filter'), missing: n('products_missing_for_avoid_filter') }
}
/** `inUse`: buyers can avoid it already, so products without a declaration are not shown to them today either. */
export const impactLines = (i: Impact, name: string, inUse = false): string[] => [
  ...(i.leaving > 0 ? [`${i.leaving} sản phẩm đã duyệt sẽ không còn qua bộ lọc Thuần chay.`] : []),
  ...(i.missing > 0 ? [inUse ? `${i.missing} sản phẩm đã duyệt chưa khai mục này. Từ trước đến nay các sản phẩm này đã không hiện khi khách chọn tránh “${name}”.`
    : `${i.missing} sản phẩm đã duyệt chưa khai mục này, nên sẽ không hiện khi khách chọn tránh “${name}”.`] : []),
]
