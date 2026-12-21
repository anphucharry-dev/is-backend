import type { ReactNode } from 'react'

/** A labelled form control; `hint` and `error` are tied to the control for screen readers. */
export function Field({ label, htmlFor, hint, error, children }: { label: string; htmlFor: string; hint?: string; error?: string; children: ReactNode }) {
  return (
    <div className="field">
      <label htmlFor={htmlFor}>{label}</label>
      {children}
      {hint && !error && <small className="muted" id={`${htmlFor}-hint`}>{hint}</small>}
      {error && <small className="err text-xs text-red-600" id={`${htmlFor}-err`} role="alert">{error}</small>}
    </div>
  )
}
