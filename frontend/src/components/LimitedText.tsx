import { counter, type Limit } from '../lib/limits'

/** The line under a box that has a shortest length: said before typing, then counted live. */
export function Count({ id, value, limit, count, optional }: { id: string; value: string; limit: Limit; count?: number; optional?: boolean }) {
  return <small className="muted" id={id}>{counter(value, limit, count, optional)}</small>
}

/** A labelled text box with a shortest and a longest length. */
export function LimitedText({ id, label, value, onChange, limit, rows = 3, hint, placeholder, optional }: {
  id: string
  label: string
  value: string
  onChange: (value: string) => void
  limit: Limit
  rows?: number
  hint?: string
  placeholder?: string
  optional?: boolean
}) {
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <textarea id={id} rows={rows} value={value} onChange={(e) => onChange(e.target.value)} required={!optional} maxLength={limit.max} placeholder={placeholder}
        aria-describedby={`${hint ? `${id}-hint ` : ''}${id}-count`} />
      {hint && <small className="muted" id={`${id}-hint`}>{hint}</small>}
      <Count id={`${id}-count`} value={value} limit={limit} optional={optional} />
    </div>
  )
}

/** Why the button next to it is closed. Point the button at it with aria-describedby={id}. */
export function WhyClosed({ id, reason }: { id: string; reason: string | null | undefined | false }) {
  return reason ? <p className="muted why-closed" id={id}>{reason}</p> : null
}
