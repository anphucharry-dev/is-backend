import { describe, expect, it } from 'vitest'
import { PAY_CLOSED, payState } from './payView'

const now = Date.parse('2026-12-23T10:00:00+07:00')
const order = (over: object) => ({ payment_method: 'ONLINE', payment_status: 'UNPAID', pay_before: '2026-12-23T10:20:00+07:00', shop_orders: [{ status: 'PLACED' }], ...over }) as Parameters<typeof payState>[0]

describe('payState', () => {
  it('lets the buyer pay only an open order inside its 30 minutes (QA Q09)', () => {
    expect(payState(order({}), now)).toBe('PAYABLE')
    expect(payState(order({ shop_orders: [{ status: 'CANCELLED' }, { status: 'REJECTED' }] }), now)).toBe('CANCELLED')
    expect(payState(order({ shop_orders: [{ status: 'CANCELLED' }, { status: 'PLACED' }] }), now)).toBe('PAYABLE')
    expect(payState(order({ pay_before: '2026-12-23T09:59:00+07:00' }), now)).toBe('EXPIRED')
  })
  it('says so when nothing is left to pay', () => {
    expect(payState(order({ payment_status: 'PAID' }), now)).toBe('PAID')
    expect(payState(order({ payment_status: 'NEEDS_CHECK' }), now)).toBe('CHECKING')
    expect(payState(order({ payment_method: 'COD' }), now)).toBe('COD')
    expect(PAY_CLOSED.EXPIRED.title).toContain('quá hạn')
  })
})
