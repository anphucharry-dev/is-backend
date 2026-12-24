import { describe, expect, it } from 'vitest'
import type { SellerDocumentOut } from '../api/types'
import { isResubmission, reusablePapers, versionStep } from './versionView'

describe('versionStep', () => {
  it('offers one click to a new draft, never an edit the server refuses (QA Q23)', () => {
    expect(versionStep('NEED_MORE')).toMatchObject({ editable: false, next: 'open', button: 'Sửa và nộp lại' })
    expect(versionStep('NEED_MORE').note).toContain('bổ sung')
    expect(versionStep('DRAFT')).toMatchObject({ editable: true, next: null })
    expect(versionStep('PENDING')).toMatchObject({ editable: false, next: 'withdraw', button: 'Rút lại để sửa' })
    expect(versionStep('REJECTED')).toMatchObject({ next: 'open', button: 'Sửa và nộp lại' })
    expect(versionStep('APPROVED')).toMatchObject({ next: 'open', button: 'Tạo phiên bản mới' })
  })
})

describe('isResubmission', () => {
  it('is a draft on top of a version that was not approved', () => {
    const v = (...s: string[]) => s.map((review_status, i) => ({ version_no: s.length - i, review_status }))
    for (const before of ['SUPERSEDED', 'NEED_MORE', 'REJECTED']) expect(isResubmission(v('DRAFT', before, 'APPROVED'))).toBe(true)
    for (const s of [v('DRAFT'), v('DRAFT', 'APPROVED', 'SUPERSEDED'), v('PENDING', 'SUPERSEDED')]) expect(isResubmission(s)).toBe(false)
  })
})

describe('reusablePapers', () => {
  it('leaves out papers that were refused, expired, attached or belong to the registration', () => {
    const paper = (document_id: number, over: object = {}) => ({ document_id, doc_type_id: 6, application_id: null, check_status: 'VALID', expiry_date: '2027-12-31', ...over }) as SellerDocumentOut
    const mine = [paper(1), paper(2, { check_status: 'INVALID' }), paper(3, { expiry_date: '2026-05-20' }), paper(4), paper(5, { application_id: 9 }), paper(6, { doc_type_id: 1 }), paper(7, { check_status: 'UNCHECKED', expiry_date: null })]
    expect(reusablePapers(mine, [4], new Set([6]), '2026-12-24').map((d) => d.document_id)).toEqual([1, 7])
  })
})
