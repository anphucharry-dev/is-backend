import { describe, expect, it } from 'vitest'
import { buyerNext, canClaim, proposeClosed, refundStep, sellerNext, staffActions } from './complaintView'

const viewer = { staff_id: 7, can_handle: true, can_decide_refund: true, refund_limit: 500000, can_settle_payout: false }
const base = { status: 'OPEN', assigned_to: 7, assigned_name: 'Mai', assigned_active: true as boolean | null, seller_explanation: null as string | null, viewer, refund_available: 50000, collected: 50000 }

describe('staffActions', () => {
  it('opens every step of an open case, and not the second question to the shop', () => {
    expect(staffActions(base).open).toEqual(['resolve-yes', 'resolve-no', 'request-evidence', 'ask-seller', 'close'])
    expect(staffActions({ ...base, status: 'ESCALATED' }).open).toEqual(['resolve-yes', 'resolve-no', 'close'])
    const answered = staffActions({ ...base, seller_explanation: 'x' })
    expect(answered.open).not.toContain('ask-seller')
    expect(answered.why).toContain('một lần')
  })
  it('says why nothing is open', () => {
    expect(staffActions({ ...base, assigned_to: null })).toEqual({ open: [], why: 'Nhận vụ này trước khi xử lý.' })
    expect(staffActions({ ...base, assigned_to: 9 }).why).toContain('Mai')
    expect(staffActions({ ...base, status: 'RESOLVED' }).open).toEqual([])
    expect(staffActions({ ...base, viewer: { ...viewer, can_handle: false } }).why).toContain('hoàn tiền')
  })
  it('lets a colleague take over a case only when the account of its assignee is inactive', () => {
    const left = { ...base, assigned_to: 9, assigned_active: false }
    expect([canClaim(left), canClaim({ ...left, assigned_active: true }), canClaim({ ...left, status: 'RESOLVED' }), canClaim({ ...left, viewer: { ...viewer, can_handle: false } })]).toEqual([true, false, false, false])
    expect(staffActions(left)).toEqual({ open: [], why: 'Tài khoản của Mai đã ngừng hoạt động. Bạn có thể nhận thay vụ này.' })
  })
  it('offers only to go on or to close while waiting', () => {
    for (const status of ['NEED_EVIDENCE', 'AWAITING_SELLER']) expect(staffActions({ ...base, status }).open).toEqual(['resume', 'close'])
    expect(staffActions({ ...base, status: 'ESCALATED' }).open).toEqual(['resolve-yes', 'resolve-no', 'close'])
  })
})

describe('refunds', () => {
  it('can be proposed by the assignee while money is left', () => {
    expect(proposeClosed(base)).toBeNull()
    expect(proposeClosed({ ...base, status: 'RESOLVED' })).toBeNull()
    expect(proposeClosed({ ...base, refund_available: 0 })).toContain('hết')
    expect(proposeClosed({ ...base, refund_available: 0, collected: 0 })).toContain('chưa thu')
    for (const over of [{ status: 'CLOSED' }, { status: 'NEED_EVIDENCE' }, { assigned_to: 9 }, { assigned_to: null }]) expect(proposeClosed({ ...base, ...over })).toBeTruthy()
  })
  it('goes to the administrator above the limit', () => {
    expect(refundStep({ status: 'UNDER_REVIEW', amount: 500000 }, viewer)).toEqual({ can: ['approve', 'reject'], escalates: false, why: null })
    expect(refundStep({ status: 'UNDER_REVIEW', amount: 500001 }, viewer).escalates).toBe(true)
    expect(refundStep({ status: 'ESCALATED', amount: 1 }, viewer).can).toEqual([])
    expect(refundStep({ status: 'ESCALATED', amount: 900000 }, { ...viewer, refund_limit: null }).can).toEqual(['approve', 'reject'])
    expect(refundStep({ status: 'FAILED', amount: 1 }, viewer).can).toEqual(['retry'])
    expect(refundStep({ status: 'COMPLETED', amount: 1 }, viewer)).toEqual({ can: [], escalates: false, why: null })
  })
})

describe('next step', () => {
  const c = { status: 'OPEN', verification: 'UNVERIFIED', refunds: [], can_answer: true }
  it('is said for every status', () => {
    for (const status of ['OPEN', 'NEED_EVIDENCE', 'AWAITING_SELLER', 'ESCALATED', 'RESOLVED', 'CLOSED']) {
      expect(sellerNext({ ...c, status })).toBeTruthy()
      expect(buyerNext({ ...c, status })).toBeTruthy()
    }
    expect(sellerNext({ ...c, can_answer: false })).toBe('Chờ kiểm duyệt viên xử lý.')
  })
  it('tells each side about the money in its own words', () => {
    const done = { ...c, status: 'RESOLVED', verification: 'CONFIRMED', refunds: [{ status: 'COMPLETED', amount: 1 }] }
    expect(buyerNext(done)).toBe('Khiếu nại đúng. Tiền đã được hoàn cho bạn.')
    expect(sellerNext(done)).toBe('Khiếu nại đúng. Tiền đã được hoàn cho người mua.')
  })
})
