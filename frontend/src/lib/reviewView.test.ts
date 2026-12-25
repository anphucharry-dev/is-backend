import { describe, expect, it } from 'vitest'
import cases from './decisionSentences.fixture.json'
import { applicationBlocked, approveBlocked, asked, decisionProblem, decisionSentence, labelReading, NEED_TEXT, papersOf } from './reviewView'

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

it('closes approval for a tax code that another approved shop has, together with the papers', () => {
  const owner = { seller_id: 4, shop_name: 'Chay An' }
  expect(applicationBlocked({ document_needs: [], tax_code_owner: null })).toBeNull()
  expect(applicationBlocked({ document_needs: [{ doc_type_id: 1, type_name: 'Giấy ATTP', state: 'EXPIRED' }], tax_code_owner: owner }))
    .toBe('Chưa duyệt được: mã số thuế đã thuộc về cửa hàng Chay An. Giấy tờ: Giấy ATTP (hết hạn).')
})

it('puts the papers of this round first and never hides one that blocks the approval or was not checked', () => {
  const paper = (document_id: number, application_id: number, doc_type_id: number, check_status = 'VALID') => ({ document_id, application_id, doc_type_id, check_status })
  const all = [paper(1, 1, 1), paper(2, 1, 2, 'INVALID'), paper(3, 1, 3, 'INVALID'), paper(4, 1, 3, 'UNCHECKED'), paper(5, 2, 3, 'INVALID'), paper(6, 1, 9, 'UNCHECKED')]
  const { shown, older } = papersOf(all, 2, [{ doc_type_id: 2 }, { doc_type_id: 3 }])
  expect([shown.map((d) => d.document_id), older.map((d) => d.document_id)]).toEqual([[5, 2, 4, 6], [1, 3]])
})

describe('the decision per category', () => {
  const cats = [{ category_id: 1, category_name: 'Đồ uống' }, { category_id: 2, category_name: 'Đồ hộp' }]
  const yes = { status: 'GRANTED' as const, reason: '' }
  const no = (reason: string) => ({ status: 'REFUSED' as const, reason })
  it('asks about new categories only', () => {
    const scopes = cats.map((c) => ({ ...c, scope_status: 'REQUESTED', reason: null }))
    expect(asked({ scopes, held_categories: [cats[0]] }).map((c) => c.category_id)).toEqual([2])
  })
  it('needs a choice for every category, one grant and a reason for each refusal; the note is optional', () => {
    expect(decisionProblem('APPROVE', cats, { 1: yes }, false, '')).toContain('Còn 1 nhóm hàng')
    expect(decisionProblem('APPROVE', cats, { 1: no('Thiếu giấy'), 2: no('Thiếu giấy') }, false, '')).toContain('ít nhất một')
    expect(decisionProblem('APPROVE', cats, { 1: yes, 2: no('  ') }, false, '')).toContain('Đồ hộp')
    expect(decisionProblem('APPROVE', cats, { 1: yes, 2: no('Thiếu giấy') }, false, '')).toBeNull()
    expect(decisionProblem('APPROVE', cats, { 1: yes, 2: yes }, false, 'ab')).toContain('Ghi chú')
    expect(decisionProblem('APPROVE', [], {}, true, '')).toBeNull()  // papers renewed, nothing new asked
  })
  it('needs the note without an approval only when no category has a reason', () => {
    expect(decisionProblem('REJECT', cats, {}, false, '')).toContain('Nhập ghi chú')
    expect(decisionProblem('REQUEST_MORE', cats, { 1: yes, 2: no('Thiếu giấy') }, false, '')).toBeNull()
    expect(decisionProblem('REQUEST_MORE', cats, { 2: no('') }, false, 'Ghi chú chung')).toContain('Đồ hộp')
  })
  it('says the result with the same words as the server', () => {
    for (const c of cases) expect(decisionSentence(c.decision as 'APPROVE', c.granted, c.refused, c.kept)).toBe(c.text)
    expect(decisionSentence('APPROVE', Array(6).fill('x'.repeat(100)), [], [])).toBe('Duyệt hồ sơ: cấp 6 nhóm hàng.')
  })
})
