import { describe, expect, it } from 'vitest'
import { approveBlocked, labelReading, NEED_TEXT, scopesProblem } from './reviewView'

it('says what the label shows about an item, never just a dash', () => {
  const of = (label_reading: string, ...label_words: string[]) => labelReading({ label_reading, label_words })
  expect([of('SEEN', 'sữa'), of('MAY_CONTAIN', 'trứng'), of('NOT_SEEN'), of('UNREAD')]).toEqual(
    ['Nhãn có ghi “sữa”', 'Nhãn ghi có thể chứa “trứng”', 'Không thấy trên nhãn', 'Không đọc được nhãn'])
})

describe('approveBlocked', () => {
  it('names each paper with its own state, not just "missing" (QA Q03, Q12)', () => {
    expect(approveBlocked([])).toBeNull()
    expect(approveBlocked([
      { doc_type_id: 1, type_name: 'Giấy đăng ký', state: 'INVALID' },
      { doc_type_id: 3, type_name: 'Giấy ATTP', state: 'UNCHECKED' },
    ])).toBe('Chưa duyệt được: Giấy đăng ký (không hợp lệ); Giấy ATTP (chưa kiểm tra).')
    expect(Object.values(NEED_TEXT).map((t) => t.label)).toEqual(['chưa kiểm tra', 'không hợp lệ', 'hết hạn', 'chưa nộp'])
  })
})

describe('scopesProblem', () => {
  it('needs a choice for every category and at least one granted (QA Q08)', () => {
    expect(scopesProblem([1, 2], { 1: 'GRANTED' })).toContain('Còn 1 nhóm hàng')
    expect(scopesProblem([1, 2], { 1: 'REFUSED', 2: 'REFUSED' })).toContain('ít nhất một')
    expect(scopesProblem([1, 2], { 1: 'GRANTED', 2: 'REFUSED' })).toBeNull()
  })
})
