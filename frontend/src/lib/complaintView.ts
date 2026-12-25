/** What each side may do next with a complaint, and the words for it. No React here. */
import type { StaffComplaintOut } from '../api/types'

export type StaffAction = 'request-evidence' | 'ask-seller' | 'escalate' | 'resume' | 'resolve-yes' | 'resolve-no' | 'close'

export const ACTION_LABEL: Record<StaffAction, string> = {
  'resolve-yes': 'Khiếu nại đúng',
  'resolve-no': 'Khiếu nại không đúng',
  'request-evidence': 'Yêu cầu người mua bổ sung bằng chứng',
  'ask-seller': 'Hỏi cửa hàng',
  resume: 'Tiếp tục xử lý, không chờ nữa',
  escalate: 'Chuyển cấp cho quản trị viên',
  close: 'Đóng, không kết luận',
}
/** The button names what it does. */
export const ACTION_BUTTON: Record<StaffAction, string> = {
  ...ACTION_LABEL, 'resolve-yes': 'Kết luận khiếu nại đúng', 'resolve-no': 'Kết luận khiếu nại không đúng', close: 'Đóng khiếu nại',
}
/** What the short message says afterwards. */
export const ACTION_DONE: Record<StaffAction, string> = {
  'resolve-yes': 'Đã kết luận: khiếu nại đúng.', 'resolve-no': 'Đã kết luận: khiếu nại không đúng.', 'request-evidence': 'Đã gửi yêu cầu bổ sung cho người mua.',
  'ask-seller': 'Đã gửi câu hỏi cho cửa hàng.', resume: 'Khiếu nại đã được đưa lại vào xử lý.', escalate: 'Đã chuyển cấp khiếu nại.', close: 'Đã đóng khiếu nại.',
}
/** The case stays with the same person and nobody is told (complaints.service.escalate), so the page must not promise it. */
export const ESCALATE_HINT = 'Khiếu nại được đánh dấu là cần quản trị viên xem xét. Hệ thống chưa tự báo cho quản trị viên, nên hãy báo họ kèm mã khiếu nại này. Bạn vẫn là người phụ trách và ghi kết luận.'
/** What follows a final decision; it is confirmed in a dialog. The other actions can be followed by another one. */
export const ACTION_EFFECT: Partial<Record<StaffAction, string>> = {
  'resolve-yes': 'Người mua và cửa hàng đều xem được kết luận này. Kết luận không sửa lại được và không tự hoàn tiền.',
  'resolve-no': 'Người mua và cửa hàng đều xem được kết luận này. Kết luận không sửa lại được.',
  close: 'Khiếu nại được đóng mà không có kết luận đúng hay sai. Không mở lại được.',
}
/** Who reads the text that goes with the action. */
export const ACTION_TEXT: Record<StaffAction, string> = {
  'resolve-yes': 'Giải thích quyết định (người mua và cửa hàng đều đọc được)',
  'resolve-no': 'Giải thích quyết định (người mua và cửa hàng đều đọc được)',
  'request-evidence': 'Nội dung gửi người mua',
  'ask-seller': 'Nội dung gửi cửa hàng',
  resume: 'Lý do (chỉ nhân viên thấy)',
  escalate: 'Lý do (chỉ nhân viên thấy)',
  close: 'Lý do đóng (người mua và cửa hàng đều đọc được)',
}

type Case = Pick<StaffComplaintOut, 'status' | 'assigned_to' | 'assigned_name' | 'assigned_active' | 'seller_explanation' | 'viewer'>

/** Nobody has the case, or the colleague who has it can no longer sign in. */
export const canClaim = (c: Pick<Case, 'status' | 'assigned_to' | 'assigned_active' | 'viewer'>) =>
  c.viewer.can_handle && !['RESOLVED', 'CLOSED'].includes(c.status) && (c.assigned_to === null || (c.assigned_active === false && c.assigned_to !== c.viewer.staff_id))

/** The actions that are open now, and in words why the others are not. */
export function staffActions(c: Case): { open: StaffAction[]; why: string | null } {
  if (!c.viewer.can_handle) return { open: [], why: 'Bạn xem vụ này để quyết định khoản hoàn tiền; kết luận khiếu nại do kiểm duyệt viên phụ trách.' }
  if (['RESOLVED', 'CLOSED'].includes(c.status)) return { open: [], why: 'Khiếu nại đã kết thúc nên không còn thao tác nào.' }
  if (c.assigned_to === null) return { open: [], why: 'Nhận vụ này trước khi xử lý.' }
  if (canClaim(c)) return { open: [], why: `Tài khoản của ${c.assigned_name ?? 'người phụ trách'} đã ngừng hoạt động. Bạn có thể nhận thay vụ này.` }
  if (c.assigned_to !== c.viewer.staff_id) return { open: [], why: `Vụ này do ${c.assigned_name ?? 'nhân viên khác'} phụ trách; chỉ người đó thao tác được.` }
  if (c.status === 'NEED_EVIDENCE') return { open: ['resume', 'close'], why: 'Đang chờ người mua bổ sung bằng chứng. Muốn kết luận ngay, chọn "Tiếp tục xử lý" trước.' }
  if (c.status === 'AWAITING_SELLER') return { open: ['resume', 'close'], why: 'Đang chờ cửa hàng trả lời. Muốn kết luận ngay, chọn "Tiếp tục xử lý" trước.' }
  if (c.status === 'ESCALATED') return { open: ['resolve-yes', 'resolve-no', 'close'], why: null }
  const answered = c.seller_explanation !== null
  return {
    open: ['resolve-yes', 'resolve-no', 'request-evidence', ...(answered ? [] : ['ask-seller' as const]), 'escalate', 'close'],
    why: answered ? 'Không hỏi lại cửa hàng được: cửa hàng đã trả lời, mỗi khiếu nại chỉ trả lời một lần.' : null,
  }
}

/** Why this person cannot propose a refund, or null. */
export function proposeClosed(c: Case & Pick<StaffComplaintOut, 'refund_available' | 'collected'>): string | null {
  if (!c.viewer.can_handle) return 'Chỉ người phụ trách khiếu nại đề xuất được khoản hoàn.'
  if (c.assigned_to !== c.viewer.staff_id) return c.assigned_to === null ? 'Nhận vụ này trước khi đề xuất hoàn tiền.' : 'Chỉ người phụ trách khiếu nại đề xuất được khoản hoàn.'
  if (!['OPEN', 'ESCALATED', 'RESOLVED'].includes(c.status)) return c.status === 'CLOSED' ? 'Khiếu nại đã đóng.' : 'Đang chờ người mua hoặc cửa hàng phản hồi.'
  if (c.refund_available <= 0) return c.collected > 0 ? 'Đã hoàn hoặc đang xét hoàn hết số tiền đã thu.' : 'Đơn này chưa thu được tiền nên chưa có gì để hoàn.'
  return null
}

type Refund = { status: string; amount: number }
/** What this person may do with one refund. */
export function refundStep(r: Refund, v: StaffComplaintOut['viewer']): { can: ('approve' | 'reject' | 'retry')[]; escalates: boolean; why: string | null } {
  const above = v.refund_limit !== null && r.amount > v.refund_limit
  const none = (why: string | null) => ({ can: [], escalates: false, why })
  if (r.status === 'APPROVED') return none('Đã duyệt, chờ cổng thanh toán báo kết quả chuyển tiền.')
  if (!['UNDER_REVIEW', 'ESCALATED', 'FAILED'].includes(r.status)) return none(null)
  if (!v.can_decide_refund) return none('Bạn không có quyền duyệt hoàn tiền.')
  if (r.status === 'ESCALATED') return v.refund_limit === null ? { can: ['approve', 'reject'], escalates: false, why: null } : none('Đang chờ quản trị viên quyết định.')
  if (r.status === 'FAILED') return above ? none('Vượt hạn mức của bạn, chờ quản trị viên chuyển lại.') : { can: ['retry'], escalates: false, why: null }
  return { can: ['approve', 'reject'], escalates: above, why: null }
}

type Shared = { status: string; verification: string; refunds: Refund[] }
function refundLine(refunds: Refund[], who: 'buyer' | 'seller'): string {
  const has = (s: string[]) => refunds.some((r) => s.includes(r.status))
  if (has(['UNDER_REVIEW', 'ESCALATED'])) return ' Khoản hoàn tiền đang được xem xét.'
  if (has(['APPROVED', 'FAILED'])) return ' Khoản hoàn tiền đã duyệt, đang chuyển.'
  if (has(['COMPLETED'])) return who === 'buyer' ? ' Tiền đã được hoàn cho bạn.' : ' Tiền đã được hoàn cho người mua.'
  return ''
}
const ended = (c: Shared) => (c.status === 'CLOSED' ? 'Khiếu nại đã đóng.' : c.verification === 'CONFIRMED' ? 'Khiếu nại đúng.' : 'Khiếu nại không đúng.')

export function sellerNext(c: Shared & { can_answer: boolean }): string {
  if (['RESOLVED', 'CLOSED'].includes(c.status)) return ended(c) + refundLine(c.refunds, 'seller')
  if (c.status === 'NEED_EVIDENCE') return 'Chờ người mua bổ sung bằng chứng. Cửa hàng chưa cần làm gì.'
  if (c.status === 'ESCALATED') return 'Đã chuyển cấp, chờ quyết định. Cửa hàng không cần làm gì thêm.'
  if (c.status === 'AWAITING_SELLER') return c.can_answer ? 'Kiểm duyệt viên đang chờ câu trả lời của cửa hàng.' : 'Chờ kiểm duyệt viên xử lý.'
  return c.can_answer ? 'Trả lời khiếu nại này. Kiểm duyệt viên có thể quyết định trước khi bạn trả lời.' : 'Chờ kiểm duyệt viên xử lý.'
}

export function buyerNext(c: Shared): string {
  if (['RESOLVED', 'CLOSED'].includes(c.status)) return ended(c) + refundLine(c.refunds, 'buyer')
  if (c.status === 'NEED_EVIDENCE') return 'Bổ sung ảnh hoặc tệp bằng chứng để khiếu nại được xử lý tiếp.'
  if (c.status === 'AWAITING_SELLER') return 'Chờ cửa hàng trả lời. Bạn chưa cần làm gì.'
  if (c.status === 'ESCALATED') return 'Đã chuyển cấp, chờ quyết định.'
  return 'Chờ kiểm duyệt viên xử lý.' + refundLine(c.refunds, 'buyer')
}

const EVENTS: Record<string, string> = {
  'COMPLAINT SUBMIT': 'Gửi khiếu nại', 'COMPLAINT EVIDENCE_ADD': 'Bổ sung bằng chứng', 'COMPLAINT WITHDRAW': 'Rút khiếu nại',
  'COMPLAINT EXPLAIN': 'Cửa hàng trả lời', 'COMPLAINT CLAIM': 'Nhận xử lý', 'COMPLAINT TAKE_OVER': 'Nhận thay', 'COMPLAINT REQUEST_EVIDENCE': 'Yêu cầu bổ sung bằng chứng',
  'COMPLAINT ASK_SELLER': 'Hỏi cửa hàng', 'COMPLAINT ESCALATE': 'Chuyển cấp', 'COMPLAINT RESUME': 'Tiếp tục xử lý',
  'COMPLAINT RESOLVE': 'Kết luận', 'COMPLAINT CLOSE': 'Đóng khiếu nại', 'REFUND OPEN': 'Đề xuất hoàn tiền', 'REFUND APPROVE': 'Duyệt hoàn tiền',
  'REFUND ESCALATE': 'Chuyển quản trị viên quyết định', 'REFUND REJECT': 'Từ chối hoàn tiền', 'REFUND RETRY': 'Chuyển tiền lại',
  'REFUND COMPLETE': 'Đã hoàn tiền', 'REFUND FAIL': 'Chuyển tiền không thành công',
}
export const eventLabel = (e: { subject: string; action: string }) => EVENTS[`${e.subject} ${e.action}`] ?? e.action
