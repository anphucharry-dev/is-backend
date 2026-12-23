import { describe, expect, it } from 'vitest'
import type { CatalogItem, ImageSearchOut } from '../api/types'
import { CAMERA_CONSTRAINTS, candidatesOf } from './imageSearchView'

const item = (id: number) => ({ product_id: id, product_name: `SP ${id}` }) as unknown as CatalogItem
const result = (matched_by: ImageSearchOut['matched_by'], ids: number[], scores: number[] = []) =>
  ({ matched_by, message: null, items: ids.map(item), total: ids.length, scores, detected_keywords: [] }) as ImageSearchOut

describe('candidatesOf', () => {
  it('keeps the three closest visual candidates with their similarity in percent', () => {
    const c = candidatesOf(result('VISUAL', [4, 9, 2, 7], [0.812, 0.655, 0.51, 0.5]))
    expect(c.map((x) => [x.item.product_id, x.percent])).toEqual([[4, 81], [9, 66], [2, 51]])
  })

  it('is empty for exact matches and for no result', () => {
    expect(candidatesOf(result('BARCODE', [4]))).toEqual([])
    expect(candidatesOf(result('TEXT', [4, 5]))).toEqual([])
    expect(candidatesOf(result(null, []))).toEqual([])
    expect(candidatesOf(undefined)).toEqual([])
  })

  it('shows no percent when the backend sent no score, and clamps a score above 1', () => {
    expect(candidatesOf(result('VISUAL', [4, 5], [1.08])).map((x) => x.percent)).toEqual([100, null])
  })
})

describe('CAMERA_CONSTRAINTS', () => {
  it('asks for 1280x720 as an ideal, so a smaller camera still opens', () => {
    expect(CAMERA_CONSTRAINTS.video).toMatchObject({ width: { ideal: 1280 }, height: { ideal: 720 } })
  })
})
