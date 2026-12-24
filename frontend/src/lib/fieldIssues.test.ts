import { describe, expect, it } from 'vitest'
import type { FieldIssue, FieldNote } from '../api/types'
import { fieldAnchor, notesToSend, submitBlocked, summarise, summaryTitle } from './fieldIssues'

const issue = (field: string, severity: FieldIssue['severity'], waiting = false): FieldIssue => ({ field, label: field, severity, message: `m ${field}`, suggestion: 's', suggested_value: null, waiting })
const note = (field: string, changed: boolean): FieldNote => ({ field, label: field, note: `n ${field}`, changed })

describe('summarise', () => {
  it('counts a field once, under its most urgent heading', () => {
    const s = summarise([issue('origin', 'WARNING'), issue('origin', 'ERROR'), issue('doc:7', 'NEEDED'), issue('price', 'WARNING')], [note('origin', false), note('brand', false)])
    expect(s.fix.map((i) => i.field)).toEqual(['origin', 'brand', 'doc:7'])
    expect(s.look.map((i) => i.field)).toEqual(['price'])
    expect(summaryTitle(s)).toBe('Còn 3 mục cần sửa, 1 mục nên kiểm tra lại')
  })
  it('does not ask the seller to fix what waits for the moderator or could not be read', () => {
    const s = summarise([issue('doc:7', 'NEEDED', true), issue('image:FRONT', 'INFO')], [note('brand', true)])
    expect([s.fix.length, s.look.length, s.waiting.map((i) => i.field)]).toEqual([0, 0, ['doc:7', 'brand']])
    expect(summaryTitle(s)).toBe('Không còn mục nào phải sửa')
  })
  it('puts words for meat and fish before everything else that does not block', () => {
    const s = summarise([issue('ingredients_text', 'SERIOUS'), issue('price', 'WARNING')], [note('ingredients_text', false)])
    expect([s.fix.length, s.serious.length, s.look.length]).toEqual([1, 1, 1])
    expect(summaryTitle(s)).toBe('Có từ chỉ nguyên liệu không chay. Còn 1 mục cần sửa, 1 mục nên kiểm tra lại')
    expect(submitBlocked([issue('ingredients_text', 'SERIOUS')], false)).toBeNull()
  })
  it('lists a changed field as wrong again when it has a new error', () => {
    expect(summarise([issue('brand', 'ERROR')], [note('brand', true)]).fix).toHaveLength(1)
  })
})

describe('submitBlocked', () => {
  it('stops only for errors and unsaved changes', () => {
    expect(submitBlocked([issue('a', 'WARNING'), issue('b', 'NEEDED'), issue('c', 'INFO')], false)).toBeNull()
    expect(submitBlocked([issue('a', 'ERROR')], false)).toContain('1 mục')
    expect(submitBlocked([], true)).toContain('chưa lưu')
  })
})

it('sends only written notes and makes one anchor per field', () => {
  expect(notesToSend({ origin: ' Ghi rõ tỉnh ', brand: '  ' })).toEqual([{ field: 'origin', note: 'Ghi rõ tỉnh' }])
  expect(fieldAnchor('avoid:12')).toBe('f-avoid-12')
})
