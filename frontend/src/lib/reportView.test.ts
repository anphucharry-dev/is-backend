import { describe, expect, it } from 'vitest'
import type { OverviewReport, ShopReport } from '../api/types'
import { dayLines, figures, nextSort, otherRefunds, pendingFigure, periodOf, queueView, share, sortOf, sortShops, sortText, splitQueues, waiting } from './reportView'

const at = (query: string, today = '2026-12-24') => periodOf(new URLSearchParams(query), today)

describe('periods', () => {
  it('reads the quick ones, both ends included', () => {
    expect(at('')).toMatchObject({ key: '7-ngay', from: '2026-12-18', to: '2026-12-24', problem: null })
    expect(at('ky=hom-nay')).toMatchObject({ from: '2026-12-24', to: '2026-12-24' })
    expect(at('ky=30-ngay')).toMatchObject({ from: '2026-11-25', to: '2026-12-24' })
    expect(at('ky=thang-nay')).toMatchObject({ from: '2026-12-01', to: '2026-12-24' })
    expect(at('ky=thang-nay', '2026-12-01')).toMatchObject({ from: '2026-12-01', to: '2026-12-01' })
    expect(at('ky=la').key).toBe('7-ngay')
  })
  it('reads two dates as a period of its own and says what is wrong with them', () => {
    expect(at('tu=2026-12-02&den=2026-12-05&ky=hom-nay')).toEqual({ key: 'tuy-chon', from: '2026-12-02', to: '2026-12-05', problem: null })
    for (const q of ['tu=2026-12-02', 'tu=&den=', 'tu=abc&den=2026-12-05', 'tu=2026-12-05&den=2026-12-02', 'tu=2026-12-24&den=2026-12-25']) {
      expect(at(q)).toMatchObject({ key: 'tuy-chon', problem: expect.any(String) })
    }
  })
})

describe('work to do', () => {
  const now = Date.parse('2026-12-24T10:00:00+07:00')
  it('says how long a case has waited', () => {
    expect(waiting('x', '2026-12-24T09:30:00+07:00', now)).toBe('chờ dưới 1 giờ')
    expect(waiting('x', '2026-12-23T11:00:00+07:00', now)).toBe('chờ 23 giờ')
    expect(waiting('x', '2026-12-21T09:00:00+07:00', now)).toBe('chờ 3 ngày')
    expect(waiting('documents_expiring', '2026-12-21T09:00:00+07:00', now)).toBeNull()
  })
  it('never shows the code of a queue', () => expect(queueView('something_new').title).toBe('Việc khác'))
  it('keeps expiring papers out of the work and says whose turn it is', () => {
    const queue = (code: string, todo_count: number) => ({ queue: code, todo_count })
    const split = splitQueues([queue('applications_pending', 0), queue('documents_unchecked', 2), queue('documents_expiring', 1)])
    expect([split.todo.map((q) => q.queue), split.follow.map((q) => q.queue)]).toEqual([['documents_unchecked'], ['documents_expiring']])
    expect(queueView('documents_expiring').follow).toContain('cửa hàng phải gửi giấy tờ mới trước')
  })
})

const report: OverviewReport = {
  period: { from: '2026-12-01', to: '2026-12-24' }, orders: { placed: 1200, goods_value: 1500000, cancelled_shop_orders: 3 },
  pending_payment: { orders: 2, value: 90000 },
  refunds: [{ status: 'UNDER_REVIEW', count: 1, amount: 20000 }, { status: 'FAILED', count: 0, amount: 0 }, { status: 'COMPLETED', count: 2, amount: 45000 }],
}
describe('figures', () => {
  it('keeps what is not paid yet apart from the goods sold', () => {
    expect(figures(report).map((f) => [f.label, f.value])).toEqual([['Đơn đặt', '1.200'], ['Giá trị hàng bán', '1.500.000đ'], ['Đơn hủy', '3'], ['Đã hoàn tiền', '45.000đ']])
    expect(pendingFigure(report)).toMatchObject({ value: '90.000đ', note: '2 đơn, không cộng vào giá trị hàng bán' })
  })
  it('explains every number and speaks of no profit', () => {
    for (const f of [...figures(report), pendingFigure(report)]) {
      expect(f.how.length).toBeGreaterThan(30)
      expect(f.how.toLowerCase()).not.toMatch(/lợi nhuận|lãi/)
    }
    expect(figures(report)[2].how).toContain('có thể lớn hơn số đơn đặt')
    expect(figures(report)[3].how).toContain('ngày mở khoản hoàn')
  })
  it('lists only the other refunds there are', () => {
    expect(otherRefunds(report.refunds)).toHaveLength(1)
    expect(otherRefunds(report.refunds)[0]).toMatch(/: 1 khoản, 20\.000đ$/)
  })
  it('tells a day in full only when there is something to tell', () => {
    const day = { date: '2026-12-02', placed: 2, goods_value: 60000, cancelled_shop_orders: 0, pending_orders: 0, pending_value: 0, refunds: [] }
    expect(dayLines(day)).toEqual(['Hàng bán 60.000đ', '2 đơn đặt, 0 đơn hủy'])
    expect(dayLines({ ...day, pending_value: 5000 })).toContain('Chờ thanh toán 5.000đ')
  })
})

const shop = (shop_name: string, over: Partial<ShopReport> = {}): ShopReport => ({
  seller_id: 1, shop_name, shop_orders: 0, delivered_with_promise: 0, delivered_on_time: 0, on_time_rate: null, seller_cancellations: 0, seller_cancellation_rate: null, verified_complaints: 0, ...over })
describe('shops', () => {
  it('writes a share with its whole, and no 0% without data', () => {
    expect([share(18, 20), share(2, 3), share(0, 5), share(0, 0)]).toEqual(['18/20 đơn (90%)', '2/3 đơn (67%)', '0/5 đơn (0%)', 'Chưa có dữ liệu'])
  })
  it('sorts both ways and keeps shops without data last', () => {
    const list = [shop('B', { on_time_rate: 0.5 }), shop('Đ'), shop('A', { on_time_rate: 1 }), shop('C')]
    const names = (text: string) => sortShops(list, sortOf(text)).map((s) => s.shop_name)
    expect(names('-dung-hen')).toEqual(['A', 'B', 'C', 'Đ'])
    expect(names('dung-hen')).toEqual(['B', 'A', 'C', 'Đ'])
    expect(names('ten')).toEqual(['A', 'B', 'C', 'Đ'])
  })
  it('keeps the order in the address', () => {
    expect([sortOf(null), sortOf('-sai')]).toEqual([{ key: 'don', down: true }, { key: 'don', down: true }])
    expect(sortText(sortOf('huy'))).toBe('huy')
    expect(nextSort({ key: 'don', down: true }, 'don')).toEqual({ key: 'don', down: false })
    expect(nextSort({ key: 'don', down: true }, 'ten')).toEqual({ key: 'ten', down: false })
  })
})
