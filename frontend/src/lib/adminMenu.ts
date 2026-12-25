/** The pages of the staff area and who may open them. Permission codes decide, never role names. No React here. */
import type { StaffBadges } from '../api/types'
import { refundTab } from './moneyView'

export type AdminIcon = 'overview' | 'application' | 'version' | 'complaint' | 'measure' | 'money' | 'seller' | 'permission' | 'criteria' | 'audit'
export type AdminPage = {
  path: string
  label: string
  icon: AdminIcon
  /** One of these is enough; the server repeats every check. */
  needs: string[]
  badges?: (keyof StaffBadges)[]
  /** Completes the number for screen readers. */
  what?: string
}

export const ADMIN_HOME = '/admin'
/** Opened from a case or from the list; only for who may propose. */
export const NEW_MEASURE = '/admin/san-pham-vi-pham/moi'
/** The tab with the confirmed complaints nobody has proposed a measure for. */
export const WAITING_TAB = 'chua-co-bien-phap'
export const WAITING_PATH = `/admin/san-pham-vi-pham?muc=${WAITING_TAB}`
const MONEY = '/admin/hoan-tien'
/** The page is named after the parts this person sees. */
export const moneyTitle = (permissions: string[]) =>
  !permissions.includes('PAYMENT_RECONCILE') ? 'Hoàn tiền' : permissions.includes('REFUND_APPROVE') ? 'Hoàn tiền & đối soát' : 'Đối soát'
/** Only pages that exist: a menu item, a route guard and a link to a case all read this list. */
export const ADMIN_MENU: { group: string; pages: AdminPage[] }[] = [
  { group: 'Tổng quan', pages: [{ path: ADMIN_HOME, label: 'Tổng quan', icon: 'overview', needs: ['WORKQUEUE_VIEW', 'REPORT_VIEW'] }] },
  { group: 'Xét duyệt', pages: [
    { path: '/admin/ho-so-nguoi-ban', label: 'Hồ sơ người bán', icon: 'application', needs: ['SELLER_REVIEW'], badges: ['applications'], what: 'hồ sơ chờ duyệt' },
    { path: '/admin/phien-ban-san-pham', label: 'Phiên bản sản phẩm', icon: 'version', needs: ['PRODUCT_REVIEW'], badges: ['product_versions'], what: 'phiên bản chờ duyệt' },
  ] },
  { group: 'Xử lý', pages: [
    { path: '/admin/khieu-nai', label: 'Khiếu nại', icon: 'complaint', needs: ['COMPLAINT_HANDLE', 'REFUND_APPROVE'], badges: ['complaints'], what: 'khiếu nại cần xử lý' },
    { path: '/admin/san-pham-vi-pham', label: 'Sản phẩm vi phạm', icon: 'measure', needs: ['MEASURE_PROPOSE', 'MEASURE_DECIDE'], badges: ['measures'], what: 'đề xuất chờ quyết định' },
    { path: MONEY, label: 'Hoàn tiền & đối soát', icon: 'money', needs: ['REFUND_APPROVE', 'PAYMENT_RECONCILE'], badges: ['refunds', 'payments'], what: 'khoản cần xử lý' },
  ] },
  { group: 'Quản lý', pages: [
    { path: '/admin/nguoi-ban', label: 'Người bán', icon: 'seller', needs: ['SELLER_SUSPEND', 'SELLER_RESTORE'], badges: ['sellers'], what: 'cửa hàng có thể khôi phục' },
    { path: '/admin/phan-quyen', label: 'Phân quyền', icon: 'permission', needs: ['PERMISSION_MANAGE'] },
    { path: '/admin/tieu-chi', label: 'Tiêu chí duyệt', icon: 'criteria', needs: ['CRITERIA_MANAGE'] },
    { path: '/admin/nhat-ky', label: 'Nhật ký', icon: 'audit', needs: ['AUDIT_VIEW'] },
  ] },
]

const allowed = (page: AdminPage, permissions: string[]) => page.needs.some((code) => permissions.includes(code))

/** The groups this person sees; a group without a page is left out. */
export const visibleMenu = (permissions: string[]) =>
  ADMIN_MENU.map((g) => ({ ...g, pages: g.pages.filter((p) => allowed(p, permissions)).map((p) => (p.path === MONEY ? { ...p, label: moneyTitle(permissions) } : p)) })).filter((g) => g.pages.length > 0)

/** Whether the page exists and this person may open it. `path` may carry filters or the number of a case. */
export function mayOpen(path: string, permissions: string[]): boolean {
  const bare = path.split('?')[0]
  const page = ADMIN_MENU.flatMap((g) => g.pages).find((p) => bare === p.path || (p.path !== ADMIN_HOME && bare.startsWith(`${p.path}/`)))
  return !!page && allowed(page, permissions)
}

/** Where /admin leads: itself, else the first page this person may open, else null. */
export const landing = (permissions: string[]): string | null => visibleMenu(permissions)[0]?.pages[0].path ?? null

export const badgeCount = (page: AdminPage, badges: StaffBadges | undefined): number =>
  (page.badges ?? []).reduce((sum, key) => sum + (badges?.[key] ?? 0), 0)

const CASE_PAGE: Record<string, (id: number, status: string | null) => string> = {
  application: (id) => `/admin/ho-so-nguoi-ban/${id}`,
  version: (id) => `/admin/phien-ban-san-pham/${id}`,
  complaint: (id) => `/admin/khieu-nai/${id}`,
  measure: (id) => `/admin/san-pham-vi-pham/${id}`,
  refund: (_, status) => `/admin/hoan-tien?muc=hoan-tien&trang-thai=${refundTab(status)}`,
  payment: () => '/admin/hoan-tien?muc=doi-soat',
  seller: (id) => `/admin/nguoi-ban/${id}`,
}
/** The page of one case, or null when it does not exist or this person cannot open it. A refund lies on the tab of its status. */
export function casePath(target: { kind: string; id: number }, permissions: string[], status: string | null = null): string | null {
  const path = CASE_PAGE[target.kind]?.(target.id, status)
  return path && mayOpen(path, permissions) ? path : null
}
