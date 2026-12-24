import { cloneElement, isValidElement, type ReactElement, type ReactNode } from 'react'
import { fieldAnchor, issuesId } from '../lib/fieldIssues'
import { useFieldIssues } from '../lib/issueContext'
import { FieldIssues } from './FieldIssues'

type Described = { 'aria-describedby'?: string; 'aria-invalid'?: boolean }

/** A labelled form control; `hint`, `error` and the issues of the field called `name` are tied to the control for
 *  screen readers. */
export function Field({ label, htmlFor, hint, error, name, children }: { label: string; htmlFor: string; hint?: string; error?: string; name?: string; children: ReactNode }) {
  const { issues, notes } = useFieldIssues(name)
  const listed = issues.length + notes.length > 0
  const ids = [hint && !error && `${htmlFor}-hint`, error && `${htmlFor}-err`, name && listed && issuesId(name)].filter(Boolean).join(' ')
  const wrong = !!error || issues.some((i) => i.severity === 'ERROR') || notes.some((n) => !n.changed)
  const control = isValidElement(children) && ids ? cloneElement(children as ReactElement<Described>, { 'aria-describedby': ids, ...(wrong ? { 'aria-invalid': true } : {}) }) : children
  return (
    <div className="field" id={name && fieldAnchor(name)} tabIndex={name ? -1 : undefined}>
      <label htmlFor={htmlFor}>{label}</label>
      {control}
      {hint && !error && <small className="muted" id={`${htmlFor}-hint`}>{hint}</small>}
      {error && <small className="err text-xs text-red-600" id={`${htmlFor}-err`} role="alert">{error}</small>}
      {name && <FieldIssues field={name} />}
    </div>
  )
}
