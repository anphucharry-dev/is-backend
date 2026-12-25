import { describe, expect, it } from 'vitest'
import type { PaymentBoardItem } from '../api/types'
import { causeText, confirmEffect, failEffect, mayPayTwice, refundDone, refundEffect, refundTab } from './moneyView'

const charge: PaymentBoardItem = {
  txn_id: 1, txn_type: 'CHARGE', order_id: 2, refund_id: null, refund_status: null, shop_names: ['Chay An'], amount: 160000, reported_amount: 159000, causes: ['AMOUNT_DIFFERS'],
  requested_at: '2026-12-01T10:00:00+07:00', confirmed_at: null, is_simulated: true,
  if_confirmed: { outcome: 'ORDER_PAID', orders_kept: 2, orders_cancelled: 0, refunds_opened: 0 }, if_failed: { outcome: 'CAN_PAY_AGAIN' }, other_payouts: 0, request_ref: 'r1', gateway_ref: null,
}
const payout = (refund_status: string, causes: PaymentBoardItem['causes']): PaymentBoardItem =>
  ({ ...charge, txn_type: 'REFUND', refund_id: 3, refund_status, causes, if_confirmed: { ...charge.if_confirmed, outcome: 'REFUND_UNCHANGED' }, if_failed: { outcome: 'REFUND_UNCHANGED' } })

describe('refunds in words', () => {
  it('finds the tab of a status', () => {
    expect(['UNDER_REVIEW', 'ESCALATED', 'APPROVED', 'COMPLETED', 'REJECTED', 'FAILED', null].map(refundTab)).toEqual(['can-quyet-dinh', 'can-quyet-dinh', 'dang-chuyen', 'xong', 'xong', 'loi', 'can-quyet-dinh'])
  })
  it('does not promise the money when the step only passes the refund on', () => {
    expect(refundEffect('approve', false, 20000)).toBe('Hoàn 20.000đ cho người mua. Sau khi duyệt không rút lại được.')
    expect(refundEffect('approve', true, 20000)).toContain('Quản trị viên sẽ quyết định')
    expect(refundDone('FAILED')).toContain('chưa gửi được')
  })
})

describe('a payment that needs a check', () => {
  it('never says that the gateway got the money', () => {
    expect(causeText(charge, 'AMOUNT_DIFFERS')).toBe('Cổng trả lời với số tiền 159.000đ, khác 160.000đ của đơn. Hãy kiểm tra ở cổng xem tiền đã về chưa.')
  })
  it('announces what follows', () => {
    expect(confirmEffect(charge)).toBe('Ghi nhận đã trả đủ 160.000đ. 2 đơn của cửa hàng được xử lý tiếp.')
    const late = { ...charge, if_confirmed: { outcome: 'LATE' as const, orders_kept: 0, orders_cancelled: 2, refunds_opened: 2 }, if_failed: { outcome: 'UNPAID_WILL_CANCEL' as const } }
    expect(confirmEffect(late)).toContain('Hủy 2 đơn đang mở. Mở 2 khoản hoàn tiền')
    expect(failEffect(late)).toContain('tự hủy')
    const closed = { ...late, if_confirmed: { ...late.if_confirmed, orders_cancelled: 0 }, if_failed: { outcome: 'NOTHING_LEFT' as const } }
    expect(confirmEffect(closed)).not.toContain('Hủy')
    expect(failEffect(closed)).toBe('Không ghi nhận tiền. Không có đơn nào bị hủy thêm.')
  })
  it('warns when money may leave twice', () => {
    expect([charge, payout('APPROVED', ['AMOUNT_DIFFERS']), payout('APPROVED', ['AMOUNT_DIFFERS', 'SECOND_ANSWER'])].map(mayPayTwice)).toEqual([false, false, false])
    expect([payout('FAILED', ['UNEXPECTED_ANSWER']), { ...payout('APPROVED', ['UNEXPECTED_ANSWER']), other_payouts: 1 }, payout('COMPLETED', ['SECOND_ANSWER'])].map(mayPayTwice)).toEqual([true, true, true])
  })
})
