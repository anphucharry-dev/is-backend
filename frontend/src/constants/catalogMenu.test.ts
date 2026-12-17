import { describe, expect, it } from 'vitest'
import { CATEGORY_DISPLAY_MAP, CATEGORY_IDS, DIET_MENU_ITEMS } from './catalogMenu'

describe('catalogMenu constants', () => {
  it('defines the fixed 4 diet entries with Vegan expanded by default and 3 sub-options', () => {
    expect(DIET_MENU_ITEMS).toHaveLength(4)
    const [vegan, lacto, ovo, ovoLacto] = DIET_MENU_ITEMS

    expect(vegan.defaultOpen).toBe(true)
    expect(vegan.children).toHaveLength(3)
    expect(vegan.children?.[0]).toMatchObject({ label: 'Tất cả thuần chay', dietType: 'VEGAN' })
    expect(vegan.children?.[1]).toMatchObject({
      label: 'Chay trường (Không ngũ vị tân)',
      description: 'Không Hành, Tỏi, Hẹ, Kiệu',
      dietType: 'VEGAN',
      noFivePungent: true,
    })
    expect(vegan.children?.[2]).toMatchObject({
      label: 'Thuần chay thông thường',
      description: 'Thuần thực vật, có thể gồm ngũ vị tân',
      dietType: 'VEGAN',
      noFivePungent: false,
    })

    expect(lacto.dietType).toBe('LACTO')
    expect(ovo.dietType).toBe('OVO')
    expect(ovoLacto.dietType).toBe('OVO_LACTO')
  })

  it('keeps exactly categoryId 1..6 matching backend seed ids', () => {
    expect(CATEGORY_IDS).toEqual([1, 2, 3, 4, 5, 6])
    expect(Object.keys(CATEGORY_DISPLAY_MAP).map(Number)).toEqual([1, 2, 3, 4, 5, 6])
    expect(CATEGORY_DISPLAY_MAP[1].label).toBe('Nước chấm & Gia vị')
    expect(CATEGORY_DISPLAY_MAP[6].label).toBe('Bánh kẹo & Ăn vặt')
  })
})
