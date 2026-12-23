import { describe, expect, it } from 'vitest'
import type { SellerDocumentOut } from '../api/types'
import { reusablePapers, versionStep } from './versionView'

describe('versionStep', () => {
  it('offers a new version, not an edit the server refuses, when more is asked (QA Q23)', () => {
    expect(versionStep('NEED_MORE')).toMatchObject({ editable: false, canOpenNew: true })
    expect(versionStep('NEED_MORE').note).toContain('bổ sung')
    expect(versionStep('DRAFT')).toMatchObject({ editable: true, canOpenNew: false })
    expect(versionStep('PENDING')).toMatchObject({ editable: false, canOpenNew: false })
    expect(versionStep('APPROVED').canOpenNew && versionStep('REJECTED').canOpenNew).toBe(true)
  })
})

describe('reusablePapers', () => {
  it('leaves out papers that were refused, expired, attached or belong to the registration', () => {
    const paper = (document_id: number, over: object = {}) => ({ document_id, doc_type_id: 6, application_id: null, check_status: 'VALID', expiry_date: '2027-12-31', ...over }) as SellerDocumentOut
    const mine = [paper(1), paper(2, { check_status: 'INVALID' }), paper(3, { expiry_date: '2026-05-20' }), paper(4), paper(5, { application_id: 9 }), paper(6, { doc_type_id: 1 }), paper(7, { check_status: 'UNCHECKED', expiry_date: null })]
    expect(reusablePapers(mine, [4], new Set([6]), '2026-12-24').map((d) => d.document_id)).toEqual([1, 7])
  })
})
