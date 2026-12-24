import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useSellerApi } from '../api/seller'
import type { FinanceOut, FinanceTotals } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { BarList, DayColumns } from '../components/Charts'
import { Empty, ErrorState, Loading } from '../components/States'
import { PRESETS, change, lastDays, rangeProblem, todayVn } from '../lib/financeView'
import { day, vnd } from '../lib/format'
import { shopOrderStatus } from '../lib/labels'

const count = (n: number) => n.toLocaleString('vi-VN')
const rate = (n: number | null) => (n === null ? '—' : `${(n * 100).toLocaleString('vi-VN', { maximumFractionDigits: 1 })}%`)
const money = (n: number) => (n < 0 ? `−${vnd(-n)}` : vnd(n))

type Card = { key: keyof FinanceTotals; label: string; show: (n: number | null) => string; points?: boolean; hint?: string }
const CARDS: Card[] = [
  { key: 'gross_sales', label: 'Doanh thu bán hàng', show: (n) => money(n!), hint: 'Tiền hàng của đơn đã giao, không gồm phí giao' },
  { key: 'refunds', label: 'Đã hoàn tiền', show: (n) => money(n!), hint: 'Khoản đã trả lại cho đơn đã giao' },
  { key: 'net_revenue', label: 'Doanh thu thuần', show: (n) => money(n!), hint: 'Doanh thu bán hàng trừ khoản đã hoàn' },
  { key: 'orders_delivered', label: 'Đơn đã giao', show: (n) => count(n!) },
  { key: 'items_sold', label: 'Sản phẩm đã bán', show: (n) => count(n!) },
  { key: 'average_order_value', label: 'Giá trị trung bình mỗi đơn', show: (n) => (n === null ? '—' : money(n)) },
  { key: 'cancellation_rate', label: 'Tỷ lệ hủy', show: rate, points: true, hint: 'Đơn bị hủy hoặc từ chối trên số đơn đặt trong kỳ' },
]

export function ShopFinance() {
  const [preset, setPreset] = useState<number | null>(30)
  const [own, setOwn] = useState(() => lastDays(30))
  const { sellerToken } = useAuth()
  const call = useSellerApi()
  const range = preset === null ? own : lastDays(preset)
  const problem = rangeProblem(range.from, range.to)
  const report = useQuery({
    queryKey: ['seller', 'finance', range.from, range.to],
    queryFn: () => call<FinanceOut>(`/sellers/me/finance?from=${range.from}&to=${range.to}`),
    enabled: sellerToken !== null && !problem,
    placeholderData: keepPreviousData,
  })
  const data = report.data
  return (
    <div className="wrap finance">
      <div className="results-head">
        <h1>Báo cáo tài chính</h1>
        {data?.simulated && <span className="status status-placed">Dữ liệu mô phỏng</span>}
      </div>
      <p className="muted">Chưa trừ giá vốn và chi phí. Ngày tính theo giờ Việt Nam.</p>
      <div className="filters-row">
        <div className="seg" role="group" aria-label="Kỳ báo cáo">
          {PRESETS.map((n) => <button key={n} type="button" className={preset === n ? 'on' : ''} aria-pressed={preset === n} onClick={() => setPreset(n)}>{n} ngày</button>)}
          <button type="button" className={preset === null ? 'on' : ''} aria-pressed={preset === null} onClick={() => { setOwn(range); setPreset(null) }}>Tự chọn</button>
        </div>
        {preset === null && (
          <>
            <label className="inline-field">Từ ngày <input type="date" value={own.from} max={todayVn()} onChange={(e) => setOwn({ ...own, from: e.target.value })} /></label>
            <label className="inline-field">Đến ngày <input type="date" value={own.to} max={todayVn()} onChange={(e) => setOwn({ ...own, to: e.target.value })} /></label>
          </>
        )}
      </div>
      {problem && <p className="err" role="alert">{problem}</p>}
      {!problem && report.isLoading && <Loading />}
      {!problem && report.isError && <ErrorState error={report.error} retry={() => report.refetch()} />}
      {!problem && data && !report.isError && <div className={report.isPlaceholderData ? 'dim' : ''} aria-busy={report.isPlaceholderData}><Report r={data} /></div>}
    </div>
  )
}

function Report({ r }: { r: FinanceOut }) {
  const span = `${day(r.period.from)} – ${day(r.period.to)}`
  const nothing = r.current.orders_delivered === 0 && r.current.refunds === 0
  return (
    <>
      <p className="muted">{span}, so với {day(r.previous_period.from)} – {day(r.previous_period.to)}</p>
      <dl className="stat-grid">
        {CARDS.map((c) => {
          const d = change(r.current[c.key], r.previous[c.key], c.points)
          return (
            <div key={c.key} className="stat">
              <dt>{c.label}</dt>
              <dd><strong>{c.show(r.current[c.key])}</strong></dd>
              <dd className="muted">{d.up !== null && <span aria-hidden>{d.up ? '▲ ' : '▼ '}</span>}{d.text}</dd>
              {c.hint && <dd className="muted hint">{c.hint}</dd>}
            </div>
          )
        })}
        <div className="stat stat-apart">
          <dt>Đang thực hiện (chưa tính vào doanh thu)</dt>
          <dd><strong>{vnd(r.in_progress.value)}</strong></dd>
          <dd className="muted">{count(r.in_progress.orders)} đơn chưa giao xong lúc này, không theo kỳ đã chọn</dd>
        </div>
      </dl>
      {r.current.refunds_of_cancelled_orders > 0 && (
        <p className="muted">Ngoài ra đã trả lại {vnd(r.current.refunds_of_cancelled_orders)} cho đơn hủy trước khi giao. Số này chưa từng là doanh thu nên không bị trừ.</p>
      )}
      {nothing ? <Empty title="Chưa có đơn nào được giao trong kỳ này">Doanh thu được tính vào ngày đơn được giao. Thử chọn kỳ dài hơn.</Empty> : (
        <>
          <section className="panel" aria-label="Doanh thu thuần theo ngày">
            <h2>Doanh thu thuần theo ngày</h2>
            <DayColumns label="Doanh thu thuần theo ngày" days={r.daily.map((d) => ({
              date: d.date, value: d.net_revenue, title: day(d.date),
              lines: [`Doanh thu thuần ${money(d.net_revenue)}`, ...(d.refunds ? [`Bán ${vnd(d.gross_sales)}, hoàn ${vnd(d.refunds)}`] : []), `${count(d.orders_delivered)} đơn đã giao`],
            }))} />
            <details>
              <summary>Xem bảng số liệu theo ngày</summary>
              <div className="table-wrap">
                <table className="data num">
                  <thead><tr><th>Ngày</th><th>Bán hàng</th><th>Hoàn tiền</th><th>Doanh thu thuần</th><th>Đơn đã giao</th></tr></thead>
                  <tbody>{r.daily.map((d) => <tr key={d.date}><td>{day(d.date)}</td><td>{vnd(d.gross_sales)}</td><td>{vnd(d.refunds)}</td><td>{money(d.net_revenue)}</td><td>{count(d.orders_delivered)}</td></tr>)}</tbody>
                  <tfoot><tr><th>Tổng</th><td>{vnd(r.current.gross_sales)}</td><td>{vnd(r.current.refunds)}</td><td>{money(r.current.net_revenue)}</td><td>{count(r.current.orders_delivered)}</td></tr></tfoot>
                </table>
              </div>
            </details>
          </section>
          {r.top_by_quantity.length > 0 && (
            <div className="two-col">
              <section className="panel"><h2>Bán chạy theo số lượng</h2><BarList rows={r.top_by_quantity.map((p) => ({ key: p.product_id, name: p.product_name, value: p.quantity, text: count(p.quantity) }))} /></section>
              <section className="panel"><h2>Bán chạy theo doanh thu</h2><BarList rows={r.top_by_revenue.map((p) => ({ key: p.product_id, name: p.product_name, value: p.revenue, text: vnd(p.revenue) }))} /></section>
            </div>
          )}
        </>
      )}
      {r.orders_by_status.length > 0 && (
        <section className="panel">
          <h2>Đơn đặt trong kỳ theo trạng thái</h2>
          <BarList rows={r.orders_by_status.map((s) => ({ key: s.status, name: shopOrderStatus(s.status), value: s.orders, text: `${count(s.orders)} đơn` }))} />
        </section>
      )}
    </>
  )
}
