/** One line of the log as a sentence: who did what to which thing. No React here. */
import type { AuditRow } from '../api/types'
import { vnd } from './format'
import { decisionType, milestone, roleName, shopStatus } from './labels'
import { permissionWords } from './permissionView'

/** What a thing is called; also the choices of the filter, in this order. */
export const KIND: Record<string, string> = {
  SELLER_APPLICATION: 'Hồ sơ người bán',
  SELLER: 'Cửa hàng',
  DOCUMENT: 'Giấy tờ đã nộp',
  PRODUCT: 'Sản phẩm',
  PRODUCT_VERSION: 'Phiên bản sản phẩm',
  BATCH: 'Lô hàng',
  PRODUCT_REVIEW: 'Đánh giá sản phẩm',
  ORDER: 'Đơn hàng',
  SHOP_ORDER: 'Đơn của cửa hàng',
  SHIPMENT: 'Vận đơn',
  PAYMENT_TXN: 'Giao dịch thanh toán',
  REFUND: 'Khoản hoàn tiền',
  COMPLAINT: 'Khiếu nại',
  COMPLAINT_EVIDENCE: 'Bằng chứng khiếu nại',
  MEASURE: 'Biện pháp với sản phẩm vi phạm',
  STAFF: 'Tài khoản nhân viên',
  STAFF_ROLE: 'Vai trò của nhân viên',
  ROLE_PERMISSION: 'Quyền của vai trò',
  DOCUMENT_TYPE: 'Loại giấy tờ',
  REQUIRED_DOCUMENT: 'Giấy tờ theo nhóm hàng',
  AVOID_ITEM: 'Nguyên liệu cần tránh',
  BUYER: 'Tài khoản người mua',
  ADDRESS: 'Địa chỉ giao hàng',
  BLOG_POST: 'Bài viết',
}
/** Who can be chosen besides a member of staff: slug in the address → actor_type. */
export const OTHERS = { 'he-thong': ['SYSTEM', 'Hệ thống'], 'nguoi-mua': ['BUYER', 'Mọi người mua'], 'cua-hang': ['SELLER', 'Mọi cửa hàng'], 'van-chuyen': ['PARTNER', 'Đối tác giao hàng'] } as const

type Row = Pick<AuditRow, 'actor_type' | 'actor_name' | 'entity_name' | 'subject' | 'action' | 'old_value' | 'new_value'>
type Values = Record<string, unknown>
const NO_VALUES: Values = {}
/** The stored values as an object; anything else (plain words, a list, nothing) gives an empty one. */
export function valuesOf(stored: string | null): Values {
  try {
    const v: unknown = JSON.parse(stored ?? 'null')
    return v && typeof v === 'object' && !Array.isArray(v) ? (v as Values) : NO_VALUES
  } catch {
    return NO_VALUES
  }
}

export const actorOf = (r: Pick<Row, 'actor_type' | 'actor_name'>): string => {
  if (r.actor_type === 'SELLER') return r.actor_name ? `Cửa hàng ${r.actor_name}` : 'Một cửa hàng'
  if (r.actor_type === 'SYSTEM') return 'Hệ thống'
  if (r.actor_type === 'PARTNER') return 'Đối tác giao hàng'
  return r.actor_name ?? (r.actor_type === 'BUYER' ? 'Một người mua' : 'Một nhân viên')
}

/** The thing with its name, e.g. "sản phẩm Nước tương"; without a name only what it is. */
const NOUN: Record<string, string> = {
  SELLER_APPLICATION: 'hồ sơ của', SELLER: 'cửa hàng', PRODUCT: 'sản phẩm', PRODUCT_VERSION: 'phiên bản sản phẩm', BATCH: 'lô hàng của', DOCUMENT: 'giấy tờ', DOCUMENT_TYPE: 'loại giấy tờ',
  REQUIRED_DOCUMENT: 'giấy tờ', AVOID_ITEM: 'nguyên liệu', COMPLAINT: 'khiếu nại', COMPLAINT_EVIDENCE: 'bằng chứng của khiếu nại', ORDER: 'đơn hàng', SHOP_ORDER: '', SHIPMENT: 'vận đơn của',
  REFUND: 'khoản hoàn tiền của', PAYMENT_TXN: 'giao dịch thanh toán của', MEASURE: 'biện pháp với', STAFF: 'tài khoản của', STAFF_ROLE: 'vai trò của', ROLE_PERMISSION: 'quyền của vai trò',
  BUYER: 'tài khoản của', BLOG_POST: 'bài viết', PRODUCT_REVIEW: 'đánh giá sản phẩm',
}
export function thingOf(r: Pick<Row, 'entity_name' | 'subject'>): string {
  const what = (KIND[r.entity_name] ?? 'một mục').toLowerCase()
  if (!r.subject || !(r.entity_name in NOUN)) return what
  return `${NOUN[r.entity_name]} ${r.entity_name === 'ROLE_PERMISSION' ? roleName(r.subject) : r.subject}`.trim()
}

type Say = string | ((thing: string, now: Values, before: Values, name: string) => string)
const text = (v: unknown) => (typeof v === 'string' ? v : '')
const measured = (v: Values, name: string) => (v.action === 'LOCK_BATCH' ? `khóa ${name}` : `ẩn sản phẩm ${name}`)
const right = (v: Values) => `quyền “${permissionWords(text(v.permission))}”`
const limit = (v: Values) => (typeof v.max_amount === 'number' ? `tối đa ${vnd(v.max_amount)} mỗi khoản` : 'không giới hạn')

/** The words after "đã"; a plain string is followed by the thing. */
const SAY: Record<string, Say> = {
  'SELLER_APPLICATION.SUBMIT_APPLICATION': 'nộp', 'SELLER_APPLICATION.SUPERSEDE': 'thay bằng hồ sơ mới hơn cho', 'SELLER_APPLICATION.APPROVE': 'duyệt', 'SELLER_APPLICATION.REJECT': 'từ chối', 'SELLER_APPLICATION.REQUEST_MORE': 'yêu cầu bổ sung',
  'SELLER.STATUS_CHANGE': (t, now) => now.decision ? `${decisionType(text(now.decision)).replace(/^Đã /, '').toLowerCase()} ${t}` : `chuyển ${t} sang trạng thái “${shopStatus(text(now.selling_status))}”`,
  'SELLER.PROFILE_FROM_ROUND': (t) => `cập nhật thông tin ${t} theo hồ sơ mới`,
  'DOCUMENT.UPLOAD': 'nộp', 'DOCUMENT.DOWNLOAD_FILE': 'mở xem', 'DOCUMENT.CHECK_VALID': (t) => `xác nhận ${t} hợp lệ`, 'DOCUMENT.CHECK_INVALID': (t) => `ghi nhận ${t} không hợp lệ`, 'DOCUMENT.EXPIRE': (t) => `ghi nhận ${t} đã hết hạn`,
  'PRODUCT.CREATE': 'tạo', 'PRODUCT.SELLER_HIDE': 'ẩn', 'PRODUCT.SELLER_SHOW': 'hiện lại', 'PRODUCT.CATEGORY_CHANGE': (t) => `đổi nhóm hàng của ${t}`,
  'PRODUCT.PRICE_CHANGE': (t, now, before) => `đổi giá ${t}${Number(before.current_price) >= 0 && Number(now.current_price) >= 0 ? ` từ ${vnd(Number(before.current_price))} thành ${vnd(Number(now.current_price))}` : ''}`,
  'PRODUCT_VERSION.CREATE_DRAFT': (t) => `tạo bản nháp cho ${t}`, 'PRODUCT_VERSION.EDIT_DRAFT': (t) => `sửa bản nháp của ${t}`, 'PRODUCT_VERSION.ADD_IMAGE': (t) => `thêm ảnh cho ${t}`, 'PRODUCT_VERSION.REMOVE_IMAGE': (t) => `xóa ảnh của ${t}`,
  'PRODUCT_VERSION.LINK_DOCUMENTS': (t) => `chọn giấy tờ cho ${t}`, 'PRODUCT_VERSION.SUBMIT': 'nộp duyệt', 'PRODUCT_VERSION.WITHDRAW': 'rút lại', 'PRODUCT_VERSION.SUPERSEDE': (t) => `thay ${t} bằng bản mới hơn`,
  'PRODUCT_VERSION.APPROVE': 'duyệt', 'PRODUCT_VERSION.REJECT': 'từ chối', 'PRODUCT_VERSION.REQUEST_MORE': 'yêu cầu bổ sung',
  'BATCH.CREATE': 'thêm', 'BATCH.UPDATE': 'sửa', 'BATCH.DELIVER': (t) => `trừ hàng đã giao khỏi ${t}`, 'BATCH.CORRECT_STOCK': (t) => `sửa số tồn của ${t}`,
  'PRODUCT_REVIEW.CREATE': 'gửi', 'ORDER.PLACE': 'đặt',
  'SHOP_ORDER.ACCEPT': 'nhận', 'SHOP_ORDER.REJECT': 'từ chối', 'SHOP_ORDER.SHIP': (t) => `chuyển ${t} sang đang giao`, 'SHOP_ORDER.DELIVER': (t) => `ghi nhận ${t} đã giao`, 'SHOP_ORDER.PICKUP_CONFIRM': (t) => `xác nhận người mua đã nhận ${t} tại cửa hàng`,
  'SHOP_ORDER.CANCEL_REQUEST': (t) => `yêu cầu hủy ${t}`, 'SHOP_ORDER.CANCEL_REFUSED': (t) => `không hủy được vận đơn, nên ${t} được giữ lại`, 'SHOP_ORDER.CANCEL': 'hủy', 'SHOP_ORDER.COMPLETE': 'hoàn tất',
  'SHIPMENT.CREATE': 'tạo', 'SHIPMENT.EVENT': (t, now) => `báo ${t}: ${milestone(text(now.milestone)).toLowerCase()}`,
  'PAYMENT_TXN.CREATE': 'tạo', 'PAYMENT_TXN.SUCCESS': (t) => `ghi nhận ${t} thành công`, 'PAYMENT_TXN.FAILED': (t) => `ghi nhận ${t} không thành công`, 'PAYMENT_TXN.NEEDS_CHECK': (t) => `chuyển ${t} sang đối soát`,
  'PAYMENT_TXN.RECONCILE': (t, now) => `đối soát ${t}: ${now.decision === 'CONFIRM_SUCCESS' ? 'tiền đã về' : 'giao dịch không thành công'}`,
  'REFUND.OPEN': 'mở', 'REFUND.APPROVE': 'duyệt', 'REFUND.REJECT': 'từ chối', 'REFUND.ESCALATE': (t) => `chuyển ${t} cho quản trị viên`, 'REFUND.RETRY': (t) => `chuyển tiền lại cho ${t}`, 'REFUND.COMPLETE': (t) => `ghi nhận chuyển xong ${t}`, 'REFUND.FAIL': (t) => `ghi nhận chuyển ${t} bị lỗi`,
  'COMPLAINT.SUBMIT': 'gửi', 'COMPLAINT.EVIDENCE_ADD': (t) => `gửi thêm bằng chứng cho ${t}`, 'COMPLAINT.EXPLAIN': (t) => `giải trình ${t}`, 'COMPLAINT.CLAIM': 'nhận xử lý', 'COMPLAINT.TAKE_OVER': 'tiếp nhận lại',
  'COMPLAINT.REQUEST_EVIDENCE': (t) => `yêu cầu người mua gửi thêm bằng chứng cho ${t}`, 'COMPLAINT.ASK_SELLER': (t) => `yêu cầu cửa hàng giải trình ${t}`, 'COMPLAINT.ESCALATE': (t) => `chuyển cấp ${t}`, 'COMPLAINT.RESUME': 'tiếp tục xử lý', 'COMPLAINT.RESOLVE': 'kết luận', 'COMPLAINT.CLOSE': 'đóng', 'COMPLAINT.WITHDRAW': 'rút',
  'COMPLAINT_EVIDENCE.DOWNLOAD_FILE': 'mở xem',
  'MEASURE.PROPOSE': (t, now, _, name) => (name ? `đề xuất ${measured(now, name)}` : `đề xuất ${t}`), 'MEASURE.ESCALATE': (t) => `chuyển ${t} cho quản trị viên quyết định`, 'MEASURE.APPLY': 'áp dụng', 'MEASURE.REJECT': 'từ chối', 'MEASURE.LIFT': 'gỡ',
  'STAFF.CREATE_STAFF': 'tạo', 'STAFF_ROLE.ASSIGN': (_, now, __, name) => `thêm vai trò ${roleName(text(now.role))} cho ${name || 'một nhân viên'}`, 'STAFF_ROLE.REMOVE': (_, __, before, name) => `gỡ vai trò ${roleName(text(before.role))} của ${name || 'một nhân viên'}`,
  'ROLE_PERMISSION.GRANT': (_, now, __, name) => `cấp ${right(now)} cho vai trò ${roleName(name)}`, 'ROLE_PERMISSION.REVOKE': (_, __, before, name) => `thu hồi ${right(before)} của vai trò ${roleName(name)}`,
  'ROLE_PERMISSION.CHANGE_LIMIT': (_, now, __, name) => `đổi hạn mức duyệt hoàn tiền của vai trò ${roleName(name)} thành ${limit(now)}`,
  'DOCUMENT_TYPE.CREATE': 'thêm', 'DOCUMENT_TYPE.EDIT': 'sửa', 'REQUIRED_DOCUMENT.REMOVE': (t) => `bỏ yêu cầu ${t}`,
  'REQUIRED_DOCUMENT.SET': (t, now) => `yêu cầu ${t}, ${now.is_mandatory ? 'bắt buộc' : 'không bắt buộc'}`, 'REQUIRED_DOCUMENT.CHANGE': (t, now) => `chuyển ${t} thành ${now.is_mandatory ? 'bắt buộc' : 'không bắt buộc'}`,
  'AVOID_ITEM.CREATE': 'thêm', 'AVOID_ITEM.EDIT': (t, now, before) => (now.is_active === before.is_active ? 'sửa' : now.is_active ? 'dùng lại' : 'ngừng dùng') + ` ${t}`,
  'BUYER.REGISTER': () => 'tạo tài khoản', 'BUYER.UPDATE_PROFILE': () => 'sửa thông tin tài khoản của mình', 'BUYER.CHANGE_PASSWORD': () => 'đổi mật khẩu của mình',
  'ADDRESS.CREATE': 'thêm', 'ADDRESS.UPDATE': 'sửa', 'ADDRESS.DELETE': 'xóa', 'BLOG_POST.CREATE': 'tạo', 'BLOG_POST.UPDATE': 'sửa', 'BLOG_POST.DELETE': 'xóa',
}

export const hasSentence = (r: Pick<Row, 'entity_name' | 'action'>) => `${r.entity_name}.${r.action}` in SAY

/** The part after the name of the person. An action nobody described here still gives a sentence. */
export function deedOf(r: Omit<Row, 'actor_type' | 'actor_name'>): string {
  const thing = thingOf(r)
  const say = SAY[`${r.entity_name}.${r.action}`]
  if (!say) return `đã thay đổi ${thing}`
  return `đã ${typeof say === 'string' ? `${say} ${thing}` : say(thing, valuesOf(r.new_value), valuesOf(r.old_value), r.subject ?? '')}`
}
export const sentence = (r: Row) => `${actorOf(r)} ${deedOf(r)}`

/** Reasons the system itself writes in English; what a person typed is shown as it is. */
const SYSTEM_REASON: [RegExp, string][] = [
  [/^version (\d+) approved$/, 'Bản $1 đã được duyệt.'],
  [/^version (\d+) submitted$/, 'Bản $1 đã được nộp.'],
  [/^pickup not collected$/, 'Người mua không đến nhận hàng.'],
  [/^delivery failed$/, 'Giao hàng không thành công.'],
  [/^amount (\d+) differs from (\d+)$/, 'Cổng báo số tiền $1, khác số tiền $2 của giao dịch.'],
  [/^a second, different answer for the same request$/, 'Cổng thanh toán trả lời lần thứ hai và khác lần trước.'],
  [/^gateway_ref already used by another transaction$/, 'Mã của cổng đã được dùng cho giao dịch khác.'],
  [/^the order is already paid$/, 'Đơn đã được thanh toán trước đó.'],
  [/^an answer for a payout that was not waiting for one$/, 'Cổng trả lời một lần chuyển tiền không còn chờ kết quả.'],
]
export function reasonText(reason: string): string {
  const known = SYSTEM_REASON.find(([pattern]) => pattern.test(reason))
  return known ? reason.replace(known[0], known[1]) : reason
}

/** The stored values for the detail, one "key: value" a line; the keys are those of the log. */
export function rawLines(stored: string | null): string[] {
  if (stored === null) return []
  const v = valuesOf(stored)
  const keys = Object.keys(v)
  return keys.length === 0 ? [stored] : keys.map((k) => `${k}: ${typeof v[k] === 'string' ? v[k] : JSON.stringify(v[k])}`)
}
