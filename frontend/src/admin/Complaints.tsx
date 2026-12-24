import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { messageOf } from '../api/client'
import { useStaffApi, useStaffComplaint, useStaffComplaints, useStaffMe } from '../api/staff'
import type { StaffComplaintOut } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { EvidenceList } from '../components/CaseBits'
import { LimitedText, WhyClosed } from '../components/LimitedText'
import { Empty, ErrorState, Loading } from '../components/States'
import { useToast } from '../components/Toast'
import { ACTION_LABEL, ACTION_TEXT, canClaim, eventLabel, proposeClosed, refundStep, staffActions, type StaffAction } from '../lib/complaintView'
import { day, vnd, when } from '../lib/format'
import { LIMITS, tooShort } from '../lib/limits'
import { complaintStatus, evidenceByStaff, issueType, paymentMethod, refundStatus, shopOrderStatus, verification } from '../lib/labels'

const STATUSES = ['OPEN', 'NEED_EVIDENCE', 'AWAITING_SELLER', 'ESCALATED', 'RESOLVED', 'CLOSED']

export function StaffComplaints() {
  const [show, setShow] = useState('TODO')
  const [assigned, setAssigned] = useState('ALL')
  const me = useStaffMe()
  const query: Record<string, string> = { assigned, ...(show === 'TODO' ? { todo: 'true' } : show === 'ALL' ? {} : { status: show }) }
  const list = useStaffComplaints(query)
  const name = (id: number | null, who: string | null) => (id === null ? 'Chưa ai nhận' : id === me.data?.staff_id ? 'Bạn' : (who ?? `#${id}`))
  return (
    <div className="wrap">
      <h1>Khiếu nại</h1>
      <div className="filters-row">
        <label className="inline-field">
          Hiển thị{' '}
          <select value={show} onChange={(e) => setShow(e.target.value)}>
            <option value="TODO">Cần xử lý ngay</option>
            <option value="ALL">Tất cả</option>
            {STATUSES.map((s) => <option key={s} value={s}>{complaintStatus(s)}</option>)}
          </select>
        </label>
        <label className="inline-field">
          Phụ trách{' '}
          <select value={assigned} onChange={(e) => setAssigned(e.target.value)}>
            <option value="ALL">Mọi người</option>
            <option value="ME">Tôi</option>
            <option value="NONE">Chưa ai nhận</option>
          </select>
        </label>
      </div>
      {list.isLoading && <Loading />}
      {list.isError && <ErrorState error={list.error} retry={() => list.refetch()} />}
      {list.data && list.data.length === 0 && <Empty title={show === 'TODO' ? 'Không có vụ nào cần bạn xử lý ngay' : 'Không có khiếu nại nào khớp bộ lọc'} />}
      {list.data && list.data.length > 0 && (
        <div className="table-wrap">
          <table className="data">
            <thead><tr><th>Mã</th><th>Cửa hàng</th><th>Vấn đề</th><th>Trạng thái</th><th>Cửa hàng trả lời</th><th>Hoàn tiền</th><th>Phụ trách</th><th>Gửi lúc</th><th /></tr></thead>
            <tbody>
              {list.data.map((c) => (
                <tr key={c.complaint_id}>
                  <td>{c.tracking_code}</td>
                  <td>{c.shop_name}</td>
                  <td>{issueType(c.issue_type)}</td>
                  <td>{complaintStatus(c.status)}{c.status === 'RESOLVED' && <span className="muted"> · {verification(c.verification)}</span>}</td>
                  <td>{c.seller_answered ? 'Đã trả lời' : 'Chưa'}</td>
                  <td>{c.refund_status ? refundStatus(c.refund_status) : '—'}</td>
                  <td>{name(c.assigned_to, c.assigned_name)}{c.assigned_active === false && <span className="muted"> (đã ngừng hoạt động)</span>}</td>
                  <td>{when(c.submitted_at)}</td>
                  <td><Link to={`/admin/khieu-nai/${c.complaint_id}`}>Xem</Link></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

/** One POST that changes the case; the page is read again after success and after a conflict. */
function useCaseAction(done: string, after?: () => void) {
  const call = useStaffApi()
  const queries = useQueryClient()
  const toast = useToast()
  const refresh = () => Promise.all(['complaint', 'complaints'].map((k) => queries.invalidateQueries({ queryKey: ['staff', k] })))
  return useMutation({
    mutationFn: ({ path, body }: { path: string; body?: object }) => call(path, { method: 'POST', json: body }),
    onSuccess: async () => { await refresh(); toast(done); after?.() },
    onError: async (e) => { toast(messageOf(e), 'error'); await refresh() },
  })
}

function Act({ c }: { c: StaffComplaintOut }) {
  const [action, setAction] = useState<StaffAction | null>(null)
  const [text, setText] = useState('')
  const claim = useCaseAction('Bạn đã nhận vụ này.')
  const send = useCaseAction('Đã ghi nhận.', () => { setAction(null); setText('') })
  const { open, why } = staffActions(c)
  const chosen = action && open.includes(action) ? action : null
  const verdict = chosen === 'resolve-yes' || chosen === 'resolve-no'
  const limit = verdict ? LIMITS.resolution : LIMITS.staff_reason
  const stop = !chosen ? 'Chọn một thao tác.' : tooShort(text, limit, 'Nội dung')
  const base = `/staff/complaints/${c.complaint_id}`
  const submit = () => {
    if (!chosen || stop) return
    if (verdict) send.mutate({ path: `${base}/resolve`, body: { verification: chosen === 'resolve-yes' ? 'CONFIRMED' : 'NOT_CONFIRMED', resolution: text.trim() } })
    else send.mutate({ path: `${base}/${chosen}`, body: chosen === 'close' ? { reason: text.trim() } : { note: text.trim() } })
  }
  return (
    <section className="panel form" aria-label="Xử lý khiếu nại">
      <h2>Xử lý</h2>
      {why && <p className="flag flag-warn" id="act-why">{why}</p>}
      {canClaim(c) && (
        <button type="button" className="btn btn-primary" disabled={claim.isPending} onClick={() => claim.mutate({ path: `${base}/claim` })}>{c.assigned_to === null ? 'Nhận xử lý' : 'Nhận thay vụ này'}</button>
      )}
      {open.length > 0 && (
        <form className="form" onSubmit={(e) => { e.preventDefault(); submit() }}>
          <div className="decide" role="radiogroup" aria-label="Thao tác">
            {open.map((a) => (
              <label key={a} className={chosen === a ? 'on' : ''}><input type="radio" name="case-action" checked={chosen === a} onChange={() => setAction(a)} /> {ACTION_LABEL[a]}</label>
            ))}
          </div>
          {chosen && <LimitedText id="case-text" label={`${ACTION_TEXT[chosen]} (bắt buộc)`} value={text} onChange={setText} limit={limit} rows={4} />}
          {chosen === 'resolve-yes' && <p className="muted">Kết luận không tự hoàn tiền. Đề xuất hoàn tiền ở mục "Hoàn tiền" bên dưới, trước hoặc sau khi kết luận.</p>}
          <WhyClosed id="case-stop" reason={stop} />
          <button type="submit" className="btn btn-primary" disabled={send.isPending || !!stop} aria-describedby="case-stop">{send.isPending ? 'Đang gửi…' : verdict ? 'Gửi quyết định' : 'Thực hiện'}</button>
        </form>
      )}
    </section>
  )
}

function RefundRow({ c, r }: { c: StaffComplaintOut; r: StaffComplaintOut['refunds'][number] }) {
  const [refusing, setRefusing] = useState(false)
  const [reason, setReason] = useState('')
  const step = refundStep(r, c.viewer)
  const send = useCaseAction('Đã ghi nhận.', () => setRefusing(false))
  const stop = tooShort(reason, LIMITS.refund_reason, 'Lý do từ chối')
  const waiting = r.payments.find((t) => t.result_status === 'PENDING')
  const settle = (result: string) => send.mutate({ path: `/demo/refund-transactions/${waiting!.txn_id}/result`, body: { result } })
  return (
    <li className="refund-row">
      <div className="order-head"><b>{vnd(r.amount)}</b><span className="status">{refundStatus(r.status)}</span></div>
      <p className="user-text">{r.reason}</p>
      <p className="muted">Đề xuất {when(r.opened_at)}{r.decided_at ? ` · quyết định ${when(r.decided_at)}` : ''}</p>
      {step.why && <p className="muted">{step.why}</p>}
      {step.escalates && <p className="flag flag-warn">Vượt hạn mức {vnd(c.viewer.refund_limit!)} của bạn: khoản này sẽ được chuyển cho quản trị viên quyết định.</p>}
      {!refusing && step.can.length > 0 && (
        <div className="row-actions">
          {step.can.includes('approve') && <button type="button" className="btn btn-primary" disabled={send.isPending} onClick={() => send.mutate({ path: `/staff/refunds/${r.refund_id}/approve` })}>{step.escalates ? 'Chuyển quản trị viên' : 'Duyệt hoàn tiền'}</button>}
          {step.can.includes('retry') && <button type="button" className="btn btn-primary" disabled={send.isPending} onClick={() => send.mutate({ path: `/staff/refunds/${r.refund_id}/retry` })}>Chuyển tiền lại</button>}
          {step.can.includes('reject') && <button type="button" className="btn btn-ghost" onClick={() => setRefusing(true)}>Từ chối</button>}
        </div>
      )}
      {refusing && (
        <form className="form" onSubmit={(e) => { e.preventDefault(); if (!stop) send.mutate({ path: `/staff/refunds/${r.refund_id}/reject`, body: { reason: reason.trim() } }) }}>
          <LimitedText id={`rf-${r.refund_id}`} label="Lý do từ chối (bắt buộc)" value={reason} onChange={setReason} limit={LIMITS.refund_reason} rows={2} />
          <WhyClosed id={`rfw-${r.refund_id}`} reason={stop} />
          <div className="row-actions">
            <button type="submit" className="btn btn-primary" disabled={send.isPending || !!stop} aria-describedby={`rfw-${r.refund_id}`}>Từ chối khoản hoàn</button>
            <button type="button" className="btn btn-ghost" onClick={() => setRefusing(false)}>Quay lại</button>
          </div>
        </form>
      )}
      {c.viewer.can_settle_payout && r.status === 'APPROVED' && waiting && (
        <div className="row-actions demo-box">
          <span className="muted">Mô phỏng cổng thanh toán:</span>
          <button type="button" className="btn btn-ghost" disabled={send.isPending} onClick={() => settle('SUCCESS')}>Chuyển thành công</button>
          <button type="button" className="btn btn-ghost" disabled={send.isPending} onClick={() => settle('FAILED')}>Chuyển lỗi</button>
        </div>
      )}
    </li>
  )
}

function Refunds({ c }: { c: StaffComplaintOut }) {
  const [amount, setAmount] = useState('')
  const [reason, setReason] = useState('')
  const send = useCaseAction('Đã đề xuất khoản hoàn.', () => { setAmount(''); setReason('') })
  const closed = proposeClosed(c)
  const n = Number(amount)
  const stop = !amount ? 'Nhập số tiền hoàn.' : n < 1 ? 'Số tiền phải lớn hơn 0.' : n > c.refund_available ? `Chỉ còn hoàn được tối đa ${vnd(c.refund_available)}.` : tooShort(reason, LIMITS.refund_reason, 'Lý do hoàn tiền')
  return (
    <section className="panel" aria-label="Hoàn tiền">
      <h2>Hoàn tiền</h2>
      <dl className="facts">
        <dt>Đã thu của đơn này</dt><dd>{vnd(c.collected)}</dd>
        <dt>Còn hoàn được</dt><dd><b>{vnd(c.refund_available)}</b></dd>
        {c.viewer.can_decide_refund && <><dt>Hạn mức duyệt của bạn</dt><dd>{c.viewer.refund_limit === null ? 'Không giới hạn' : vnd(c.viewer.refund_limit)}</dd></>}
      </dl>
      {c.refunds.length > 0 && <ul className="plain">{c.refunds.map((r) => <RefundRow key={r.refund_id} c={c} r={r} />)}</ul>}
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
          <LimitedText id="rf-reason" label="Lý do hoàn tiền (người mua đọc được)" value={reason} onChange={setReason} limit={LIMITS.refund_reason} rows={2} />
          <WhyClosed id="rf-stop" reason={stop} />
          <button type="submit" className="btn btn-primary" disabled={send.isPending || !!stop} aria-describedby="rf-stop">Đề xuất hoàn tiền</button>
        </form>
      )}
    </section>
  )
}

export function StaffComplaintDetail() {
  const id = Number(useParams().id)
  const detail = useStaffComplaint(id)
  const { staffToken } = useAuth()
  if (!Number.isFinite(id)) return <Empty title="Không tìm thấy khiếu nại" />
  if (detail.isLoading) return <Loading />
  if (detail.isError) return <ErrorState error={detail.error} retry={() => detail.refetch()} />
  const c = detail.data!
  const about = c.order.lines.find((l) => l.line_id === c.line_id)
  return (
    <div className="wrap">
      <nav className="crumbs" aria-label="Đường dẫn"><Link to="/admin/khieu-nai">Khiếu nại</Link><span aria-hidden>/</span><span aria-current="page">{c.tracking_code}</span></nav>
      <div className="results-head"><h1>Khiếu nại {c.tracking_code}</h1><span className="status">{complaintStatus(c.status)}</span></div>
      <div className="case-grid">
        <div>
          <section className="panel" aria-label="Người mua trình bày">
            <h2>Người mua trình bày</h2>
            <p className="muted">{issueType(c.issue_type)} · {about ? about.product_name : 'cả đơn'} · {when(c.submitted_at)}</p>
            <p className="user-text">{c.description}</p>
            <EvidenceList files={c.evidence.filter((f) => f.submitted_by === 'BUYER')} token={staffToken} by={evidenceByStaff} />
          </section>
          <section className="panel" aria-label="Cửa hàng trả lời">
            <h2>Cửa hàng trả lời</h2>
            {c.seller_explanation === null ? <p className="muted">{c.shop_name} chưa trả lời.</p> : (
              <>
                {c.seller_agrees !== null && <p><b>{c.seller_agrees ? 'Đồng ý với khiếu nại' : 'Không đồng ý với khiếu nại'}</b></p>}
                <p className="user-text">{c.seller_explanation}</p>
                <EvidenceList files={c.evidence.filter((f) => f.submitted_by === 'SELLER')} token={staffToken} by={evidenceByStaff} />
              </>
            )}
          </section>
          {c.resolution && <section className="panel"><h2>Kết quả</h2><p><b>{c.status === 'RESOLVED' ? verification(c.verification) : 'Đã đóng'}</b>{c.resolved_at && <span className="muted"> · {when(c.resolved_at)}</span>}</p><p className="user-text">{c.resolution}</p></section>}
          <Act c={c} />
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
