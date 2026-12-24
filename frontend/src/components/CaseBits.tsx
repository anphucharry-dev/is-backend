import { openEvidence } from '../api/buyer'
import { useToast } from './Toast'
import { vnd, when } from '../lib/format'
import { refundStatus } from '../lib/labels'

/** Evidence files of a complaint; `by` names the sender as the reader sees them. `open` when they are read elsewhere than on the page of the case. */
export function EvidenceList({ files, token, by, open = openEvidence }: { open?: (id: number, token: string | null) => Promise<void>; files: { evidence_id: number; submitted_by: string; uploaded_at: string }[]; token: string | null; by: (who: string) => string }) {
  const toast = useToast()
  if (files.length === 0) return <p className="muted">Chưa có tệp nào.</p>
  return (
    <ul className="plain">
      {files.map((f) => (
        <li key={f.evidence_id}>
          <button type="button" className="linklike" onClick={() => open(f.evidence_id, token).catch(() => toast('Không mở được tệp.', 'error'))}>Tệp #{f.evidence_id}</button>{' '}
          <span className="muted">{by(f.submitted_by)} · {when(f.uploaded_at)}</span>
        </li>
      ))}
    </ul>
  )
}

/** Refunds of a complaint, read only (buyer and shop). */
export function RefundLines({ refunds }: { refunds: { refund_id: number; amount: number; status: string; opened_at: string }[] }) {
  if (refunds.length === 0) return null
  return (
    <ul className="plain">
      {refunds.map((r) => (
        <li key={r.refund_id} className="order-head"><span>Hoàn tiền <b>{vnd(r.amount)}</b> <span className="muted">· {when(r.opened_at)}</span></span><span className="status">{refundStatus(r.status)}</span></li>
      ))}
    </ul>
  )
}
