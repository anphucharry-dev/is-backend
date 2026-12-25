/** Words, periods and order of the staff start page (UC10). No React here. */
import type { DailyReport, OverviewReport, ShopReport } from '../api/types'
import { lastDays, rangeProblem, todayVn } from './financeView'
import { WAITING_PATH } from './adminMenu'
import { vnd } from './format'
import { refundState } from './labels'

// --- work to do ---
/** `list`: the page that holds the cases. `follow`: nothing to do for the staff yet, only to keep an eye on. */
type QueueView = { title: string; list: string | null; follow?: string }
const QUEUES: Record<string, QueueView> = {
  applications_pending: { title: 'Hồ sơ người bán chờ duyệt', list: '/admin/ho-so-nguoi-ban' },
  product_versions_pending: { title: 'Sản phẩm chờ duyệt', list: '/admin/phien-ban-san-pham' },
  documents_unchecked: { title: 'Giấy tờ chờ kiểm tra', list: null },
  documents_expiring: { title: 'Giấy tờ sắp hết hạn hoặc đến hạn xem lại', list: null,
    follow: 'Bạn chưa cần làm gì: cửa hàng phải gửi giấy tờ mới trước, sau đó giấy tờ mới sẽ nằm ở mục chờ kiểm tra.' },
  sellers_temp_suspended: { title: 'Cửa hàng tạm dừng có thể khôi phục', list: '/admin/nguoi-ban?trang-thai=TEMP_SUSPENDED' },
  complaints_open: { title: 'Khiếu nại cần xử lý', list: '/admin/khieu-nai' },
  complaints_without_measure: { title: 'Khiếu nại đúng, chưa có biện pháp', list: WAITING_PATH },
  refunds_to_decide: { title: 'Khoản hoàn tiền cần xử lý', list: '/admin/hoan-tien?muc=hoan-tien' },
  measures_to_decide: { title: 'Biện pháp chờ quyết định', list: '/admin/san-pham-vi-pham' },
  payments_needs_check: { title: 'Giao dịch cần đối soát', list: '/admin/hoan-tien?muc=doi-soat' },
}
export const queueView = (code: string): QueueView => QUEUES[code] ?? { title: 'Việc khác', list: null }

/** The queues with something in them: what to do, and apart from it what to follow. */
export function splitQueues<T extends { queue: string; todo_count: number }>(queues: T[]) {
  const filled = queues.filter((q) => q.todo_count > 0)
  return { todo: filled.filter((q) => !queueView(q.queue).follow), follow: filled.filter((q) => queueView(q.queue).follow) }
}

/** How long a case has waited. A paper to follow does not wait: its date is in its own text. */
export function waiting(queue: string, since: string, now = Date.now()): string | null {
  if (queueView(queue).follow) return null
  const hours = Math.floor((now - Date.parse(since)) / 3_600_000)
  if (hours < 1) return 'chờ dưới 1 giờ'
  return hours < 24 ? `chờ ${hours} giờ` : `chờ ${Math.floor(hours / 24)} ngày`
}

// --- periods ---
export const PERIODS = [
  { key: 'hom-nay', label: 'Hôm nay' },
  { key: '7-ngay', label: '7 ngày' },
  { key: '30-ngay', label: '30 ngày' },
  { key: 'thang-nay', label: 'Tháng này' },
] as const
export type PeriodKey = (typeof PERIODS)[number]['key'] | 'tuy-chon'
export type Period = { key: PeriodKey; from: string; to: string; problem: string | null }

/** The period in the address: two dates mean "Tùy chọn", else `ky`, else 7 days. */
export function periodOf(params: URLSearchParams, today = todayVn()): Period {
  if (params.has('tu') || params.has('den')) {
    const valid = (v: string | null) => (v && /^\d{4}-\d{2}-\d{2}$/.test(v) && !Number.isNaN(Date.parse(v)) ? v : '')
    const from = valid(params.get('tu')), to = valid(params.get('den'))
    return { key: 'tuy-chon', from, to, problem: rangeProblem(from, to, today) }
  }
  const key = PERIODS.find((p) => p.key === params.get('ky'))?.key ?? '7-ngay'
  const range = key === 'thang-nay' ? { from: `${today.slice(0, 8)}01`, to: today } : lastDays({ 'hom-nay': 1, '7-ngay': 7, '30-ngay': 30 }[key], today)
  return { key, ...range, problem: null }
}

// --- the marketplace ---
export const count = (n: number) => n.toLocaleString('vi-VN')

export type Figure = { label: string; value: string; note: string | null; how: string }
type Refunds = OverviewReport['refunds']
const completed = (refunds: Refunds) => refunds.find((r) => r.status === 'COMPLETED') ?? { count: 0, amount: 0 }

/** The refunds that are not paid back, one line per status that has any. */
export const otherRefunds = (refunds: Refunds): string[] =>
  refunds.filter((r) => r.status !== 'COMPLETED' && r.count > 0).map((r) => `${refundState(r.status)}: ${count(r.count)} khoản, ${vnd(r.amount)}`)

export function figures(r: OverviewReport): Figure[] {
  const back = completed(r.refunds)
  return [
    { label: 'Đơn đặt', value: count(r.orders.placed), note: null,
      how: 'Số đơn người mua đặt trong kỳ, kể cả đơn sau đó bị hủy hoặc chưa thanh toán. Đặt một lần ở nhiều cửa hàng vẫn là một đơn.' },
    { label: 'Giá trị hàng bán', value: vnd(r.orders.goods_value), note: null,
      how: 'Số lượng nhân giá bán của hàng trong các đơn đặt trong kỳ. Không gồm phí giao, phần bị hủy hoặc bị từ chối, và đơn online chưa thanh toán. Chưa trừ tiền hoàn.' },
    { label: 'Đơn hủy', value: count(r.orders.cancelled_shop_orders), note: 'đếm riêng từng cửa hàng',
      how: 'Phần đơn đặt trong kỳ đã bị hủy hoặc bị cửa hàng từ chối, đếm riêng cho từng cửa hàng. Một đơn mua ở hai cửa hàng, bị hủy cả hai, được tính là 2, nên số này có thể lớn hơn số đơn đặt.' },
    { label: 'Đã hoàn tiền', value: vnd(back.amount), note: `${count(back.count)} khoản đã chuyển xong`,
      how: 'Khoản hoàn được mở trong kỳ và tiền đã chuyển xong cho người mua. Tính theo ngày mở khoản hoàn, không theo ngày đặt đơn hay ngày chuyển tiền.' },
  ]
}

export const pendingFigure = (r: OverviewReport): Figure => ({
  label: 'Chờ thanh toán', value: vnd(r.pending_payment.value), note: `${count(r.pending_payment.orders)} đơn, không cộng vào giá trị hàng bán`,
  how: 'Tiền hàng của đơn online đặt trong kỳ mà chưa thanh toán thành công và chưa bị hủy. Khi thanh toán xong, số tiền chuyển sang giá trị hàng bán.',
})

export type DayRow = DailyReport['days'][number]
export const refundedOn = (d: DayRow) => completed(d.refunds).amount
export const dayLines = (d: DayRow): string[] => [
  `Hàng bán ${vnd(d.goods_value)}`, `${count(d.placed)} đơn đặt, ${count(d.cancelled_shop_orders)} đơn hủy`,
  ...(refundedOn(d) ? [`Đã hoàn ${vnd(refundedOn(d))}`] : []), ...(d.pending_value ? [`Chờ thanh toán ${vnd(d.pending_value)}`] : []),
]

// --- shop by shop ---
export const NO_DATA = 'Chưa có dữ liệu'
/** "18/20 đơn (90%)"; without a single order there is nothing to divide, which is not 0%. */
export const share = (part: number, whole: number): string =>
  whole === 0 ? NO_DATA : `${count(part)}/${count(whole)} đơn (${Math.round((part / whole) * 100)}%)`

export const SHOP_COLUMNS = [
  { key: 'ten', label: 'Cửa hàng', value: (s: ShopReport) => s.shop_name },
  { key: 'don', label: 'Đơn trong kỳ', value: (s: ShopReport) => s.shop_orders },
  { key: 'dung-hen', label: 'Giao đúng hẹn', value: (s: ShopReport) => s.on_time_rate },
  { key: 'huy', label: 'Hủy do cửa hàng', value: (s: ShopReport) => s.seller_cancellation_rate },
  { key: 'khieu-nai', label: 'Khiếu nại đúng', value: (s: ShopReport) => (s.shop_orders === 0 ? null : s.verified_complaints) },
] as const
export const SHOP_HOW: [string, string][] = [
  ['Đơn trong kỳ', 'Đơn của cửa hàng được đặt trong kỳ, kể cả đơn đã hủy.'],
  ['Giao đúng hẹn', 'Đơn giao trước hoặc đúng giờ hẹn, trên số đơn đã giao có giờ hẹn.'],
  ['Hủy do cửa hàng', 'Đơn cửa hàng từ chối hoặc tự hủy, trên số đơn trong kỳ. Đơn người mua hủy không tính.'],
  ['Khiếu nại đúng', 'Khiếu nại về đơn trong kỳ mà nhân viên đã kết luận là đúng.'],
]

export type Sort = { key: (typeof SHOP_COLUMNS)[number]['key']; down: boolean }
/** `xep` in the address: a column, with "-" in front for largest first. */
export function sortOf(text: string | null): Sort {
  const key = SHOP_COLUMNS.find((c) => c.key === text?.replace(/^-/, ''))?.key
  return key ? { key, down: text!.startsWith('-') } : { key: 'don', down: true }
}
export const sortText = (s: Sort) => `${s.down ? '-' : ''}${s.key}`
/** A second press turns the order round; a new column starts with the largest, a name with A. */
export const nextSort = (now: Sort, key: Sort['key']): Sort => (now.key === key ? { key, down: !now.down } : { key, down: key !== 'ten' })

/** Shops without data come last in both directions. */
export function sortShops(shops: ShopReport[], sort: Sort): ShopReport[] {
  const value = SHOP_COLUMNS.find((c) => c.key === sort.key)!.value
  return [...shops].sort((a, b) => {
    const x = value(a), y = value(b)
    if (x === null || y === null) return x === y ? a.shop_name.localeCompare(b.shop_name, 'vi') : x === null ? 1 : -1
    const order = typeof x === 'string' ? x.localeCompare(String(y), 'vi') : x - Number(y)
    return (sort.down ? -order : order) || a.shop_name.localeCompare(b.shop_name, 'vi')
  })
}
