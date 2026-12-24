import type { OrderOut } from '../api/types'

/** What the payment page may show: a charge can be opened, or why nothing can be paid any more. */
export type PayState = 'PAYABLE' | 'PAID' | 'COD' | 'CHECKING' | 'CANCELLED' | 'EXPIRED'

export function payState(o: Pick<OrderOut, 'payment_method' | 'payment_status' | 'pay_before'> & { shop_orders: { status: string }[] }, now: number): PayState {
  if (o.payment_method !== 'ONLINE') return 'COD'
  if (o.payment_status === 'PAID') return 'PAID'
  if (o.payment_status === 'NEEDS_CHECK') return 'CHECKING'
  if (o.shop_orders.length > 0 && o.shop_orders.every((s) => ['CANCELLED', 'REJECTED'].includes(s.status))) return 'CANCELLED'
  if (o.pay_before && Date.parse(o.pay_before) <= now) return 'EXPIRED'
  return 'PAYABLE'
}

export const PAY_CLOSED: Record<Exclude<PayState, 'PAYABLE'>, { title: string; text?: string }> = {
  COD: { title: 'Đơn này thanh toán khi nhận hàng' },
  PAID: { title: 'Đơn này đã thanh toán' },
  CHECKING: { title: 'Thanh toán đang được đối soát', text: 'Bạn không cần trả lại lần nữa. Nhân viên sẽ xác nhận kết quả.' },
  CANCELLED: { title: 'Đơn này đã hủy, không cần thanh toán' },
  EXPIRED: { title: 'Đã quá hạn thanh toán', text: 'Đơn chưa trả tiền trong 30 phút sẽ tự hủy. Hãy đặt lại nếu bạn vẫn muốn mua.' },
}
