import { type Limit } from '../lib/limits'
import { pickReason } from '../lib/reasons'
import { LimitedText } from './LimitedText'

/** A reason box with a few common reasons to click; the text can be edited afterwards. */
export function ReasonField({ id, label, value, onChange, limit, common, rows = 3, optional }: {
  id: string; label: string; value: string; onChange: (value: string) => void; limit: Limit; common: readonly string[]; rows?: number; optional?: boolean
}) {
  return (
    <div className="reason">
      <div className="reason-common" role="group" aria-label="Lý do thường gặp, bấm để điền">
        {common.map((r) => <button key={r} type="button" className="reason-pick" onClick={() => onChange(pickReason(value, r, common, limit))}>{r}</button>)}
      </div>
      <LimitedText id={id} label={label} value={value} onChange={onChange} limit={limit} rows={rows} optional={optional} />
    </div>
  )
}
