/** Who may do what, in words, and who would be left without it. No React here. */
import type { StaffAccount, StaffPermission, StaffRole } from '../api/types'
import { vnd } from './format'

export const MANAGE = 'PERMISSION_MANAGE'
/** The only permission with a limit (rbac.service.LIMITED). */
export const LIMITED = 'REFUND_APPROVE'

const NAME: Record<string, string> = {
  SELLER_REVIEW: 'Duyệt hồ sơ người bán',
  DOCUMENT_CHECK: 'Kiểm tra giấy tờ',
  PRODUCT_REVIEW: 'Duyệt sản phẩm',
  SELLER_RESTORE: 'Khôi phục cửa hàng tạm dừng',
  SELLER_SUSPEND: 'Đình chỉ và khôi phục cửa hàng bị đình chỉ',
  WORKQUEUE_VIEW: 'Xem việc cần làm',
  COMPLAINT_HANDLE: 'Xử lý khiếu nại',
  REFUND_APPROVE: 'Duyệt hoàn tiền',
  PAYMENT_RECONCILE: 'Đối soát thanh toán',
  MEASURE_PROPOSE: 'Đề xuất ẩn sản phẩm, khóa lô',
  MEASURE_DECIDE: 'Quyết định ẩn sản phẩm, khóa lô',
  MEASURE_ESCALATED: 'Quyết định biện pháp vượt quyền nhân viên hỗ trợ',
  PERMISSION_MANAGE: 'Phân quyền cho nhân viên',
  CRITERIA_MANAGE: 'Sửa tiêu chí duyệt',
  REPORT_VIEW: 'Xem báo cáo toàn sàn',
  AUDIT_VIEW: 'Xem nhật ký',
  BLOG_MANAGE: 'Quản lý bài viết',
}
/** A permission added later is named by its own description. */
export const permissionName = (p: StaffPermission) => NAME[p.permission_code] ?? p.description ?? 'Quyền khác'
export const limitText = (max: number | null) => (max === null ? 'Không giới hạn' : `Tối đa ${vnd(max)}`)

const gives = (role: StaffRole, code: string) => role.grants.some((g) => g.permission_code === code)
/** One right taken from a role, or one role taken from a person. */
export type Taken = { role: string; code: string } | { role: string; staff_id: number }

/** Whether this person still has the permission through a role that is left to them. */
export const keeps = (a: StaffAccount, code: string, roles: StaffRole[], taken?: Taken): boolean =>
  roles.some((r) => a.roles.includes(r.role_name) && gives(r, code)
    && !(taken && taken.role === r.role_name && ('code' in taken ? taken.code === code : taken.staff_id === a.staff_id)))

export const activeIn = (role: string, accounts: StaffAccount[]) => accounts.filter((a) => a.is_active && a.roles.includes(role))

/** Why a right or a role cannot be taken away, or null: somebody active must still be able to change permissions. */
export function lastManager(taken: Taken, roles: StaffRole[], accounts: StaffAccount[]): string | null {
  const role = roles.find((r) => r.role_name === taken.role)
  if (!role || !gives(role, MANAGE) || ('code' in taken && taken.code !== MANAGE)) return null
  return accounts.some((a) => a.is_active && keeps(a, MANAGE, roles, taken)) ? null : 'Không làm được: sẽ không còn ai đang hoạt động giữ quyền phân quyền.'
}

/** What the person who presses the button loses themself, or null. */
export function ownLoss(taken: Taken, me: number, roles: StaffRole[], accounts: StaffAccount[]): string | null {
  const own = accounts.find((a) => a.staff_id === me)
  const role = roles.find((r) => r.role_name === taken.role)
  if (!own || !role || !own.roles.includes(role.role_name) || ('staff_id' in taken && taken.staff_id !== me)) return null
  const lost = role.grants.map((g) => g.permission_code).filter((code) => ('code' in taken ? code === taken.code : true) && !keeps(own, code, roles, taken))
  if (lost.length === 0) return null
  const what = 'code' in taken ? 'quyền này' : 'các quyền của vai trò này'
  return lost.includes(MANAGE) ? `Bạn sẽ mất ${what} ngay và không tự cấp lại được.` : `Bạn sẽ mất ${what} ngay.`
}

/** How many people a change of a role reaches. */
export function reach(role: string, code: string, accounts: StaffAccount[], roles: StaffRole[], taking: boolean): string {
  const people = activeIn(role, accounts)
  if (people.length === 0) return 'Hiện chưa có ai đang hoạt động có vai trò này.'
  const still = taking ? people.filter((a) => keeps(a, code, roles, { role, code })).length : 0
  return `Áp dụng cho ${people.length} người đang hoạt động có vai trò này${still > 0 ? `; ${still} người trong số đó vẫn giữ quyền nhờ vai trò khác` : ''}.`
}
export const AT_ONCE = 'Có hiệu lực ngay, không cần đăng nhập lại.'

export type LimitChoice = { kind: 'none' | 'max' | null; amount: string }
export const choiceOf = (max: number | null | undefined): LimitChoice => (max === undefined ? { kind: null, amount: '' } : max === null ? { kind: 'none', amount: '' } : { kind: 'max', amount: String(max) })
/** An empty amount is an error, never "unlimited". */
export function limitProblem(c: LimitChoice): string | null {
  if (c.kind === null) return 'Chọn hạn mức.'
  if (c.kind === 'none') return null
  return !c.amount ? 'Nhập số tiền tối đa.' : Number(c.amount) <= 0 ? 'Số tiền tối đa phải lớn hơn 0.' : null
}
export const limitOf = (c: LimitChoice): number | null => (c.kind === 'max' ? Number(c.amount) : null)
