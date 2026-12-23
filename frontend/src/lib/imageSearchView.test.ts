import { describe, expect, it } from 'vitest'
import type { CatalogItem, ImageSearchOut } from '../api/types'
import { CAMERA_CONSTRAINTS, viewOf } from './imageSearchView'

const item = (id: number) => ({ product_id: id, product_name: `SP ${id}` }) as unknown as CatalogItem
const result = (matched_by: ImageSearchOut['matched_by'], exact: number[], similar: [number, number][] = []) =>
  ({
    matched_by, message: null, items: exact.map(item), total: exact.length,
    similar: similar.map(([id, similarity]) => ({ item: item(id), similarity })), detected_keywords: [],
  }) as ImageSearchOut

describe('viewOf', () => {
  it('shows the exact product first and the similar ones with their similarity in percent', () => {
    const v = viewOf(result('TEXT', [4], [[9, 0.812], [2, 0.655]]))
    expect(v.exact.map((i) => i.product_id)).toEqual([4])
    expect(v.similar.map((s) => [s.item.product_id, s.percent])).toEqual([[9, 81], [2, 66]])
    expect(v.empty).toBe(false)
  })

  it('never repeats an exact product among the similar ones, keeps at most 8 and clamps a score above 1', () => {
    const many: [number, number][] = [[4, 0.9], ...Array.from({ length: 10 }, (_, i): [number, number] => [10 + i, 1.08 - i / 100])]
    const v = viewOf(result('BARCODE', [4], many))
    expect(v.similar.map((s) => s.item.product_id)).toEqual([10, 11, 12, 13, 14, 15, 16, 17])
    expect(v.similar[0].percent).toBe(100)
  })

  it('similar products alone are a result; nothing at all is empty', () => {
    expect(viewOf(result(null, [], [[3, 0.7]])).empty).toBe(false)
    expect(viewOf(result(null, [])).empty).toBe(true)
    expect(viewOf(undefined)).toEqual({ exact: [], similar: [], empty: true })
  })
})

describe('CAMERA_CONSTRAINTS', () => {
  it('asks for 1280x720 as an ideal, so a smaller camera still opens', () => {
    expect(CAMERA_CONSTRAINTS.video).toMatchObject({ width: { ideal: 1280 }, height: { ideal: 720 } })
  })
})
