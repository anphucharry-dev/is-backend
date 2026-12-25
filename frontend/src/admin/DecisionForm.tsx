import { useState, type ReactNode } from 'react'
import { ConfirmDialog } from '../components/ConfirmDialog'
import { WhyClosed } from '../components/LimitedText'
import { ReasonField } from '../components/ReasonField'
import { LIMITS, tooShort } from '../lib/limits'
import { withoutCommon } from '../lib/reasons'

export type Decision = 'APPROVE' | 'REQUEST_MORE' | 'REJECT'
const CHOICES = [['APPROVE', 'Duyệt'], ['REQUEST_MORE', 'Yêu cầu bổ sung'], ['REJECT', 'Từ chối']] as const

/** The decision on a seller application or a product version. Nothing is chosen in advance; "Duyệt" is closed, with
 *  the reason, while something blocks it. The button names the choice, and a dialog says what follows before it is sent. */
export function DecisionForm({ labels, effects, common, blocked, blockedLink, problem, noteOptional, summary, extra, pending, error, decision, onDecision, onSubmit, onAsk }: {
  /** The verb on the button and in the dialog, e.g. "Duyệt hồ sơ". */
  labels: Record<Decision, string>
  /** What happens after each decision, said in the dialog. */
  effects: Record<Decision, string>
  common: Record<Decision, string[]>
  /** Why "Duyệt" is not available, or null. */
  blocked: string | null
  /** Where the reader can fix what blocks "Duyệt". */
  blockedLink?: ReactNode
  /** What must still be filled in before the chosen decision can be sent, or null. */
  problem?: (reason: string) => string | null
  /** The note may stay empty: `problem` then says when it is needed. */
  noteOptional?: boolean
  /** The result of the chosen decision in one sentence, right above the button. */
  summary?: string | null
  /** Shown above the reason. */
  extra?: ReactNode
  pending: boolean
  /** Why the last try failed, shown in the dialog. */
  error: string | null
  decision: Decision | null
  onDecision: (d: Decision) => void
  onSubmit: (reason: string) => void
  /** The dialog opens: forget the error of an earlier try. */
  onAsk: () => void
}) {
  const [reason, setReason] = useState('')
  const [asking, setAsking] = useState(false)
  const choose = (d: Decision) => {
    if (decision) setReason(withoutCommon(reason, common[decision]))
    setAsking(false)
    onDecision(d)
  }
  const stop = decision === null ? 'Chọn một quyết định.' : decision === 'APPROVE' && blocked ? blocked : (problem?.(reason) ?? (noteOptional ? null : tooShort(reason, LIMITS.staff_reason, 'Ghi chú gửi người bán')))
  return (
    <section className="panel" aria-labelledby="decision-title">
      <form className="form" onSubmit={(e) => { e.preventDefault(); if (!stop) { onAsk(); setAsking(true) } }}>
        <h2 id="decision-title">Quyết định</h2>
        <div className="decide" role="radiogroup" aria-label="Quyết định">
          {CHOICES.map(([v, label]) => (
            <label key={v} className={`${decision === v ? 'on' : ''} ${v === 'APPROVE' && blocked ? 'off' : ''}`}>
              <input type="radio" name="decision" checked={decision === v} disabled={v === 'APPROVE' && !!blocked} onChange={() => choose(v)} aria-describedby={v === 'APPROVE' && blocked ? 'approve-blocked' : undefined} /> {label}
            </label>
          ))}
        </div>
        {blocked && <p className="flag flag-warn" id="approve-blocked">{blocked}{blockedLink && <> {blockedLink}</>}</p>}
        {extra}
        {decision && <ReasonField id="reason" label={noteOptional ? 'Ghi chú chung gửi người bán (không bắt buộc)' : 'Ghi chú gửi người bán (bắt buộc)'} value={reason} onChange={setReason} limit={LIMITS.staff_reason} common={common[decision]} optional={noteOptional} />}
        {summary && !stop && <p className="flag flag-info" role="status"><b>Kết quả:</b> {summary}</p>}
        <WhyClosed id="decision-stop" reason={stop} />
        <button type="submit" className={`btn ${decision === 'REJECT' ? 'btn-danger' : 'btn-primary'}`} disabled={pending || !!stop} aria-describedby="decision-stop">{decision ? labels[decision] : 'Gửi quyết định'}</button>
      </form>
      {asking && decision && (
        <ConfirmDialog title={`${labels[decision]}?`} action={labels[decision]} danger={decision === 'REJECT'} pending={pending} stop={stop} error={error} onConfirm={() => onSubmit(reason.trim())} onClose={() => setAsking(false)}>
          <p>{effects[decision]}</p>
          {summary && <p>{summary}</p>}
          {reason.trim() && <p className="user-text">Ghi chú gửi người bán: {reason.trim()}</p>}
        </ConfirmDialog>
      )}
    </section>
  )
}
