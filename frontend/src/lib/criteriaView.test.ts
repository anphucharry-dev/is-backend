import { describe, expect, it } from 'vitest'
import { ApiError } from '../api/client'
import { changed, impactLines, impactOf, itemEffects, paperFacts } from './criteriaView'

const egg = { item_name: 'Trứng', is_animal_product: true, is_mandatory: true, is_active: true }

describe('the review criteria', () => {
  it('sends only what was changed', () => {
    expect(changed(egg, egg)).toEqual({})
    expect(changed(egg, { ...egg, item_name: 'Trứng gà', is_mandatory: false })).toEqual({ item_name: 'Trứng gà', is_mandatory: false })
  })
  it('says what a change does, and nothing when only the name changes', () => {
    expect(itemEffects(egg, { ...egg, item_name: 'Trứng gà' })).toEqual([])
    expect(itemEffects(egg, { ...egg, is_active: false })).toHaveLength(3)
    expect(itemEffects({ ...egg, is_active: false }, egg).join(' ')).toContain('phải khai mục này')
    expect(itemEffects(null, { ...egg, is_animal_product: false, is_mandatory: false })).toEqual(['Người mua chọn tránh được nguyên liệu này ngay.'])
  })
  it('puts the numbers into words, and reads them from that one refusal only', () => {
    const e = new ApiError(409, 'IMPACT_CONFIRM_REQUIRED', '', { products_leaving_vegan_filter: 12, products_missing_for_avoid_filter: 0, affected_products: 12 })
    expect(impactLines(impactOf(e)!, 'Lạc')).toEqual(['12 sản phẩm đã duyệt sẽ không còn qua bộ lọc Thuần chay.'])
    expect(impactLines({ leaving: 0, missing: 3 }, 'Lạc')[0]).toContain('sẽ không hiện khi khách chọn tránh “Lạc”')
    expect(impactLines({ leaving: 0, missing: 3 }, 'Lạc', true)[0]).toContain('đã không hiện')
    expect([impactOf(new ApiError(409, 'AVOID_ITEM_NAME_TAKEN', '')), impactOf(null)]).toEqual([null, null])
  })
  it('asks the kind of business only for papers of sellers', () => {
    expect(paperFacts({ applies_to: 'PRODUCT', seller_requirement: 'NONE', has_expiry: true })).toBe('Có ngày hết hạn')
    expect(paperFacts({ applies_to: 'SELLER', seller_requirement: 'HOUSEHOLD', has_expiry: false })).toBe('Bắt buộc với hộ kinh doanh · Không có ngày hết hạn')
  })
})
