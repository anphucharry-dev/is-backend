import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { ArrowDown, ArrowUp } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { useStaffApi, useStaffMe, useWorkQueues } from '../api/staff'
import type { DailyReport, OverviewReport, ShopReport, WorkQueue } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { DayColumns } from '../components/Charts'
import { Pager } from '../components/Pager'
import { Empty, QueryState } from '../components/States'
import { casePath, mayOpen } from '../lib/adminMenu'
import { todayVn } from '../lib/financeView'
import { day, vnd } from '../lib/format'
import {
  NO_DATA, PERIODS, SHOP_COLUMNS, SHOP_HOW, count, dayLines, figures, nextSort, otherRefunds, pendingFigure, periodOf, queueView, refundedOn, share, sortOf, sortShops, sortText,
  splitQueues, waiting, type Figure, type Sort,
} from '../lib/reportView'
import { PAGE_SIZE, pageOf, useAddress } from '../lib/useAddress'

const FIRST = 3

function QueueCard({ q, permissions }: { q: WorkQueue; permissions: string[] }) {
  const [all, setAll] = useState(false)
  const { title, list, follow } = queueView(q.queue)
  const opens = list && mayOpen(list, permissions) ? list : null
  const more = q.items.length - FIRST
  return (
    <section className="panel todo" aria-label={title}>
      <h3>{title}</h3>
      <p className="todo-count"><b>{count(q.todo_count)}</b> {follow ? 'giấy tờ' : 'việc'}</p>
      {follow && <p className="muted">{follow}</p>}
      <ul className="plain">
        {(all ? q.items : q.items.slice(0, FIRST)).map((i) => {
          const to = casePath(i.target, permissions, i.status)
          return (
            <li key={i.id}>
              {to ? <Link to={to}>{i.title}</Link> : <b>{i.title}</b>}
              <span className="muted block">{[i.detail, waiting(q.queue, i.since)].filter(Boolean).join(' · ')}</span>
            </li>
          )
        })}
      </ul>
      {!opens && more > 0 && <button type="button" className="linklike" aria-expanded={all} onClick={() => setAll(!all)}>{all ? 'Thu gọn' : `Xem thêm ${more} mục`}</button>}
      {!opens && all && q.todo_count > q.items.length && <p className="muted">Còn {count(q.todo_count - q.items.length)} mục nữa, sẽ hiện ra khi các mục trên xong.</p>}
      {opens && <Link className="more" to={opens}>Mở danh sách<span className="sr-only">: {title}</span></Link>}
    </section>
  )
}

function WorkToDo({ permissions }: { permissions: string[] }) {
  const queues = useWorkQueues()
  const { todo, follow } = splitQueues(queues.data?.queues ?? [])
  return (
    <section aria-labelledby="todo">
      <h2 id="todo">Việc cần làm</h2>
      <QueryState q={queues} />
      {queues.data && todo.length === 0 && <p className="panel">Hiện không có việc nào đang chờ bạn.</p>}
      {todo.length > 0 && <div className="todo-grid">{todo.map((q) => <QueueCard key={q.queue} q={q} permissions={permissions} />)}</div>}
      {follow.length > 0 && (
        <>
          <h2>Cần theo dõi</h2>
          <div className="todo-grid">{follow.map((q) => <QueueCard key={q.queue} q={q} permissions={permissions} />)}</div>
        </>
      )}
    </section>
  )
}

function Stat({ f, apart, children }: { f: Figure; apart?: boolean; children?: ReactNode }) {
  return (
    <div className={apart ? 'stat stat-apart' : 'stat'}>
      <h3>{f.label}</h3>
      <p><strong>{f.value}</strong></p>
      {f.note && <p className="muted">{f.note}</p>}
      {children}
      <details className="how"><summary>Cách tính<span className="sr-only"> {f.label}</span></summary><p>{f.how}</p></details>
    </div>
  )
}

function Days({ days }: { days: DailyReport['days'] }) {
  return (
    <section className="panel" aria-label="Giá trị hàng bán theo ngày">
      <h3>Giá trị hàng bán theo ngày</h3>
      {days.every((d) => d.goods_value === 0) ? <p className="muted">Chưa bán được hàng trong kỳ này nên chưa có biểu đồ.</p> : (
        <DayColumns label="Giá trị hàng bán theo ngày" days={days.map((d) => ({ date: d.date, value: d.goods_value, title: day(d.date), lines: dayLines(d) }))} />
      )}
      <details className="how">
        <summary>Xem bảng số liệu theo ngày</summary>
        <div className="table-wrap">
          <table className="data cards">
            <thead><tr><th>Ngày</th><th>Đơn đặt</th><th>Hàng bán</th><th>Đơn hủy</th><th>Đã hoàn tiền</th><th>Chờ thanh toán</th></tr></thead>
            <tbody>
              {days.map((d) => (
                <tr key={d.date}>
                  <td data-label="Ngày">{day(d.date)}</td><td data-label="Đơn đặt">{count(d.placed)}</td><td data-label="Hàng bán">{vnd(d.goods_value)}</td>
                  <td data-label="Đơn hủy">{count(d.cancelled_shop_orders)}</td><td data-label="Đã hoàn tiền">{vnd(refundedOn(d))}</td><td data-label="Chờ thanh toán">{vnd(d.pending_value)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </section>
  )
}

function Shops({ shops, permissions }: { shops: ShopReport[]; permissions: string[] }) {
  const { params, set, page, setPage } = useAddress()
  const sort = sortOf(params.get('xep'))
  const order = (s: Sort) => set({ xep: sortText(s) }, { replace: true })
  const { at, rows } = pageOf(sortShops(shops, sort), page)
  return (
    <section aria-labelledby="shops">
      <h2 id="shops">Từng cửa hàng</h2>
      {shops.length === 0 ? <Empty title="Chưa có cửa hàng nào" /> : (
        <div className="panel">
          <details className="how"><summary>Cách tính các cột</summary><dl>{SHOP_HOW.map(([name, how]) => <div key={name}><dt>{name}</dt><dd>{how}</dd></div>)}</dl></details>
          {/* The cards on a phone have no column heads to press. */}
          <label className="inline-field cards-only">
            Sắp xếp theo{' '}
            <select value={sortText(sort)} onChange={(e) => order(sortOf(e.target.value))}>
              {SHOP_COLUMNS.flatMap((c) => [true, false].map((down) => (
                <option key={`${c.key}${down}`} value={sortText({ key: c.key, down })}>{c.label}, {c.key === 'ten' ? (down ? 'Z đến A' : 'A đến Z') : down ? 'cao trước' : 'thấp trước'}</option>
              )))}
            </select>
          </label>
          <div className="table-wrap">
            <table className="data cards">
              <thead>
                <tr>
                  {SHOP_COLUMNS.map((c) => (
                    <th key={c.key} scope="col" aria-sort={sort.key === c.key ? (sort.down ? 'descending' : 'ascending') : undefined}>
                      <button type="button" className="sort-btn" onClick={() => order(nextSort(sort, c.key))}>
                        {c.label}{sort.key === c.key && (sort.down ? <ArrowDown size={16} aria-hidden /> : <ArrowUp size={16} aria-hidden />)}
                      </button>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((s) => {
                  const to = casePath({ kind: 'seller', id: s.seller_id }, permissions)
                  return (
                    <tr key={s.seller_id}>
                      <td data-label="Cửa hàng">{to ? <Link to={to}>{s.shop_name}</Link> : s.shop_name}</td>
                      <td data-label="Đơn trong kỳ">{count(s.shop_orders)}</td>
                      <td data-label="Giao đúng hẹn">{share(s.delivered_on_time, s.delivered_with_promise)}</td>
                      <td data-label="Hủy do cửa hàng">{share(s.seller_cancellations, s.shop_orders)}</td>
                      <td data-label="Khiếu nại đúng">{s.shop_orders === 0 ? NO_DATA : count(s.verified_complaints)}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
          <Pager page={at} pageSize={PAGE_SIZE} total={shops.length} onPage={setPage} />
        </div>
      )}
    </section>
  )
}

function Reports({ permissions }: { permissions: string[] }) {
  const { params, set } = useAddress()
  const { staffToken } = useAuth()
  const call = useStaffApi()
  const { key, from, to, problem } = periodOf(params)
  const report = useQuery({
    queryKey: ['staff', 'reports', from, to, staffToken],
    queryFn: async () => {
      const query = { from, to }
      const [overview, daily, shops] = await Promise.all([
        call<OverviewReport>('/staff/reports/overview', { query }), call<DailyReport>('/staff/reports/daily', { query }), call<ShopReport[]>('/staff/reports/sellers', { query }),
      ])
      return { overview, daily, shops }
    },
    enabled: !!staffToken && !problem,
    placeholderData: keepPreviousData,
  })
  const r = problem ? undefined : report.data
  const dim = report.isPlaceholderData ? 'dim' : ''
  return (
    <>
      <section aria-labelledby="report">
        <h2 id="report">Báo cáo toàn sàn</h2>
        <div className="filters-row">
          <div className="seg seg-wrap" role="group" aria-label="Kỳ báo cáo">
            {PERIODS.map((p) => <button key={p.key} type="button" className={key === p.key ? 'on' : ''} aria-pressed={key === p.key} onClick={() => set({ ky: p.key, tu: null, den: null })}>{p.label}</button>)}
            <button type="button" className={key === 'tuy-chon' ? 'on' : ''} aria-pressed={key === 'tuy-chon'} onClick={() => { if (key !== 'tuy-chon') set({ ky: null, tu: from, den: to }) }}>Tùy chọn</button>
          </div>
          {key === 'tuy-chon' && (
            <>
              <label className="inline-field">Từ ngày <input type="date" value={from} max={todayVn()} onChange={(e) => set({ tu: e.target.value, den: to }, { replace: true })} /></label>
              <label className="inline-field">Đến ngày <input type="date" value={to} max={todayVn()} onChange={(e) => set({ tu: from, den: e.target.value }, { replace: true })} /></label>
            </>
          )}
        </div>
        {problem && <p className="err" role="alert">{problem}</p>}
        {!problem && <QueryState q={report} />}
        {r && (
          <div className={dim} aria-busy={report.isPlaceholderData}>
            <p className="muted">{r.daily.days.length === 1 ? `Ngày ${day(r.overview.period.from)}` : `Từ ${day(r.overview.period.from)} đến ${day(r.overview.period.to)}`}, theo giờ Việt Nam.</p>
            <div className="stat-grid">
              {figures(r.overview).map((f) => <Stat key={f.label} f={f}>{f.label === 'Đã hoàn tiền' && otherRefunds(r.overview.refunds).map((l) => <p key={l} className="muted">{l}</p>)}</Stat>)}
              <Stat f={pendingFigure(r.overview)} apart />
            </div>
            {r.daily.days.length > 1 && <Days days={r.daily.days} />}
          </div>
        )}
      </section>
      {r && <div className={dim}><Shops shops={r.shops} permissions={permissions} /></div>}
    </>
  )
}

/** UC10: what waits for this person, and for a holder of REPORT_VIEW how the marketplace does. */
export function Overview() {
  const permissions = useStaffMe().data?.permissions ?? []
  return (
    <div className="wrap overview">
      <h1>Tổng quan</h1>
      {permissions.includes('WORKQUEUE_VIEW') && <WorkToDo permissions={permissions} />}
      {permissions.includes('REPORT_VIEW') && <Reports permissions={permissions} />}
    </div>
  )
}
