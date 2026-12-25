import { useState } from 'react'
import { Link, useLocation, useParams } from 'react-router-dom'
import { useCaseAction } from '../api/useCaseAction'
import { useStaffComplaint, useStaffComplaints, useStaffMe } from '../api/staff'
import type { StaffComplaintOut } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { EvidenceList } from '../components/CaseBits'
import { ConfirmDialog } from '../components/ConfirmDialog'
import { WhyClosed } from '../components/LimitedText'
import { Pager } from '../components/Pager'
import { ReasonField } from '../components/ReasonField'
import { RefundCard } from '../components/RefundCard'
import { Empty, QueryState } from '../components/States'
import { MeasureStatus } from '../components/StatusMark'
import { casePath, NEW_MEASURE } from '../lib/adminMenu'
import { CASE_REASONS, REFUND_REASONS } from '../lib/commonReasons'
import { ACTION_BUTTON, ACTION_DONE, ACTION_EFFECT, ACTION_LABEL, ACTION_TEXT, canClaim, ESCALATE_HINT, eventLabel, proposeClosed, staffActions, type StaffAction } from '../lib/complaintView'
import { day, vnd, when } from '../lib/format'
import { PAGE_SIZE, pageOf, useAddress, useBackTo, useHere } from '../lib/useAddress'
import { focusResult } from '../lib/focusResult'
import { what } from '../lib/measureView'
import { LIMITS, tooShort } from '../lib/limits'
import { withoutCommon } from '../lib/reasons'
import { complaintStatus, evidenceByStaff, issueType, paymentMethod, refundState, shopOrderStatus, verification } from '../lib/labels'

const STATUSES = ['OPEN', 'NEED_EVIDENCE', 'AWAITING_SELLER', 'ESCALATED', 'RESOLVED', 'CLOSED']
const SHOW = ['TODO', 'ALL', ...STATUSES]
const ASSIGNED = ['ALL', 'ME', 'NONE']

export function StaffComplaints() {
  const { one, set, page, setPage } = useAddress()
  const show = one('trang-thai', SHOW)
  const assigned = one('phu-trach', ASSIGNED)
  const here = useHere()
  const me = useStaffMe()
  const query: Record<string, string> = { assigned, ...(show === 'TODO' ? { todo: 'true' } : show === 'ALL' ? {} : { status: show }) }
  const list = useStaffComplaints(query)
  const { at, rows } = pageOf(list.data ?? [], page)
  const name = (id: number | null, who: string | null) => (id === null ? 'Chưa ai nhận' : id === me.data?.staff_id ? 'Bạn' : (who ?? 'Nhân viên khác'))
  return (
    <div className="wrap">
      <h1>Khiếu nại</h1>
      <div className="filters-row">
        <label className="inline-field">
          Hiển thị{' '}
          <select value={show} onChange={(e) => set({ 'trang-thai': e.target.value === SHOW[0] ? null : e.target.value })}>
            <option value="TODO">Cần xử lý ngay</option>
            <option value="ALL">Tất cả</option>
            {STATUSES.map((s) => <option key={s} value={s}>{complaintStatus(s)}</option>)}
          </select>
        </label>
        <label className="inline-field">
          Phụ trách{' '}
          <select value={assigned} onChange={(e) => set({ 'phu-trach': e.target.value === ASSIGNED[0] ? null : e.target.value })}>
            <option value="ALL">Mọi người</option>
            <option value="ME">Tôi</option>
            <option value="NONE">Chưa ai nhận</option>
          </select>
        </label>
      </div>
      <QueryState q={list} />
      {list.data && list.data.length === 0 && <Empty title={show === 'TODO' ? 'Không có vụ nào cần bạn xử lý ngay' : 'Không có khiếu nại nào khớp bộ lọc'} />}
      {rows.length > 0 && (
        <div className="table-wrap">
          <table className="data cards">
            <thead><tr><th>Khiếu nại</th><th>Cửa hàng</th><th>Trạng thái</th><th>Phụ trách</th><th>Gửi lúc</th></tr></thead>
            <tbody>
              {rows.map((c) => (
                <tr key={c.complaint_id}>
                  <td data-label="Khiếu nại"><span><Link to={`/admin/khieu-nai/${c.complaint_id}`} state={here}>{issueType(c.issue_type)}</Link><span className="block">{c.product_names.join(', ')}</span><span className="muted block">{c.tracking_code}</span></span></td>
                  <td data-label="Cửa hàng"><span>{c.shop_name}<span className="muted block">{c.seller_answered ? 'Đã trả lời' : 'Chưa trả lời'}</span></span></td>
                  <td data-label="Trạng thái"><span>{complaintStatus(c.status)}{c.status === 'RESOLVED' && <span className="muted block">{verification(c.verification)}</span>}{c.refund_status && <span className="muted block">Hoàn tiền: {refundState(c.refund_status).toLowerCase()}</span>}</span></td>
                  <td data-label="Phụ trách"><span>{name(c.assigned_to, c.assigned_name)}{c.assigned_active === false && <span className="muted block">đã ngừng hoạt động</span>}</span></td>
                  <td data-label="Gửi lúc">{when(c.submitted_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <Pager page={at} pageSize={PAGE_SIZE} total={list.data?.length ?? 0} onPage={setPage} />
    </div>
  )
}

function Act({ c }: { c: StaffComplaintOut }) {
  const [action, setAction] = useState<StaffAction | null>(null)
  const [text, setText] = useState('')
  const [asking, setAsking] = useState(false)
  const claim = useCaseAction('Bạn đã nhận vụ này.', () => focusResult('#case-act'))
  const send = useCaseAction(() => (action ? ACTION_DONE[action] : ''), () => { setAction(null); setText(''); setAsking(false); focusResult('#case-act') })
  const { open, why } = staffActions(c)
  const chosen = action && open.includes(action) ? action : null
  const final = chosen && ACTION_EFFECT[chosen]
  const verdict = chosen === 'resolve-yes' || chosen === 'resolve-no'
  const limit = verdict ? LIMITS.resolution : LIMITS.staff_reason
  const stop = !chosen ? 'Chọn một thao tác.' : tooShort(text, limit, ACTION_TEXT[chosen].replace(/ \(.*$/, ''))
  const base = `/staff/complaints/${c.complaint_id}`
  const choose = (a: StaffAction) => {
    if (action) setText(withoutCommon(text, CASE_REASONS[action]))
    setAsking(false)
    setAction(a)
  }
  const submit = () => {
    if (!chosen || stop) return
    if (verdict) send.mutate({ path: `${base}/resolve`, body: { verification: chosen === 'resolve-yes' ? 'CONFIRMED' : 'NOT_CONFIRMED', resolution: text.trim() } })
    else send.mutate({ path: `${base}/${chosen}`, body: chosen === 'close' ? { reason: text.trim() } : { note: text.trim() } })
  }
  return (
    <section className="panel form" aria-label="Xử lý khiếu nại">
      <h2 id="case-act">Xử lý</h2>
      {why && <p className="flag flag-warn" id="act-why">{why}</p>}
      {canClaim(c) && (
        <button type="button" className="btn btn-primary" disabled={claim.isPending} onClick={() => claim.mutate({ path: `${base}/claim` })}>{c.assigned_to === null ? 'Nhận xử lý' : 'Nhận thay vụ này'}</button>
      )}
      {open.length > 0 && (
        <form className="form" onSubmit={(e) => { e.preventDefault(); if (final && !stop) { send.reset(); setAsking(true) } else submit() }}>
          <div className="decide" role="radiogroup" aria-label="Thao tác">
            {open.map((a) => (
              <label key={a} className={chosen === a ? 'on' : ''}><input type="radio" name="case-action" checked={chosen === a} onChange={() => choose(a)} /> {ACTION_LABEL[a]}</label>
            ))}
          </div>
          {chosen && <ReasonField id="case-text" label={`${ACTION_TEXT[chosen]} (bắt buộc)`} value={text} onChange={setText} limit={limit} common={CASE_REASONS[chosen]} rows={4} />}
          {chosen === 'escalate' && <p className="muted">{ESCALATE_HINT}</p>}
          {chosen === 'resolve-yes' && <p className="muted">Kết luận không tự hoàn tiền. Đề xuất hoàn tiền ở mục "Hoàn tiền" bên dưới, trước hoặc sau khi kết luận.</p>}
          <WhyClosed id="case-stop" reason={stop} />
          <button type="submit" className="btn btn-primary" disabled={send.isPending || !!stop} aria-describedby="case-stop">{send.isPending ? 'Đang gửi…' : chosen ? ACTION_BUTTON[chosen] : 'Thực hiện'}</button>
        </form>
      )}
      {asking && chosen && final && (
        <ConfirmDialog title={`${ACTION_BUTTON[chosen]}?`} action={ACTION_BUTTON[chosen]} pending={send.isPending} stop={stop} error={send.error} onConfirm={submit} onClose={() => setAsking(false)}>
          <p>{final}</p>
          <p className="user-text">{text.trim()}</p>
        </ConfirmDialog>
      )}
    </section>
  )
}

function Refunds({ c }: { c: StaffComplaintOut }) {
  const [amount, setAmount] = useState('')
  const [reason, setReason] = useState('')
  const send = useCaseAction('Đã đề xuất khoản hoàn.', () => { setAmount(''); setReason(''); focusResult('#case-refunds') })
  const closed = proposeClosed(c)
  const n = Number(amount)
  const stop = !amount ? 'Nhập số tiền hoàn.' : n < 1 ? 'Số tiền phải lớn hơn 0.' : n > c.refund_available ? `Chỉ còn hoàn được tối đa ${vnd(c.refund_available)}.` : tooShort(reason, LIMITS.refund_reason, 'Lý do hoàn tiền')
  return (
    <section className="panel" aria-label="Hoàn tiền">
      <h2 id="case-refunds">Hoàn tiền</h2>
      <dl className="facts">
        <dt>Đã thu của đơn này</dt><dd>{vnd(c.collected)}</dd>
        <dt>Còn hoàn được</dt><dd><b>{vnd(c.refund_available)}</b></dd>
        {c.viewer.can_decide_refund && <><dt>Hạn mức duyệt của bạn</dt><dd>{c.viewer.refund_limit === null ? 'Không giới hạn' : vnd(c.viewer.refund_limit)}</dd></>}
      </dl>
      {c.refunds.length > 0 && <ul className="plain">{c.refunds.map((r) => <RefundCard key={r.refund_id} r={r} viewer={c.viewer} />)}</ul>}
      {closed ? <p className="muted why-closed">{closed}</p> : (
        <form className="form" onSubmit={(e) => { e.preventDefault(); if (!stop) send.mutate({ path: `/staff/complaints/${c.complaint_id}/refunds`, body: { amount: n, reason: reason.trim() } }) }}>
          <h3>Đề xuất khoản hoàn</h3>
          {c.verification === 'NOT_CONFIRMED' && <p className="flag flag-warn">Kết luận là khiếu nại không đúng. Chỉ hoàn tiền khi có lý do khác.</p>}
          <div className="field">
            <label htmlFor="rf-amount">Số tiền (đồng)</label>
            <div className="row-actions">
              <input id="rf-amount" inputMode="numeric" value={amount} onChange={(e) => setAmount(e.target.value.replace(/\D/g, '').slice(0, 12))} aria-describedby="rf-amount-hint" />
              <button type="button" className="btn btn-ghost" onClick={() => setAmount(String(c.refund_available))}>Toàn bộ {vnd(c.refund_available)}</button>
            </div>
            <small className="muted" id="rf-amount-hint">{amount ? vnd(n) : `Tối đa ${vnd(c.refund_available)}`}</small>
          </div>
          <ReasonField id="rf-reason" label="Lý do hoàn tiền (bắt buộc, người mua đọc được)" value={reason} onChange={setReason} limit={LIMITS.refund_reason} common={REFUND_REASONS} rows={2} />
          <WhyClosed id="rf-stop" reason={stop} />
          <button type="submit" className="btn btn-primary" disabled={send.isPending || !!stop} aria-describedby="rf-stop">Đề xuất hoàn tiền</button>
        </form>
      )}
    </section>
  )
}

/** What already runs against the product, and after a confirmed complaint the way to hide it or lock the batch (UC16). */
function NextMeasure({ c }: { c: StaffComplaintOut }) {
  const { state } = useLocation()
  const permissions = useStaffMe().data?.permissions ?? []
  const live = c.live_measures
  // Hiding is the widest measure there is; next to a locked batch another one can still be needed.
  const wanted = c.status === 'RESOLVED' && c.verification === 'CONFIRMED' && !(c.product_id !== null && live.some((m) => m.action === 'HIDE_PRODUCT'))
  if (!wanted && live.length === 0) return null
  return (
    <section className="panel form" aria-label="Biện pháp với sản phẩm">
      <h2>Biện pháp với sản phẩm</h2>
      {live.length > 0 && (
        <ul className="plain">
          {live.map((m) => {
            const to = casePath({ kind: 'measure', id: m.measure_id }, permissions)
            const name = `${what(m)}: ${m.product_name}`
            return <li key={m.measure_id}>{to ? <Link to={to}>{name}</Link> : <b>{name}</b>} <MeasureStatus status={m.status} /></li>
          })}
        </ul>
      )}
      {wanted && (permissions.includes('MEASURE_PROPOSE') ? (
        <>
          {live.length === 0 && <p>Nếu người mua khác cũng có thể gặp lỗi này, hãy khóa lô hàng hoặc ẩn sản phẩm.</p>}
          <div className="row-actions"><Link className={`btn ${live.length ? 'btn-ghost' : 'btn-primary'}`} to={`${NEW_MEASURE}?khieu-nai=${c.complaint_id}`} state={state}>{live.length ? 'Đề xuất biện pháp khác' : 'Đề xuất biện pháp'}</Link></div>
        </>
      ) : <p>Muốn ẩn sản phẩm hoặc khóa lô, hãy báo nhân viên hỗ trợ kèm mã khiếu nại này.</p>)}
    </section>
  )
}

export function StaffComplaintDetail() {
  const id = Number(useParams().id)
  const detail = useStaffComplaint(id)
  const { staffToken } = useAuth()
  const back = useBackTo('/admin/khieu-nai')
  if (!Number.isFinite(id)) return <Empty title="Không tìm thấy khiếu nại" />
  if (!detail.data) return <QueryState q={detail} />
  const c = detail.data
  const about = c.order.lines.find((l) => l.line_id === c.line_id)
  return (
    <div className="wrap">
      <QueryState q={detail} />
      <nav className="crumbs" aria-label="Đường dẫn"><Link to={back}>Khiếu nại</Link><span aria-hidden>/</span><span aria-current="page">{c.tracking_code}</span></nav>
      <div className="results-head"><h1>Khiếu nại {c.tracking_code}</h1><span className="status">{complaintStatus(c.status)}</span></div>
      <div className="case-grid">
        <div>
          <section className="panel" aria-label="Người mua trình bày">
            <h2>Người mua trình bày</h2>
            <p className="muted">{issueType(c.issue_type)} · {about ? about.product_name : 'cả đơn'} · {when(c.submitted_at)}</p>
            <p className="user-text">{c.description}</p>
            <EvidenceList files={c.evidence.filter((f) => f.submitted_by === 'BUYER')} token={staffToken} by={evidenceByStaff} numbered />
          </section>
          <section className="panel" aria-label="Cửa hàng trả lời">
            <h2>Cửa hàng trả lời</h2>
            {c.seller_explanation === null ? <p className="muted">{c.shop_name} chưa trả lời.</p> : (
              <>
                {c.seller_agrees !== null && <p><b>{c.seller_agrees ? 'Đồng ý với khiếu nại' : 'Không đồng ý với khiếu nại'}</b></p>}
                <p className="user-text">{c.seller_explanation}</p>
                <EvidenceList files={c.evidence.filter((f) => f.submitted_by === 'SELLER')} token={staffToken} by={evidenceByStaff} numbered />
              </>
            )}
          </section>
          {c.resolution && <section className="panel"><h2>Kết quả</h2><p><b>{c.status === 'RESOLVED' ? verification(c.verification) : 'Đã đóng'}</b>{c.resolved_at && <span className="muted"> · {when(c.resolved_at)}</span>}</p><p className="user-text">{c.resolution}</p></section>}
          <Act c={c} />
          <NextMeasure c={c} />
          <Refunds c={c} />
        </div>
        <div>
          <section className="panel" aria-label="Đơn hàng">
            <h2>Đơn hàng</h2>
            <dl className="facts">
              <dt>Cửa hàng</dt><dd>{c.shop_name}</dd>
              <dt>Mã đơn</dt><dd>#{c.shop_order_id} · {shopOrderStatus(c.shop_order_status)}</dd>
              <dt>Đặt lúc</dt><dd>{when(c.order.placed_at)}</dd>
              <dt>Thanh toán</dt><dd>{paymentMethod(c.order.payment_method)}</dd>
              <dt>Phụ trách</dt><dd>{c.assigned_name ?? 'Chưa ai nhận'}{c.assigned_active === false && ' (đã ngừng hoạt động)'}</dd>
            </dl>
            <ul className="plain case-lines">
              {c.order.lines.map((l) => (
                <li key={l.line_id}>
                  <b>{l.product_name}</b>{l.line_id === c.line_id && <span className="muted"> (bị khiếu nại)</span>}<br />{l.quantity} × {vnd(l.unit_price)}
                  {l.batches.map((b) => <span key={b.batch_id} className="muted block">Lô {b.batch_code}, hạn dùng {day(b.expiry_date)}, xuất {b.quantity}{b.is_locked ? ', đang bị khóa' : ''}</span>)}
                </li>
              ))}
            </ul>
            <p className="muted">Tiền hàng {vnd(c.order.goods_total)} · phí giao {vnd(c.order.delivery_fee)}</p>
          </section>
          <section className="panel" aria-label="Diễn biến">
            <h2>Diễn biến</h2>
            <ol className="case-history">
              {c.history.map((e, i) => (
                <li key={i}>
                  <b>{eventLabel(e)}</b>{e.amount !== null && ` ${vnd(e.amount)}`}
                  <span className="muted block">{when(e.at)} · {e.actor === 'BUYER' ? 'Người mua' : (e.actor_name ?? 'Hệ thống')}</span>
                  {e.note && <span className="user-text block">{e.note}</span>}
                </li>
              ))}
            </ol>
          </section>
        </div>
      </div>
    </div>
  )
}
