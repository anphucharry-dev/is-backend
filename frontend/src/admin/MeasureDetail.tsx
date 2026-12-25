import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { messageOf } from '../api/client'
import { openFile, useMeasure, useStaffApi, useStaffMe } from '../api/staff'
import type { MeasureDetailOut } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { EvidenceList } from '../components/CaseBits'
import { ConfirmDialog } from '../components/ConfirmDialog'
import { MeasurePhoto } from '../components/ProductPhoto'
import { ReasonField } from '../components/ReasonField'
import { Empty, QueryState } from '../components/States'
import { MeasureStatus } from '../components/StatusMark'
import { useToast } from '../components/Toast'
import { casePath } from '../lib/adminMenu'
import { LIFT_REASONS, REJECT_MEASURE_REASONS } from '../lib/commonReasons'
import { when } from '../lib/format'
import { complaintStatus, evidenceByStaff, issueType, shopOrderStatus, verification } from '../lib/labels'
import { focusResult } from '../lib/focusResult'
import { LIMITS, tooShort } from '../lib/limits'
import { applyEffect, LIFT_EFFECT, passesOn, REJECT_EFFECT, SEND_UP, SEND_UP_EFFECT, what } from '../lib/measureView'
import { useBackTo } from '../lib/useAddress'

type Step = 'apply' | 'reject' | 'lift'

function Decide({ m }: { m: MeasureDetailOut }) {
  const call = useStaffApi()
  const queries = useQueryClient()
  const toast = useToast()
  const up = passesOn(m, useStaffMe().data?.permissions ?? [])
  const [asking, setAsking] = useState<Step | null>(null)
  const [reasons, setReasons] = useState({ reject: '', lift: '' })
  const refresh = () => queries.invalidateQueries({ queryKey: ['staff', 'measure', m.measure_id] })
  const send = useMutation({
    mutationFn: (step: Step) => call<{ status: string }>(`/staff/measures/${m.measure_id}/${step}`, { method: 'POST', json: step === 'apply' ? undefined : { reason: reasons[step].trim() } }),
    onSuccess: async (after, step) => {
      await refresh()
      setAsking(null)
      toast(step === 'reject' ? 'Đã từ chối đề xuất.' : step === 'lift' ? 'Đã gỡ biện pháp.' : after.status === 'APPLIED' ? 'Đã áp dụng biện pháp.' : 'Đã gửi quản trị viên quyết định.')
      focusResult('#measure-decision')
    },
    onError: refresh,  // the dialog stays with its text; the page behind it shows how the measure stands now
    onSettled: () => queries.invalidateQueries({ queryKey: ['staff', 'measures'] }),
  })
  const label = { apply: up ? SEND_UP : 'Áp dụng biện pháp', reject: 'Từ chối đề xuất', lift: 'Gỡ biện pháp' }
  const ask = (step: Step) => { send.reset(); setAsking(step) }
  const stop = asking && (!m.actions[asking] && !send.isPending ? 'Biện pháp này đã được quyết định, không còn làm được việc này.' : asking === 'apply' ? null : tooShort(reasons[asking], LIMITS.staff_reason, 'Lý do'))
  const none = !m.actions.apply && !m.actions.reject && !m.actions.lift
  return (
    <section className="panel form" aria-label="Quyết định">
      <h2 id="measure-decision">Quyết định</h2>
      {none && <p className="muted">{['REJECTED', 'LIFTED'].includes(m.status) ? 'Biện pháp này đã kết thúc.' : 'Quản trị viên quyết định biện pháp này.'}</p>}
      {m.actions.apply && up && <p className="muted">Biện pháp này vượt quyền của bạn, nên quản trị viên sẽ quyết định.</p>}
      {!none && (
        <div className="row-actions">
          {m.actions.apply && <button type="button" className={`btn ${up ? 'btn-primary' : 'btn-danger'}`} onClick={() => ask('apply')}>{label.apply}</button>}
          {m.actions.reject && <button type="button" className="btn btn-ghost" onClick={() => ask('reject')}>{label.reject}</button>}
          {m.actions.lift && <button type="button" className="btn btn-primary" onClick={() => ask('lift')}>{label.lift}</button>}
        </div>
      )}
      {asking && (
        <ConfirmDialog title={`${label[asking]}?`} action={label[asking]} danger={asking === 'apply' && !up} pending={send.isPending} stop={stop} error={send.isError ? messageOf(send.error) : null} onConfirm={() => send.mutate(asking)} onClose={() => setAsking(null)}>
          <p><b>{m.product_name}</b> · {what(m).toLowerCase()}</p>
          <p>{asking === 'reject' ? REJECT_EFFECT : asking === 'lift' ? LIFT_EFFECT : up ? SEND_UP_EFFECT : applyEffect(m.action, m.batch_code, m.open_orders)}</p>
          {asking !== 'apply' && <ReasonField id="step-reason" label="Lý do (bắt buộc)" value={reasons[asking]} onChange={(v) => setReasons((r) => ({ ...r, [asking]: v }))} limit={LIMITS.staff_reason} common={asking === 'reject' ? REJECT_MEASURE_REASONS : LIFT_REASONS} />}
        </ConfirmDialog>
      )}
    </section>
  )
}

function Case({ m }: { m: MeasureDetailOut }) {
  const { staffToken } = useAuth()
  const k = m.case
  if (!k) {
    return (
      <section className="panel">
        <h2>Khiếu nại làm căn cứ</h2>
        <p className="muted">{m.complaint_id === null ? 'Đề xuất này không dựa trên khiếu nại nào.' : `Đề xuất có ghi khiếu nại ${m.tracking_code}, nhưng sản phẩm này không có trong đơn của khiếu nại đó.`}</p>
      </section>
    )
  }
  const file = (id: number, token: string | null) => openFile(`/staff/measures/${m.measure_id}/evidence/${id}/file`, token)
  const files = (by: string) => k.evidence.filter((e) => e.submitted_by === by)
  return (
    <section className="panel">
      <h2>Khiếu nại làm căn cứ</h2>
      <p>{k.can_open ? <Link to={`/admin/khieu-nai/${k.complaint_id}`}>Khiếu nại {k.tracking_code}</Link> : <b>Khiếu nại {k.tracking_code}</b>} · {issueType(k.issue_type)} · {k.status === 'RESOLVED' ? verification(k.verification ?? '') : complaintStatus(k.status)}</p>
      <h3>Người mua trình bày</h3>
      <p className="user-text">{k.description}</p>
      <EvidenceList files={files('BUYER')} token={staffToken} by={evidenceByStaff} numbered open={file} />
      <h3>Cửa hàng trả lời</h3>
      {k.seller_explanation === null ? <p className="muted">{m.shop_name} chưa trả lời.</p> : (
        <>
          {k.seller_agrees !== null && <p><b>{k.seller_agrees ? 'Đồng ý với khiếu nại' : 'Không đồng ý với khiếu nại'}</b></p>}
          <p className="user-text">{k.seller_explanation}</p>
          <EvidenceList files={files('SELLER')} token={staffToken} by={evidenceByStaff} numbered open={file} />
        </>
      )}
      {k.resolution && <><h3>Kết luận</h3><p className="user-text">{k.resolution}</p></>}
    </section>
  )
}

function Orders({ m }: { m: MeasureDetailOut }) {
  return (
    <section className="panel">
      <h2>{m.action === 'HIDE_PRODUCT' ? 'Đơn có sản phẩm này' : 'Đơn lấy hàng từ lô này'}</h2>
      <p>{m.open_orders} đơn đang mở, {m.delivered_orders} đơn đã giao. Biện pháp không hủy đơn nào.</p>
      {m.orders.length > 0 && (
        <div className="table-wrap">
          <table className="data cards">
            <thead><tr><th>Đơn</th><th>Trạng thái</th><th>Số lượng</th><th>Đặt lúc</th></tr></thead>
            <tbody>
              {m.orders.map((o) => (
                <tr key={o.shop_order_id}>
                  <td data-label="Đơn">Đơn #{o.shop_order_id}</td>
                  <td data-label="Trạng thái">{o.open ? <b>{shopOrderStatus(o.status)}</b> : shopOrderStatus(o.status)}</td>
                  <td data-label="Số lượng">{o.quantity}</td>
                  <td data-label="Đặt lúc">{when(o.placed_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {m.orders.length < m.open_orders + m.delivered_orders && <p className="muted">Bảng chỉ hiện {m.orders.length} đơn, đơn đang mở trước.</p>}
    </section>
  )
}

export function MeasureDetail() {
  const id = Number(useParams().id)
  const detail = useMeasure(id)
  const back = useBackTo('/admin/san-pham-vi-pham')
  const permissions = useStaffMe().data?.permissions ?? []
  if (!Number.isFinite(id)) return <Empty title="Không tìm thấy biện pháp" />
  if (!detail.data) return <QueryState q={detail} />
  const m = detail.data
  const shop = casePath({ kind: 'seller', id: m.seller_id }, permissions)
  return (
    <div className="wrap">
      <QueryState q={detail} />
      <nav className="crumbs" aria-label="Đường dẫn"><Link to={back}>Sản phẩm vi phạm</Link><span aria-hidden>/</span><span aria-current="page">{m.product_name}</span></nav>
      <div className="results-head"><h1 id="measure-title">{what(m)}: {m.product_name}</h1><MeasureStatus status={m.status} /></div>
      {m.case?.can_open && <p><Link to={`/admin/khieu-nai/${m.case.complaint_id}`}>← Về khiếu nại {m.case.tracking_code}</Link></p>}
      <div className="case-grid">
        <div>
          <section className="panel">
            <h2>Đề xuất</h2>
            <div className="thumb-row">
              <MeasurePhoto id={m.measure_id} />
              <span><b>{m.product_name}</b><span className="muted block">{shop ? <Link to={shop}>{m.shop_name}</Link> : m.shop_name}{m.batch_code && ` · lô ${m.batch_code}`}</span></span>
            </div>
            <p className="user-text">Lý do: {m.reason}</p>
            <ol className="case-history">
              <li><b>Đề xuất</b><span className="muted block">{when(m.proposed_at)} · {m.proposed_by_name}</span></li>
              {m.decided_at && <li><b>{m.status === 'REJECTED' ? 'Từ chối đề xuất' : 'Áp dụng'}</b><span className="muted block">{when(m.decided_at)} · {m.decided_by_name}</span>{m.decision_reason && <span className="user-text block">{m.decision_reason}</span>}</li>}
              {m.lifted_at && <li><b>Gỡ biện pháp</b><span className="muted block">{when(m.lifted_at)} · {m.lifted_by_name}</span>{m.lift_reason && <span className="user-text block">{m.lift_reason}</span>}</li>}
            </ol>
          </section>
          <Decide m={m} />
        </div>
        <div>
          <Case m={m} />
        </div>
      </div>
      <Orders m={m} />
    </div>
  )
}
