import { describe, expect, it } from 'vitest'
import type { LabelScanOut } from '../api/types'
import { blankVersion } from '../seller/VersionForm'
import { applyScan, takeScanned } from './labelScan'

const scan: LabelScanOut = {
  fields: { product_name: { value: 'Bún gạo lứt', confidence: 0.9 }, brand: { value: 'Mộc Lan', confidence: 0.8 }, diet_type: { value: 'VEGAN', confidence: 0.9 } },
  unread: ['origin', 'warnings_text'],
  avoid_items: [
    { avoid_item_id: 1, item_name: 'Trứng', status: 'ABSENT', evidence: ['trứng'] },
    { avoid_item_id: 2, item_name: 'Sữa', status: 'UNKNOWN', evidence: [] },
    { avoid_item_id: 10, item_name: 'Gluten', status: 'PRESENT', evidence: ['lúa mì'] },
  ],
  engine_used: 'tesseract', notes: [],
}

describe('applyScan', () => {
  it('fills an empty form, marks the filled fields and names what was not read', () => {
    const r = applyScan(blankVersion, new Set(), scan)
    expect(r.values).toMatchObject({ product_name: 'Bún gạo lứt', brand: 'Mộc Lan', diet_type: 'VEGAN' })
    expect(r.values.avoid_statuses).toEqual([{ avoid_item_id: 1, status: 'ABSENT' }, { avoid_item_id: 10, status: 'PRESENT' }])
    expect(r.suggested).toEqual(['product_name', 'brand', 'diet_type', 'avoid-1', 'avoid-10'])
    expect(r.unread).toEqual(['Xuất xứ', 'Cảnh báo'])
    expect(r.conflicts).toEqual([])
  })

  it('never overwrites what the seller entered: it asks', () => {
    const typed = { ...blankVersion, product_name: 'Bún của tôi', brand: 'mộc  lan', origin: 'Việt Nam', avoid_statuses: [{ avoid_item_id: 1, status: 'PRESENT' }] }
    const r = applyScan(typed, new Set(['product_name', 'diet_type']), scan)
    expect(r.values.product_name).toBe('Bún của tôi')
    expect(r.values.diet_type).toBe('VEGETARIAN')
    expect(r.conflicts.map((c) => c.key)).toEqual(['product_name', 'diet_type', 'avoid-1'])
    expect(r.unread).toEqual(['Cảnh báo'])
    const after = r.conflicts.reduce(takeScanned, r.values)
    expect(after).toMatchObject({ product_name: 'Bún gạo lứt', diet_type: 'VEGAN' })
    expect(after.avoid_statuses).toContainEqual({ avoid_item_id: 1, status: 'ABSENT' })
  })

  it('leaves the original values untouched', () => {
    applyScan(blankVersion, new Set(), scan)
    expect(blankVersion.product_name).toBe('')
    expect(blankVersion.avoid_statuses).toEqual([])
  })
})
