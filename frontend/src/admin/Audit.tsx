import { useAuditLog, useAuditPeople } from '../api/staff'
import type { AuditRow } from '../api/types'
import { DateField } from '../components/DateField'
import { Pager } from '../components/Pager'
import { Empty, QueriesState } from '../components/States'
import { actorOf, deedOf, hasSentence, KIND, OTHERS, reasonText, valueLines } from '../lib/auditView'
import { plausibleDay, when } from '../lib/format'
import { PAGE_SIZE, useAddress } from '../lib/useAddress'

const isOther = (v: string): v is keyof typeof OTHERS => Object.keys(OTHERS).includes(v)

/** Who did what, newest first. Read only. */
export function Audit() {
  const { params, set, page, setPage } = useAddress()
  const people = useAuditPeople()
  const day = (key: string) => { const v = params.get(key); return v && plausibleDay(v) ? v : '' }
  const from = day('tu'), to = day('den')
  const who = params.get('nguoi') ?? ''
  const person: Record<string, string> = /^\d{1,9}$/.test(who) ? { staff_id: who } : isOther(who) ? { actor_type: OTHERS[who][0] } : {}
  const kind = Object.keys(KIND).find((k) => k === params.get('loai'))
  const problem = from && to && from > to ? 'Ngày bắt đầu phải trước hoặc trùng ngày kết thúc.' : null
  const list = useAuditLog(problem ? null : { page: String(page), page_size: String(PAGE_SIZE), ...person, ...(kind && { kind }), ...(from && { from }), ...(to && { to }) })
  const filtered = Object.keys(person).length > 0 || kind || from || to
  const data = problem ? undefined : list.data
  return (
    <div className="wrap">
      <h1>Nhật ký</h1>
      <p>Mọi thay đổi trên sàn, mới nhất ở trên. Trang này chỉ để xem.</p>
      <div className="filters-row">
        <label className="inline-field">
          Người thực hiện{' '}
          <select value={Object.keys(person).length ? who : ''} onChange={(e) => set({ nguoi: e.target.value || null })}>
            <option value="">Tất cả</option>
            <optgroup label="Nhân viên">{people.data?.map((p) => <option key={p.staff_id} value={p.staff_id}>{p.full_name}</option>)}</optgroup>
            <optgroup label="Khác">{Object.entries(OTHERS).map(([slug, [, label]]) => <option key={slug} value={slug}>{label}</option>)}</optgroup>
          </select>
        </label>
        <label className="inline-field">
          Loại{' '}
          <select value={kind ?? ''} onChange={(e) => set({ loai: e.target.value || null })}>
            <option value="">Tất cả</option>
            {Object.entries(KIND).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
          </select>
        </label>
        <DateField label="Từ ngày" value={from} onDate={(v) => set({ tu: v || null })} />
        <DateField label="Đến ngày" value={to} onDate={(v) => set({ den: v || null })} />
        {filtered && <button type="button" className="btn btn-ghost" onClick={() => set({ nguoi: null, loai: null, tu: null, den: null })}>Bỏ lọc</button>}
      </div>
      {problem && <p className="flag flag-warn" role="alert">{problem}</p>}
      <QueriesState qs={[...(problem ? [] : [list]), ...(people.isError ? [people] : [])]} />
      {data && data.items.length === 0 && (
        <Empty title={data.total > 0 ? 'Trang này không có dòng nào' : 'Không có thay đổi nào khớp'}>{data.total > 0 ? <button type="button" className="linklike" onClick={() => setPage(1)}>Về trang đầu</button> : filtered && 'Thử chọn người khác, loại khác hoặc khoảng ngày rộng hơn.'}</Empty>
      )}
      {data && data.items.length > 0 && <ul className="plain log-list">{data.items.map((r) => <Line key={r.log_id} r={r} />)}</ul>}
      <Pager page={page} pageSize={PAGE_SIZE} total={data?.total ?? 0} onPage={setPage} />
    </div>
  )
}

function Line({ r }: { r: AuditRow }) {
  const before = valueLines(r.old_value, r.entity_name), after = valueLines(r.new_value, r.entity_name)
  const raw = hasSentence(r) ? [] : [`${r.entity_name} · ${r.action}`]  // a general sentence hides what was done
  return (
    <li>
      <p><b>{actorOf(r)}</b> {deedOf(r)}</p>
      {r.reason && <p>Lý do: {reasonText(r.reason)}</p>}
      <p className="muted">{when(r.logged_at)} · #{r.entity_id}</p>
      {raw.length + before.length + after.length > 0 && (
        <details className="how">
          <summary>Chi tiết</summary>
          <dl>
            <Values title="Thao tác" lines={raw} />
            <Values title="Trước" lines={before} />
            <Values title="Sau" lines={after} />
          </dl>
        </details>
      )}
    </li>
  )
}

const Values = ({ title, lines }: { title: string; lines: string[] }) => lines.length === 0 ? null : <div><dt>{title}</dt>{lines.map((l) => <dd key={l}>{l}</dd>)}</div>
