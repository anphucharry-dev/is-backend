import { Link } from 'react-router-dom'
import { useMeasureBoard, useStaffMe } from '../api/staff'
import { Pager } from '../components/Pager'
import { MeasurePhoto, ProductPhoto } from '../components/ProductPhoto'
import { Empty, QueryState } from '../components/States'
import { MeasureStatus } from '../components/StatusMark'
import { NEW_MEASURE } from '../lib/adminMenu'
import { when } from '../lib/format'
import { TABS, what } from '../lib/measureView'
import { PAGE_SIZE, useAddress, useHere } from '../lib/useAddress'

const NONE = { pending: 'Không có đề xuất nào chờ quyết định', active: 'Không có biện pháp nào đang áp dụng', ended: 'Chưa có biện pháp nào kết thúc' }

/** Hidden products and locked batches: waiting, in force, ended. */
export function Measures() {
  const { one, set, page, setPage } = useAddress()
  const slug = one('muc', TABS.map((t) => t[0]))
  const tab = TABS.find((t) => t[0] === slug)![1]
  const here = useHere()
  const list = useMeasureBoard(tab, page)
  const may = (useStaffMe().data?.permissions ?? []).includes('MEASURE_PROPOSE')
  const items = list.data?.items ?? []
  return (
    <div className="wrap">
      <div className="head-actions">
        <h1>Sản phẩm vi phạm</h1>
        {may && <Link className="btn btn-ghost" to={NEW_MEASURE}>Đề xuất biện pháp</Link>}
      </div>
      <div className="seg seg-wrap" role="group" aria-label="Lọc theo trạng thái">
        {TABS.map(([key, name, label], i) => (
          <button key={key} type="button" className={slug === key ? 'on' : ''} aria-pressed={slug === key} onClick={() => set({ muc: i === 0 ? null : key })}>
            {label}{list.data && ` (${list.data.counts[name]})`}
          </button>
        ))}
      </div>
      <QueryState q={list} />
      {list.data && items.length === 0 && <Empty title={NONE[tab]}>{list.data.total > 0 && <button type="button" className="linklike" onClick={() => setPage(1)}>Về trang đầu</button>}</Empty>}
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
