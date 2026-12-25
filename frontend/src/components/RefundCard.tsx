import { useState, type ReactNode } from 'react'
import { useCaseAction } from '../api/useCaseAction'
import type { PaymentOut, RefundOut, StaffComplaintOut } from '../api/types'
import { REFUSE_REFUND_REASONS } from '../lib/commonReasons'
import { refundStep } from '../lib/complaintView'
import { vnd, when } from '../lib/format'
import { focusResult } from '../lib/focusResult'
import { LIMITS, tooShort } from '../lib/limits'
import { payoutResult, refundButton, refundDone, refundEffect, type RefundAction } from '../lib/moneyView'
import { ConfirmDialog } from './ConfirmDialog'
import { ReasonField } from './ReasonField'
import { RefundStatus } from './StatusMark'

/** One refund and what this person may do with it: on the page of its complaint and on the page of all refunds.
 *  `children` stand under the amount: where the refund belongs, when that is not clear from the page. */
export function RefundCard({ r, viewer, children }: { r: RefundOut & { payments: PaymentOut[]; decided_by_name?: string | null }; viewer: StaffComplaintOut['viewer']; children?: ReactNode }) {
  const [asking, setAsking] = useState<RefundAction | null>(null)
  const [reason, setReason] = useState('')
  const step = refundStep(r, viewer)
  /** The card itself, or the heading when it went to another tab. */
  const shown = () => focusResult(`#refund-${r.refund_id}`, '.admin-main h1')
  const send = useCaseAction((after) => refundDone(after.status), () => { setAsking(null); setReason(''); shown() })
  const settle = useCaseAction((t) => (t.result_status === 'SUCCESS' ? 'Mô phỏng: tiền đã chuyển cho người mua.' : t.result_status === 'FAILED' ? 'Mô phỏng: chuyển tiền không thành công.' : 'Mô phỏng: kết quả không khớp, giao dịch nằm ở mục Đối soát.'), shown)
  const waiting = r.payments.find((t) => t.result_status === 'PENDING')
  const answer = (result: string) => settle.mutate({ path: `/demo/refund-transactions/${waiting!.txn_id}/result`, body: { result } })
  const ask = (action: RefundAction) => { send.reset(); setAsking(action) }
  const label = asking && refundButton(asking, step.escalates)
  const stop = asking && !send.isPending ? (!step.can.includes(asking) ? 'Khoản hoàn này đã thay đổi, không còn làm được việc này.' : asking === 'reject' ? tooShort(reason, LIMITS.refund_reason, 'Lý do từ chối') : null) : null
  return (
    <li className="refund-row">
      <div className="order-head" id={`refund-${r.refund_id}`}><b>{vnd(r.amount)}</b><RefundStatus status={r.status} /></div>
      {children ?? <p className="user-text">{r.reason}</p>}
      <p className="muted">Đề xuất {when(r.opened_at)}{r.decided_at && ` · quyết định ${when(r.decided_at)}`}{r.decided_by_name && ` · ${r.decided_by_name}`}</p>
      {r.payments.length > 0 && (
        <ul className="plain muted">
          {r.payments.map((t, i) => <li key={t.txn_id}>Lần chuyển {i + 1}, {when(t.requested_at)}: {payoutResult(t.result_status)}{t.is_simulated && ' (mô phỏng)'}</li>)}
        </ul>
      )}
      {step.why && <p className="muted">{step.why}</p>}
      {step.escalates && <p className="flag flag-warn">Vượt hạn mức {vnd(viewer.refund_limit!)} của bạn, nên quản trị viên sẽ quyết định khoản này.</p>}
      {step.can.length > 0 && (
        <div className="row-actions">
          {step.can.map((a) => <button key={a} type="button" className={`btn ${a === 'reject' ? 'btn-ghost' : 'btn-primary'}`} disabled={send.isPending} onClick={() => ask(a)}>{refundButton(a, step.escalates)}</button>)}
        </div>
      )}
      {viewer.can_settle_payout && r.status === 'APPROVED' && waiting && (
        <div className="row-actions demo-box">
          <span className="muted">Mô phỏng cổng thanh toán:</span>
          <button type="button" className="btn btn-ghost" disabled={settle.isPending} onClick={() => answer('SUCCESS')}>Chuyển thành công</button>
          <button type="button" className="btn btn-ghost" disabled={settle.isPending} onClick={() => answer('FAILED')}>Chuyển lỗi</button>
        </div>
      )}
      {asking && label && (
        <ConfirmDialog title={asking === 'reject' ? 'Từ chối khoản hoàn?' : `${label}?`} action={label} pending={send.isPending} stop={stop} error={send.error} onClose={() => setAsking(null)}
          onConfirm={() => send.mutate({ path: `/staff/refunds/${r.refund_id}/${asking}`, body: asking === 'reject' ? { reason: reason.trim() } : undefined })}>
          {asking === 'reject' && <p>Khoản hoàn <b>{vnd(r.amount)}</b></p>}
          <p>{refundEffect(asking, step.escalates, r.amount)}</p>
          {asking === 'reject' && <ReasonField id="refuse-reason" label="Lý do từ chối (bắt buộc)" value={reason} onChange={setReason} limit={LIMITS.refund_reason} common={REFUSE_REFUND_REASONS} />}
        </ConfirmDialog>
      )}
    </li>
  )
}
