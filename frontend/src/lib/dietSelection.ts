import type { Diet } from '../api/types'
import type { DietSelection } from '../constants/catalogMenu'
import { fold } from './format'

type AvoidItem = { avoid_item_id: number; item_name: string }

const FIVE_PUNGENT_NAMES = ['Hành', 'Tỏi', 'Hẹ', 'Kiệu']

function idsOf(items: AvoidItem[], names: string[]): number[] {
  const wanted = names.map(fold)
  return items.filter((item) => wanted.includes(fold(item.item_name))).map((item) => item.avoid_item_id)
}

/**
 * What one click on a THEO CHẾ ĐỘ ĂN entry does: the diet and avoid list to apply right away, and the single
 * clean URL to open. Nothing is left in the URL for the search page to re-apply.
 */
export function planDietSelection({ dietType, noFivePungent }: DietSelection, avoid: number[], items: AvoidItem[]): { diet: Diet; avoid: number[]; to: string } {
  const remove = new Set<number>()
  const add: number[] = []
  const pungent = idsOf(items, FIVE_PUNGENT_NAMES)
  const eggs = idsOf(items, ['Trứng'])
  const dairy = idsOf(items, ['Sữa'])
  if (dietType === 'VEGAN') {
    if (noFivePungent === true) add.push(...pungent)
    else if (noFivePungent === false) pungent.forEach((id) => remove.add(id))
  } else if (dietType === 'LACTO') {
    dairy.forEach((id) => remove.add(id))
    add.push(...eggs)
  } else if (dietType === 'OVO') {
    eggs.forEach((id) => remove.add(id))
    add.push(...dairy)
  } else {
    eggs.forEach((id) => remove.add(id))
    dairy.forEach((id) => remove.add(id))
  }
  return {
    diet: dietType === 'VEGAN' ? 'VEGAN' : 'NON_VEGAN',
    avoid: [...new Set([...avoid.filter((id) => !remove.has(id)), ...add])],
    to: '/tim-kiem',
  }
}
