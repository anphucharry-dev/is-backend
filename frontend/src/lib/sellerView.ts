/** The words around suspending and restoring a shop. No React here. */
import type { SellerRightsOut } from '../api/types'

type Shop = Pick<SellerRightsOut, 'selling_status' | 'products_on_sale' | 'open_orders' | 'missing_documents'>

/** How each missing paper stands. */
export const PAPER_STATE: Record<SellerRightsOut['missing_documents'][number]['state'], string> = {
  NOT_SUBMITTED: 'chưa nộp',
  UNCHECKED: 'đã nộp, chờ kiểm duyệt viên kiểm tra',
  INVALID: 'không hợp lệ, cửa hàng cần nộp giấy khác',
  EXPIRED: 'đã hết hạn, cửa hàng cần nộp giấy còn hạn',
}

export function suspendEffect(s: Shop): string {
  const products = s.selling_status === 'TEMP_SUSPENDED' ? 'Sản phẩm của cửa hàng hiện đã không hiển thị.' : `${s.products_on_sale} sản phẩm sẽ không còn hiện với người mua.`
  return `${products} ${s.open_orders} đơn đang mở không bị hủy: cửa hàng vẫn phải xử lý tiếp. Có thể khôi phục sau.`
}
export const RESTORE_EFFECT = 'Cửa hàng bán lại được ngay. Sản phẩm đang bán trước đây sẽ hiện lại, trừ sản phẩm bị ẩn vì lý do khác.'

/** Why "Khôi phục cửa hàng" is closed, or null. */
export const restoreClosed = (s: Shop): string | null =>
  s.missing_documents.length ? 'Chưa khôi phục được: cửa hàng còn thiếu giấy tờ bắt buộc.' : null
