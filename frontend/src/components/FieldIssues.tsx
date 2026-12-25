import { Ban, CircleCheck, FileWarning, Info, MessageSquareText, OctagonX, TriangleAlert } from 'lucide-react'
import { useContext, useState, type ReactNode } from 'react'
import { fieldAnchor, issuesId, SEVERITY_TEXT, summarise, summaryTitle, type SummaryItem } from '../lib/fieldIssues'
import { IssueContext, useFieldIssues } from '../lib/issueContext'

const ICONS = { ERROR: OctagonX, NEEDED: FileWarning, SERIOUS: Ban, WARNING: TriangleAlert, INFO: Info }

/** What is wrong with one field and how to fix it; nothing when the field is fine. All text is shown as plain text. */
export function FieldIssues({ field, className = '' }: { field: string; className?: string }) {
  const { issues, notes, onUse, review } = useFieldIssues(field)
  if (issues.length === 0 && notes.length === 0) return null
  return (
    <ul className={`issues ${className}`} id={issuesId(field)}>
      {notes.map((n) => (
        <li key={n.note} className={n.changed ? 'issue issue-done' : 'issue issue-error'}>
          {n.changed ? <CircleCheck aria-hidden size={16} /> : <MessageSquareText aria-hidden size={16} />}
          <div>
            <p><b>Kiểm duyệt viên:</b> {n.note}</p>
            {n.changed && <p><b>Đã sửa, chờ duyệt lại</b></p>}
          </div>
        </li>
      ))}
      {issues.map((i) => {
        const Icon = ICONS[i.severity]
        const value = i.suggested_value
        return (
          <li key={i.severity + i.message} className={`issue issue-${i.severity.toLowerCase()}`}>
            <Icon aria-hidden size={16} />
            <div>
              <p><b>{SEVERITY_TEXT[i.severity]}:</b> {i.message}</p>
              {!review && <p className="issue-how">{i.suggestion}</p>}
              {value && onUse && (
                <button type="button" className="btn btn-ghost issue-use" onClick={() => onUse(field, value)} aria-label={`Dùng gợi ý cho ${i.label}`}>Dùng gợi ý</button>
              )}
            </div>
          </li>
        )
      })}
    </ul>
  )
}

/** One declared fact on a read-only page, with its issues (and the moderator's note box) under it. */
export function Fact({ field, label, children }: { field: string; label: string; children: ReactNode }) {
  return (
    <>
      <dt>{label}</dt>
      <dd id={fieldAnchor(field)} tabIndex={-1}>
        {children}
        <FieldIssues field={field} />
        <NoteEditor field={field} label={label} />
      </dd>
    </>
  )
}

/** Moderator: a short note to the seller next to one field. Shown only while the version waits for a decision. */
export function NoteEditor({ field, label }: { field: string; label: string }) {
  const { drafts, onDraft } = useContext(IssueContext)
  const [opened, setOpened] = useState(false)
  if (!drafts || !onDraft) return null
  const id = `${fieldAnchor(field)}-note`
  if (!opened && drafts[field] === undefined)
    return <button type="button" className="linklike note-add" onClick={() => setOpened(true)} aria-label={`Ghi chú cho ${label}`}>Ghi chú</button>
  return (
    <div className="note-box">
      <label htmlFor={id}>Ghi chú cho người bán: {label}</label>
      <textarea id={id} rows={2} maxLength={300} autoFocus={opened} value={drafts[field] ?? ''} onChange={(e) => onDraft(field, e.target.value)} />
      <button type="button" className="linklike" onClick={() => { onDraft(field, null); setOpened(false) }}>Bỏ ghi chú</button>
    </div>
  )
}

function jumpTo(field: string) {
  const place = document.getElementById(fieldAnchor(field))
  if (!place) return
  place.scrollIntoView({ block: 'center' })
  const input = place.querySelector<HTMLElement>('input:not([disabled]), select:not([disabled]), textarea:not([disabled])')
  ;(input ?? place).focus({ preventScroll: true })
}

function Lines({ title, items }: { title?: string; items: SummaryItem[] }) {
  if (items.length === 0) return null
  return (
    <>
      {title && <h3>{title}</h3>}
      <ul className="issue-links">
        {items.map((i) => (<li key={i.field}><button type="button" className="linklike" onClick={() => jumpTo(i.field)}>{i.label}</button>: {i.text}</li>))}
      </ul>
    </>
  )
}

/** Top of the page: how many fields still need work; each line jumps to its field. */
export function IssueSummary({ title }: { title?: string }) {
  const { issues, notes } = useContext(IssueContext)
  const s = summarise(issues, notes)
  if (s.fix.length + s.serious.length + s.look.length + s.waiting.length === 0) return null
  return (
    <section className="panel issue-summary" aria-labelledby="issue-title">
      <h2 id="issue-title" role="status">
        {s.fix.length + s.serious.length > 0 ? <OctagonX aria-hidden size={18} /> : <CircleCheck aria-hidden size={18} />} {title ? `${title}: ` : ''}{summaryTitle(s)}
      </h2>
      <Lines items={s.fix} />
      <Lines title="Cảnh báo mạnh (không chặn nộp)" items={s.serious} />
      <Lines title="Nên kiểm tra lại (không chặn nộp)" items={s.look} />
      <Lines title="Đang chờ kiểm duyệt viên" items={s.waiting} />
    </section>
  )
}
