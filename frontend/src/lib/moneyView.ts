/** The words around refunds and around payments that need a check. No React here. */
import type { PaymentBoardItem, RefundBoardItem } from '../api/types'
import { vnd } from './format'
import { pick, refundState } from './labels'

export const REFUND_TABS = [['can-quyet-dinh', 'todo', 'Cần quyết định'], ['dang-chuyen', 'moving', 'Đang chuyển'], ['xong', 'done', 'Xong'], ['loi', 'failed', 'Lỗi']] as const
/** The tab that holds a refund with this status. */
export const refundTab = (status: string | null): string =>
  status === 'APPROVED' ? 'dang-chuyen' : status === 'COMPLETED' || status === 'REJECTED' ? 'xong' : status === 'FAILED' ? 'loi' : 'can-quyet-dinh'

export const SOURCE: Record<RefundBoardItem['source'], string> = {
  COMPLAINT: 'Theo khiếu nại',
  BUYER_CANCELLED: 'Người mua hủy đơn đã trả tiền',
  SHOP_REFUSED: 'Cửa hàng từ chối đơn đã trả tiền',
  DELIVERY_FAILED: 'Giao hàng không thành công',
  PICKUP_MISSED: 'Người mua không đến nhận hàng',
  LATE_PAYMENT: 'Tiền về sau khi đơn đã hủy',
  OTHER: 'Lý do khác',
}
export const payoutResult = pick({ PENDING: 'đang chờ cổng trả lời', SUCCESS: 'đã chuyển', FAILED: 'không chuyển được', NEEDS_CHECK: 'đang chờ đối soát' })

export type RefundAction = 'approve' | 'reject' | 'retry'
export const refundButton = (action: RefundAction, escalates: boolean) =>
  action === 'approve' ? (escalates ? 'Chuyển quản trị viên' : 'Duyệt hoàn tiền') : action === 'reject' ? 'Từ chối' : 'Chuyển tiền lại'
export function refundEffect(action: RefundAction, escalates: boolean, amount: number): string {
  if (action === 'reject') return 'Người mua không nhận được khoản này. Không mở lại được.'
  if (action === 'retry') return `Gửi lại lệnh chuyển ${vnd(amount)}.`
  return escalates ? 'Khoản này vượt hạn mức của bạn. Quản trị viên sẽ quyết định; bạn không quyết định được nữa.' : `Hoàn ${vnd(amount)} cho người mua. Sau khi duyệt không rút lại được.`
}
/** What happened, from the refund as it is after the step: an approved payout may still fail to leave. */
export const refundDone = (status: unknown) =>
  status === 'ESCALATED' ? 'Đã chuyển quản trị viên quyết định.' : status === 'REJECTED' ? 'Đã từ chối khoản hoàn.'
    : status === 'FAILED' ? 'Đã duyệt nhưng chưa gửi được lệnh chuyển tiền. Khoản này nằm ở mục Lỗi để chuyển lại.' : 'Đã gửi lệnh chuyển tiền.'

// --- payments that need a check ---
type Item = PaymentBoardItem

/** The system does not know whether the gateway's answer was "paid", so no sentence says so. */
export function causeText(p: Item, cause: Item['causes'][number]): string {
  switch (cause) {
    case 'AMOUNT_DIFFERS': return `Cổng trả lời với số tiền ${vnd(p.reported_amount ?? 0)}, khác ${vnd(p.amount)} của ${p.txn_type === 'CHARGE' ? 'đơn. Hãy kiểm tra ở cổng xem tiền đã về chưa.' : 'khoản hoàn. Hãy kiểm tra ở cổng xem tiền đã chuyển chưa.'}`
    case 'SECOND_ANSWER': return 'Cổng trả lời thêm một lần nữa cho cùng giao dịch này. Hãy kiểm tra ở cổng xem câu trả lời nào đúng.'
    case 'REFERENCE_REUSED': return 'Mã giao dịch của cổng đã dùng cho một giao dịch khác. Hãy tra lại ở cổng.'
    case 'ALREADY_PAID': return 'Đơn đã có một khoản thanh toán thành công khác. Có thể người mua đã trả tiền hai lần.'
    case 'UNEXPECTED_ANSWER': return 'Cổng trả lời cho một lần chuyển tiền mà hệ thống không còn chờ.'
    default: return 'Câu trả lời của cổng không khớp với giao dịch. Hãy tra lại ở cổng.'
  }
}

/** The refund is not waiting for this money any more, or it was sent more than once: money may leave a second time. */
export const mayPayTwice = (p: Item): boolean => p.txn_type === 'REFUND' && (p.refund_status !== 'APPROVED' || p.other_payouts > 0)
export const PAY_TWICE = 'Kiểm tra kỹ để không chuyển tiền hai lần.'

const unchanged = (p: Item) => `Chỉ ghi kết quả của giao dịch này. Khoản hoàn giữ nguyên: ${refundState(p.refund_status ?? '').toLowerCase()}.`

export function confirmEffect(p: Item): string {
  const { outcome, orders_kept: kept, orders_cancelled: cancelled, refunds_opened: refunds } = p.if_confirmed
  const paid = `Ghi nhận đã trả đủ ${vnd(p.amount)}.`
  const opened = refunds > 0 ? `Mở ${refunds} khoản hoàn tiền để quyết định.` : 'Không mở thêm khoản hoàn tiền nào.'
  switch (outcome) {
    case 'ORDER_PAID': return `${paid} ${kept} đơn của cửa hàng được xử lý tiếp.`
    case 'LATE': return `Cổng trả lời sau hạn thanh toán 30 phút. ${paid} ${cancelled > 0 ? `Hủy ${cancelled} đơn đang mở. ` : ''}${opened}`
    case 'ALREADY_CLOSED': return `${paid} Các đơn đã đóng từ trước. ${opened}`
    case 'MIXED': return `${paid} ${kept} đơn được xử lý tiếp, các đơn khác đã đóng từ trước. ${opened}`
    case 'BLOCKED_ALREADY_PAID': return 'Không xác nhận được: đơn đã có một khoản thanh toán thành công khác.'
    case 'REFUND_COMPLETED': return `Ghi nhận đã chuyển đủ ${vnd(p.amount)} cho người mua. Khoản hoàn này xong.`
    case 'REFUND_UNCHANGED': return unchanged(p)
  }
}

export function failEffect(p: Item): string {
  switch (p.if_failed.outcome) {
    case 'CAN_PAY_AGAIN': return 'Người mua trả tiền lại được trong hạn 30 phút kể từ lúc đặt.'
    case 'UNPAID_WILL_CANCEL': return 'Đã quá hạn 30 phút nên người mua không trả tiền lại được. Đơn cửa hàng chưa nhận sẽ tự hủy sau vài phút và hàng được trả về kho.'
    case 'NOTHING_LEFT': return 'Không ghi nhận tiền. Không có đơn nào bị hủy thêm.'
    case 'OTHER_CHARGE_OPEN': return 'Người mua còn một lần thanh toán khác đang chờ kết quả.'
    case 'STAYS_PAID': return 'Đơn vẫn là đã thanh toán nhờ khoản kia. Nếu tiền đã về hai lần, hãy trả lại khoản thừa ở cổng thanh toán.'
    case 'BECOMES_UNPAID': return 'Đơn đang là đã thanh toán sẽ thành chưa thanh toán. Khi quá hạn 30 phút và không còn giao dịch nào chờ đối soát, đơn cửa hàng chưa nhận sẽ tự hủy; đơn đã nhận hoặc đang giao không tự dừng.'
    case 'REFUND_FAILED': return 'Khoản hoàn chuyển sang mục Lỗi và có thể chuyển tiền lại.'
    case 'REFUND_UNCHANGED': return unchanged(p)
  }
}
