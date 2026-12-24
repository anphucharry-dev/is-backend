import { useState, type ReactNode } from 'react'
import { LimitedText, WhyClosed } from '../components/LimitedText'
import { LIMITS, tooShort } from '../lib/limits'

export type Decision = 'APPROVE' | 'REQUEST_MORE' | 'REJECT'

/** The decision on a seller application or a product version. Nothing is chosen in advance; "Duyệt" is closed, with
 *  the reason, while something blocks it. */
export function DecisionForm({ requestLabel, blocked, problem, extra, pending, decision, onDecision, onSubmit }: {
  requestLabel: string
  /** Why "Duyệt" is not available, or null. */
  blocked: string | null
  /** What must still be filled in before the chosen decision can be sent, or null. */
  problem?: string | null
  /** Shown above the reason. */
  extra?: ReactNode
  pending: boolean
  decision: Decision | null
  onDecision: (d: Decision) => void
  onSubmit: (reason: string) => void
}) {
  const [reason, setReason] = useState('')
  const options = [['APPROVE', 'Duyệt'], ['REQUEST_MORE', requestLabel], ['REJECT', 'Từ chối']] as const
  const stop = decision === null ? 'Chọn một quyết định.' : decision === 'APPROVE' && blocked ? blocked : (problem ?? tooShort(reason, LIMITS.staff_reason, 'Ghi chú gửi người bán'))
  return (
    <form className="panel form" onSubmit={(e) => { e.preventDefault(); if (!stop) onSubmit(reason.trim()) }}>
      <h2>Quyết định</h2>
      <div className="decide" role="radiogroup" aria-label="Quyết định">
        {options.map(([v, label]) => (
          <label key={v} className={`${decision === v ? 'on' : ''} ${v === 'APPROVE' && blocked ? 'off' : ''}`}>
            <input type="radio" name="decision" checked={decision === v} disabled={v === 'APPROVE' && !!blocked} onChange={() => onDecision(v)} aria-describedby={v === 'APPROVE' && blocked ? 'approve-blocked' : undefined} /> {label}
          </label>
        ))}
      </div>
      {blocked && <p className="flag flag-warn" id="approve-blocked">{blocked}</p>}
      {extra}
      <LimitedText id="reason" label="Ghi chú gửi người bán (bắt buộc)" value={reason} onChange={setReason} limit={LIMITS.staff_reason} />
      <WhyClosed id="decision-stop" reason={stop} />
      <button type="submit" className="btn btn-primary" disabled={pending || !!stop} aria-describedby="decision-stop">{pending ? 'Đang gửi…' : 'Gửi quyết định'}</button>
    </form>
  )
}
