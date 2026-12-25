import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { messageOf } from '../api/client'
import { useSellerRights, useSellerSearch, useStaffApi, useStaffMe } from '../api/staff'
import type { SellerRightsOut } from '../api/types'
import { ConfirmDialog } from '../components/ConfirmDialog'
import { WhyClosed } from '../components/LimitedText'
import { Pager } from '../components/Pager'
import { ReasonField } from '../components/ReasonField'
import { Empty, QueryState } from '../components/States'
import { ShopStatus } from '../components/StatusMark'
import { useToast } from '../components/Toast'
import { casePath } from '../lib/adminMenu'
import { reasonText } from '../lib/auditView'
import { RESTORE_REASONS, SUSPEND_REASONS } from '../lib/commonReasons'
import { day, when } from '../lib/format'
import { businessType, checkStatus, shopDecision, shopStatus } from '../lib/labels'
import { focusResult } from '../lib/focusResult'
import { LIMITS, tooShort } from '../lib/limits'
import { PAPER_STATE, RESTORE_EFFECT, restoreClosed, suspendEffect } from '../lib/sellerView'
import { PAGE_SIZE, useAddress, useBackTo, useHere } from '../lib/useAddress'

const STATUSES = ['ALL', 'ACTIVE', 'TEMP_SUSPENDED', 'SUSPENDED', 'PENDING', 'REJECTED']

export function Sellers() {
  const { params, one, set, page, setPage } = useAddress()
  const status = one('trang-thai', STATUSES)
  const q = (params.get('tim') ?? '').trim().slice(0, 100)
  const here = useHere()
  const list = useSellerSearch({ page: String(page), ...(q && { q }), ...(status !== 'ALL' && { status }) })
  return (
    <div className="wrap">
      <h1>Người bán</h1>
      <div className="filters-row">
        {/* The key puts the words of the address back into the box after Back. */}
        <form key={q} className="inline-field" role="search" onSubmit={(e) => { e.preventDefault(); set({ tim: String(new FormData(e.currentTarget).get('tim')).trim() || null }) }}>
          <label htmlFor="shop-q">Tìm theo tên hoặc email</label>{' '}
          <input id="shop-q" name="tim" type="search" maxLength={100} defaultValue={q} />{' '}
          <button type="submit" className="btn btn-primary">Tìm</button>
        </form>
        <label className="inline-field">
          Trạng thái{' '}
          <select value={status} onChange={(e) => set({ 'trang-thai': e.target.value === 'ALL' ? null : e.target.value })}>
            <option value="ALL">Tất cả</option>
            {STATUSES.slice(1).map((s) => <option key={s} value={s}>{shopStatus(s)}</option>)}
          </select>
        </label>
      </div>
      <QueryState q={list} />
      {list.data && list.data.items.length === 0 && (
        <Empty title="Không có cửa hàng nào khớp">{list.data.total > 0 ? <button type="button" className="linklike" onClick={() => setPage(1)}>Về trang đầu</button> : 'Thử tên ngắn hơn hoặc chọn trạng thái khác.'}</Empty>
      )}
      {list.data && list.data.items.length > 0 && (
        <div className="table-wrap">
          <table className="data cards">
            <thead><tr><th>Cửa hàng</th><th>Email</th><th>Loại hình</th><th>Trạng thái</th></tr></thead>
            <tbody>
              {list.data.items.map((s) => (
                <tr key={s.seller_id}>
                  <td data-label="Cửa hàng"><Link to={`/admin/nguoi-ban/${s.seller_id}`} state={here}>{s.shop_name}</Link></td>
                  <td data-label="Email">{s.email}</td>
                  <td data-label="Loại hình">{s.business_type ? businessType(s.business_type) : 'Chưa có'}</td>
                  <td data-label="Trạng thái"><Standing s={s} /></td>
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

/** A shop that has to send its papers again is not waiting for a decision of the staff. */
function Standing({ s }: { s: Pick<SellerRightsOut, 'selling_status' | 'application_status'> }) {
  const more = s.application_status === 'NEED_MORE'
  if (more && s.selling_status === 'PENDING') return <ShopStatus status="NEED_MORE" />
  return <span><ShopStatus status={s.selling_status} />{more && <span className="muted block">Hồ sơ mới: chờ bổ sung</span>}</span>
}

const CHANGE = {
  suspend: { label: 'Đình chỉ cửa hàng', done: 'Đã đình chỉ cửa hàng.', common: SUSPEND_REASONS },
  restore: { label: 'Khôi phục cửa hàng', done: 'Đã khôi phục cửa hàng.', common: RESTORE_REASONS },
} as const

function Rights({ s }: { s: SellerRightsOut }) {
  const call = useStaffApi()
  const queries = useQueryClient()
  const toast = useToast()
  const [asking, setAsking] = useState<keyof typeof CHANGE | null>(null)
  const [reasons, setReasons] = useState({ suspend: '', restore: '' })
  const change = useMutation({
    mutationFn: (to: keyof typeof CHANGE) => call(`/staff/sellers/${s.seller_id}/${to}`, { method: 'POST', json: { reason: reasons[to].trim() } }),
    onSuccess: async (_, to) => {
      await queries.invalidateQueries({ queryKey: ['staff', 'seller-rights', s.seller_id] })
      setAsking(null)
      setReasons({ suspend: '', restore: '' })
      toast(CHANGE[to].done)
      focusResult('#rights-status')
    },
    // The dialog stays with its text; the page behind it shows how the shop stands now.
    onError: () => queries.invalidateQueries({ queryKey: ['staff', 'seller-rights', s.seller_id] }),
    onSettled: () => queries.invalidateQueries({ queryKey: ['staff', 'sellers'] }),
  })
  const ask = (to: keyof typeof CHANGE) => { change.reset(); setAsking(to) }
  const missing = restoreClosed(s)
  const stop = asking && (!s.actions[asking] ? 'Trạng thái của cửa hàng đã thay đổi, không còn làm được việc này.'
    : (asking === 'restore' && missing) || tooShort(reasons[asking], LIMITS.staff_reason, 'Lý do'))
  return (
    <section className="panel form" aria-label="Quyền bán hàng">
      <h2>Quyền bán hàng</h2>
      <p id="rights-status">Trạng thái: <Standing s={s} /></p>
      <p>{s.products_on_sale} sản phẩm người mua đang thấy, {s.open_orders} đơn đang mở.</p>
      {s.missing_documents.length > 0 && (
        <div className="flag flag-warn" id="papers-missing">
          <b>Giấy tờ bắt buộc còn thiếu:</b>
          <ul className="plain">{s.missing_documents.map((d) => <li key={d.doc_type_id}>{d.type_name}: {PAPER_STATE[d.state]}</li>)}</ul>
        </div>
      )}
      {s.actions.restore && <WhyClosed id="restore-closed" reason={missing} />}
      {s.actions.restore && <div className="row-actions">
        <button type="button" className="btn btn-primary" disabled={!!missing} aria-describedby={missing ? 'restore-closed papers-missing' : undefined} onClick={() => ask('restore')}>{CHANGE.restore.label}</button>
      </div>}
      {!s.actions.restore && !s.actions.suspend && (
        <p className="muted">{s.selling_status === 'SUSPENDED' ? 'Chỉ quản trị viên khôi phục được cửa hàng bị đình chỉ.' : s.selling_status === 'ACTIVE' ? 'Chỉ quản trị viên đình chỉ được cửa hàng.' : 'Quyền bán hàng được quyết định khi duyệt hồ sơ đăng ký.'}</p>
      )}
      {s.actions.suspend && <div className={`row-actions ${s.actions.restore ? 'danger-row' : ''}`}><button type="button" className="btn btn-danger" onClick={() => ask('suspend')}>{CHANGE.suspend.label}</button></div>}
      {asking && (
        <ConfirmDialog title={`${CHANGE[asking].label} ${s.shop_name}?`} action={CHANGE[asking].label} danger={asking === 'suspend'} pending={change.isPending} stop={stop}
          error={change.isError ? messageOf(change.error) : null} onConfirm={() => change.mutate(asking)} onClose={() => setAsking(null)}>
          <p>{asking === 'suspend' ? suspendEffect(s) : RESTORE_EFFECT}</p>
          <ReasonField id="rights-reason" label={asking === 'suspend' ? 'Lý do (bắt buộc, cửa hàng đọc được)' : 'Lý do (bắt buộc)'} value={reasons[asking]} onChange={(v) => setReasons((r) => ({ ...r, [asking]: v }))} limit={LIMITS.staff_reason} common={CHANGE[asking].common} />
        </ConfirmDialog>
      )}
    </section>
  )
}

function Papers({ papers }: { papers: SellerRightsOut['documents'] }) {
  return (
    <div className="table-wrap">
      <table className="data cards">
        <thead><tr><th>Loại giấy tờ</th><th>Kết quả kiểm tra</th><th>Hiệu lực</th></tr></thead>
        <tbody>
          {papers.map((d) => (
            <tr key={d.document_id}>
              <td data-label="Loại giấy tờ"><span>{d.type_name}{d.is_mandatory && <span className="muted block">Bắt buộc</span>}</span></td>
              <td data-label="Kết quả kiểm tra">{checkStatus(d.check_status)}</td>
              <td data-label="Hiệu lực">{d.expiry_date ? `đến ${day(d.expiry_date)}` : 'Không thời hạn'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function SellerRights() {
  const id = Number(useParams().id)
  const detail = useSellerRights(id)
  const back = useBackTo('/admin/nguoi-ban')
  const permissions = useStaffMe().data?.permissions ?? []
  if (!Number.isFinite(id)) return <Empty title="Không tìm thấy cửa hàng" />
  if (!detail.data) return <QueryState q={detail} />
  const s = detail.data
  const application = s.application_id === null ? null : casePath({ kind: 'application', id: s.application_id }, permissions)
  const own = s.documents.filter((d) => d.applies_to === 'SELLER'), ofProducts = s.documents.filter((d) => d.applies_to === 'PRODUCT')
  return (
    <div className="wrap">
      <QueryState q={detail} />
      <nav className="crumbs" aria-label="Đường dẫn"><Link to={back}>Người bán</Link><span aria-hidden>/</span><span aria-current="page">{s.shop_name}</span></nav>
      <div className="results-head"><h1>{s.shop_name}</h1><Standing s={s} /></div>
      <div className="two-col">
        <section className="panel">
          <h2>Thông tin cửa hàng</h2>
          <dl className="facts">
            <dt>Email</dt><dd>{s.email}</dd>
            <dt>Tên pháp lý</dt><dd>{s.legal_name ?? 'Chưa có'}</dd>
            <dt>Loại hình</dt><dd>{s.business_type ? businessType(s.business_type) : 'Chưa có'}</dd>
            <dt>Đăng ký lúc</dt><dd>{when(s.registered_at)}</dd>
            <dt>Nhóm hàng được bán</dt><dd>{s.categories.length ? s.categories.join(', ') : 'Chưa có nhóm nào'}</dd>
          </dl>
          {application && <p><Link to={application}>Xem hồ sơ mới nhất</Link></p>}
        </section>
        <Rights s={s} />
      </div>
      <section className="panel">
        <h2>Lịch sử quyết định</h2>
        {s.decisions.length === 0 ? <p className="muted">Chưa có quyết định nào.</p> : (
          <ol className="case-history">
            {[...s.decisions].reverse().map((d) => (
              <li key={d.decision_id}>
                <b>{shopDecision(d.decision_type)}</b>{d.valid_until && ` · có hiệu lực đến ${day(d.valid_until)}`}
                <span className="muted block">{when(d.decided_at)} · {d.staff_name ?? 'Hệ thống'}</span>
                <span className="user-text block">{reasonText(d.reason)}</span>
              </li>
            ))}
          </ol>
        )}
      </section>
      <section className="panel">
        <h2>Giấy tờ</h2>
        {own.length === 0 ? <p className="muted">Cửa hàng chưa nộp giấy tờ nào của cửa hàng.</p> : <Papers papers={own} />}
        {ofProducts.length > 0 && <details className="how"><summary>Giấy tờ của sản phẩm ({ofProducts.length})</summary><Papers papers={ofProducts} /></details>}
      </section>
    </div>
  )
}
