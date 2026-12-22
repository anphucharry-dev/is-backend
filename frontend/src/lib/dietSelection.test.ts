import { describe, expect, it } from 'vitest'
import { DIET_MENU_ITEMS, type DietSelection } from '../constants/catalogMenu'
import { planDietSelection } from './dietSelection'

const ITEMS = [
  { avoid_item_id: 1, item_name: 'Trứng' },
  { avoid_item_id: 2, item_name: 'Sữa' },
  { avoid_item_id: 3, item_name: 'Hành' },
  { avoid_item_id: 4, item_name: 'Tỏi' },
  { avoid_item_id: 5, item_name: 'Hẹ' },
  { avoid_item_id: 6, item_name: 'Kiệu' },
  { avoid_item_id: 7, item_name: 'Đậu phộng' },
]

/** Every clickable entry under THEO CHẾ ĐỘ ĂN, in menu order. */
const SELECTIONS: [string, DietSelection][] = DIET_MENU_ITEMS.flatMap((item) =>
  item.children
    ? item.children.map((c): [string, DietSelection] => [c.label, { dietType: c.dietType, ...(c.noFivePungent !== undefined ? { noFivePungent: c.noFivePungent } : {}) }])
    : [[item.label, { dietType: item.dietType! }] as [string, DietSelection]],
)

describe('planDietSelection (left menu THEO CHẾ ĐỘ ĂN)', () => {
  it('covers the 6 clickable diet entries', () => {
    expect(SELECTIONS.map(([label]) => label)).toEqual([
      'Tất cả thuần chay',
      'Chay trường (Không ngũ vị tân)',
      'Thuần chay thông thường',
      'Chay có sữa (Lacto)',
      'Chay có trứng (Ovo)',
      'Chay có trứng & sữa (Ovo-Lacto)',
    ])
  })

  it.each(SELECTIONS)('%s navigates once to a clean /tim-kiem, with no ?che-do= or ?tranh= left to re-apply', (_label, selection) => {
    expect(planDietSelection(selection, [7], ITEMS).to).toBe('/tim-kiem')
  })

  it('sets the diet and avoid list in the click itself', () => {
    const plan = (s: DietSelection, avoid: number[]) => {
      const { diet, avoid: next } = planDietSelection(s, avoid, ITEMS)
      return { diet, avoid: [...next].sort((a, b) => a - b) }
    }
    expect(plan({ dietType: 'VEGAN' }, [7])).toEqual({ diet: 'VEGAN', avoid: [7] })
    expect(plan({ dietType: 'VEGAN', noFivePungent: true }, [7])).toEqual({ diet: 'VEGAN', avoid: [3, 4, 5, 6, 7] })
    expect(plan({ dietType: 'VEGAN', noFivePungent: false }, [3, 4, 5, 6, 7])).toEqual({ diet: 'VEGAN', avoid: [7] })
    expect(plan({ dietType: 'LACTO' }, [2, 7])).toEqual({ diet: 'NON_VEGAN', avoid: [1, 7] })
    expect(plan({ dietType: 'OVO' }, [1, 7])).toEqual({ diet: 'NON_VEGAN', avoid: [2, 7] })
    expect(plan({ dietType: 'OVO_LACTO' }, [1, 2, 7])).toEqual({ diet: 'NON_VEGAN', avoid: [7] })
  })
})
