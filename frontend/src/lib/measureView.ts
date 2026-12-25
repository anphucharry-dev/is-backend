/** The words around hiding a product and locking a batch, and which step this person takes. No React here. */
import type { MeasureBoardItem, MeasureDetailOut, MeasureTarget } from '../api/types'

export type Action = MeasureBoardItem['action']
export const TABS = [['cho-quyet-dinh', 'pending', 'Chờ quyết định'], ['dang-ap-dung', 'active', 'Đang áp dụng'], ['da-ket-thuc', 'ended', 'Đã kết thúc']] as const

export const SEND_UP = 'Gửi quản trị viên quyết định'
export const SEND_UP_EFFECT = 'Chưa có gì thay đổi với người mua cho đến khi quản trị viên quyết định.'
export const REJECT_EFFECT = 'Sản phẩm giữ nguyên như hiện nay. Không mở lại được đề xuất này, nhưng có thể đề xuất mới.'
export const LIFT_EFFECT = 'Sản phẩm bán lại được nếu cửa hàng đang hoạt động, không tự ẩn sản phẩm và còn lô bán được.'

export const what = (m: Pick<MeasureBoardItem, 'action' | 'batch_code'>) => (m.action === 'HIDE_PRODUCT' ? 'Ẩn cả sản phẩm' : `Khóa lô ${m.batch_code}`)

/** What buyers and the shop notice. */
export function applyEffect(action: Action, batchCode: string | null, open: number): string {
  if (action === 'HIDE_PRODUCT') return `Người mua không còn tìm thấy và không đặt được sản phẩm này. ${open} đơn đang mở không bị hủy. Cửa hàng thấy biện pháp này ở mục Biện pháp. Có thể gỡ sau.`
  return `Lô ${batchCode} không bán được nữa. Sản phẩm vẫn bán nếu còn lô khác. ${open} đơn đã giữ hàng từ lô này không bị hủy. Có thể gỡ sau.`
}

type Batch = MeasureTarget['batches'][number]
/** The button of a new measure: it says whether the step applies at once. */
export function submitLabel(product: MeasureTarget, batch: Batch | null): string {
  if (batch) return batch.lock_now ? 'Khóa lô ngay' : SEND_UP
  return product.hide_now ? 'Ẩn sản phẩm ngay' : SEND_UP
}
/** A measure of this product that has not ended: its photo opens for these readers while the product is not on sale. */
export const measureOf = (p: MeasureTarget) => p.live_measure_id ?? p.batches.find((b) => b.live_measure_id)?.live_measure_id ?? null
/** Why nothing new can be proposed for this product or batch, or null. */
export const hideClosed = (p: MeasureTarget) => (p.live_measure_id ? 'Sản phẩm này đã có đề xuất hoặc biện pháp ẩn chưa kết thúc.' : p.staff_hidden ? 'Sản phẩm này đang bị ẩn.' : null)
export const lockClosed = (b: Batch) => (b.is_locked ? 'đang bị khóa' : b.live_measure_id ? 'đã có đề xuất chờ quyết định' : null)
/** The batch the buyer received, when only one can be meant; with several the person chooses among the marked ones. */
export function caseBatch(p: MeasureTarget): Batch | null {
  const meant = p.batches.filter((b) => b.in_case && !lockClosed(b))
  return meant.length === 1 ? meant[0] : null
}

/** "Áp dụng" by someone without the authority passes the proposal on; the button must not promise more (service.apply). */
export function passesOn(m: Pick<MeasureDetailOut, 'action' | 'case'>, permissions: string[]): boolean {
  if (permissions.includes('MEASURE_ESCALATED')) return false
  return !(m.action === 'LOCK_BATCH' && m.case?.status === 'RESOLVED' && m.case.verification === 'CONFIRMED')
}
