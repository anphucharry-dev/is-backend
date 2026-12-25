import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useMeasureBoard, useStaffMe, useWaitingComplaints } from '../api/staff'
import type { WaitingComplaint } from '../api/types'
import { useCaseAction } from '../api/useCaseAction'
import { ConfirmDialog } from '../components/ConfirmDialog'
import { Pager } from '../components/Pager'
import { MeasurePhoto, ProductPhoto } from '../components/ProductPhoto'
import { ReasonField } from '../components/ReasonField'
import { Empty, QueryState } from '../components/States'
import { MeasureStatus } from '../components/StatusMark'
import { NEW_MEASURE, WAITING_TAB } from '../lib/adminMenu'
import { NO_MEASURE_REASONS } from '../lib/commonReasons'
import { focusResult } from '../lib/focusResult'
import { when } from '../lib/format'
import { issueType } from '../lib/labels'
import { LIMITS, tooShort } from '../lib/limits'
import { TABS, what } from '../lib/measureView'
import { PAGE_SIZE, useAddress, useHere } from '../lib/useAddress'

const NONE = { pending: 'Không có đề xuất nào chờ quyết định', active: 'Không có biện pháp nào đang áp dụng', ended: 'Chưa có biện pháp nào kết thúc' }

function NoMeasure({ c, onClose }: { c: WaitingComplaint; onClose: () => void }) {
  const [reason, setReason] = useState('')
  const send = useCaseAction('Đã ghi: không cần biện pháp.', () => { onClose(); focusResult('#measures') })
  return (
    <ConfirmDialog title="Không cần biện pháp?" action="Không cần biện pháp" pending={send.isPending} stop={tooShort(reason, LIMITS.staff_reason, 'Lý do')} error={send.error}
      onConfirm={() => send.mutate({ path: `/staff/complaints/${c.complaint_id}/no-measure`, body: { reason: reason.trim() } })} onClose={onClose}>
      <p><b>{c.product_names.join(', ')}</b> · khiếu nại {c.tracking_code}</p>
      <p>Khiếu nại rời khỏi danh sách này. Sản phẩm vẫn bán bình thường. Sau này vẫn đề xuất biện pháp được từ trang khiếu nại.</p>
      <ReasonField id="no-measure" label="Lý do (bắt buộc, chỉ nhân viên thấy)" value={reason} onChange={setReason} limit={LIMITS.staff_reason} common={NO_MEASURE_REASONS} />
    </ConfirmDialog>
  )
}

/** Complaints found right that nobody has answered with a measure; the oldest conclusion first. */
function Waiting({ items, permissions }: { items: WaitingComplaint[]; permissions: string[] }) {
  const here = useHere()
  const [asking, setAsking] = useState<WaitingComplaint | null>(null)
  return (
    <>
      <p className="muted">Nếu người mua khác cũng có thể gặp lỗi này, hãy đề xuất khóa lô hoặc ẩn sản phẩm. Nếu không, ghi là không cần biện pháp.</p>
      <div className="table-wrap">
        <table className="data cards">
          <thead><tr><th>Sản phẩm</th><th>Khiếu nại</th><th>Kết luận</th><th>Việc cần làm</th></tr></thead>
          <tbody>
            {items.map((c) => (
              <tr key={c.complaint_id}>
                <td className="wide" data-label="Sản phẩm"><span><b>{c.product_names.join(', ')}</b><span className="muted block">{c.shop_name}</span></span></td>
                <td data-label="Khiếu nại"><span>{permissions.includes('COMPLAINT_HANDLE') ? <Link to={`/admin/khieu-nai/${c.complaint_id}`}>{issueType(c.issue_type)}</Link> : issueType(c.issue_type)}<span className="muted block">{c.tracking_code}</span></span></td>
                <td data-label="Kết luận"><span className="user-text">{c.resolution}<span className="muted block">{when(c.resolved_at)}</span></span></td>
                <td className="wide" data-label="Việc cần làm">
                  <span className="row-actions">
                    <Link className="btn btn-primary" to={`${NEW_MEASURE}?khieu-nai=${c.complaint_id}`} state={{ ...here, from: WAITING_TAB }}>Đề xuất biện pháp<span className="sr-only"> cho khiếu nại {c.tracking_code}</span></Link>
                    <button type="button" className="btn btn-ghost" onClick={() => setAsking(c)}>Không cần biện pháp<span className="sr-only"> cho khiếu nại {c.tracking_code}</span></button>
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {asking && <NoMeasure c={asking} onClose={() => setAsking(null)} />}
    </>
  )
}

/** Hidden products and locked batches: waiting, in force, ended. */
export function Measures() {
  const { one, set, page, setPage } = useAddress()
  const permissions = useStaffMe().data?.permissions ?? []
  const may = permissions.includes('MEASURE_PROPOSE')
  const slug = one('muc', [...TABS.map((t) => t[0]), ...(may ? [WAITING_TAB] : [])])
  const cases = slug === WAITING_TAB
  const tab = TABS.find((t) => t[0] === slug)?.[1] ?? 'pending'
  const here = useHere()
  const board = useMeasureBoard(tab, cases ? 1 : page)
  const waiting = useWaitingComplaints(cases ? page : 1, may)
  const list = cases ? waiting : board
  const items = cases ? [] : board.data?.items ?? []
  const none = cases ? 'Không có khiếu nại đúng nào đang chờ biện pháp' : NONE[tab]
  return (
    <div className="wrap">
      <div className="head-actions">
        <h1 id="measures">Sản phẩm vi phạm</h1>
        {may && <Link className="btn btn-ghost" to={NEW_MEASURE}>Đề xuất biện pháp</Link>}
      </div>
      <div className="seg seg-wrap" role="group" aria-label="Lọc theo trạng thái">
        {TABS.map(([key, name, label], i) => (
          <button key={key} type="button" className={slug === key ? 'on' : ''} aria-pressed={slug === key} onClick={() => set({ muc: i === 0 ? null : key })}>
            {label}{board.data && ` (${board.data.counts[name]})`}
          </button>
        ))}
        {may && (
          <button type="button" className={cases ? 'on' : ''} aria-pressed={cases} onClick={() => set({ muc: WAITING_TAB })}>
            Khiếu nại đúng, chưa có biện pháp{waiting.data && ` (${waiting.data.total})`}
          </button>
        )}
      </div>
      <QueryState q={list} />
      {list.data && list.data.items.length === 0 && <Empty title={none}>{list.data.total > 0 && <button type="button" className="linklike" onClick={() => setPage(1)}>Về trang đầu</button>}</Empty>}
      {cases && waiting.data && waiting.data.items.length > 0 && <Waiting items={waiting.data.items} permissions={permissions} />}
      {items.length > 0 && (
        <div className="table-wrap">
          <table className="data cards">
            <thead><tr><th>Sản phẩm</th><th>Biện pháp</th><th>Lý do</th><th>Trạng thái</th><th>Đề xuất</th></tr></thead>
            <tbody>
              {items.map((m) => (
                <tr key={m.measure_id}>
                  <td className="wide" data-label="Sản phẩm"><span className="thumb-row">{m.image_id === null ? <MeasurePhoto id={m.measure_id} /> : <ProductPhoto imageId={m.image_id} />}<span><Link to={`/admin/san-pham-vi-pham/${m.measure_id}`} state={here}>{m.product_name}</Link><span className="muted block">{m.shop_name}</span></span></span></td>
                  <td data-label="Biện pháp">{what(m)}</td>
                  <td data-label="Lý do"><span className="user-text">{m.reason}{m.tracking_code && <span className="muted block">Khiếu nại {m.tracking_code}</span>}</span></td>
                  <td data-label="Trạng thái"><span><MeasureStatus status={m.status} />{m.decided_by_name && <span className="muted block">{m.decided_by_name} · {when(m.decided_at!)}</span>}{m.lifted_at && <span className="muted block">gỡ {when(m.lifted_at)}</span>}</span></td>
                  <td data-label="Đề xuất"><span>{m.proposed_by_name}<span className="muted block">{when(m.proposed_at)}</span></span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <Pager page={page} pageSize={PAGE_SIZE} total={list.data?.total ?? 0} onPage={setPage} />
    </div>
  )
}
