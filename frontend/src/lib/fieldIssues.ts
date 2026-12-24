import type { FieldIssue, FieldNote } from '../api/types'

/** Where a field stands on the page: the summary jumps to this id. */
export const fieldAnchor = (field: string) => `f-${field.replace(':', '-')}`
export const issuesId = (field: string) => `${fieldAnchor(field)}-issues`

export const SEVERITY_TEXT: Record<FieldIssue['severity'], string> = {
  ERROR: 'Lỗi, chưa nộp được',
  NEEDED: 'Cần bổ sung trước khi được duyệt',
  SERIOUS: 'Cảnh báo mạnh',
  WARNING: 'Nên kiểm tra lại',
  INFO: 'Chưa đọc được ảnh',
}

export type SummaryItem = { field: string; label: string; text: string }
export type IssueSummaryData = {
  /** What the seller has to put right: refused by the rules, missing papers, moderator's notes not handled yet. */
  fix: SummaryItem[]
  /** Words for meat, fish and the like: never blocking, but shown before everything that is only worth a look. */
  serious: SummaryItem[]
  /** Worth a look, never blocking. */
  look: SummaryItem[]
  /** Waiting for the moderator: papers being checked, and notes the seller has already acted on. */
  waiting: SummaryItem[]
}

/** One line per field; a field is listed once, under its most urgent heading. A photo that could not be read is not listed. */
export function summarise(issues: readonly FieldIssue[], notes: readonly FieldNote[]): IssueSummaryData {
  const taken = new Set<string>()
  const once = (items: SummaryItem[]) => items.filter((i) => !taken.has(i.field) && taken.add(i.field))
  const of = (keep: (i: FieldIssue) => boolean) => issues.filter(keep).map((i) => ({ field: i.field, label: i.label, text: i.message }))
  const noted = (changed: boolean, text: (n: FieldNote) => string) => notes.filter((n) => n.changed === changed).map((n) => ({ field: n.field, label: n.label, text: text(n) }))
  const serious = of((i) => i.severity === 'SERIOUS')
  const fix = once([
    ...of((i) => i.severity === 'ERROR'),
    ...noted(false, (n) => `Kiểm duyệt viên: ${n.note}`),
    ...of((i) => i.severity === 'NEEDED' && !i.waiting),
  ])
  const look = once(of((i) => i.severity === 'WARNING'))
  const waiting = once([...of((i) => i.waiting), ...noted(true, () => 'Đã sửa, chờ duyệt lại')])
  return { fix, serious, look, waiting }
}

export const summaryTitle = (s: IssueSummaryData) =>
  (s.serious.length > 0 ? 'Có từ chỉ nguyên liệu không chay. ' : '') +
  (s.fix.length > 0 ? `Còn ${s.fix.length} mục cần sửa` : 'Không còn mục nào phải sửa') + (s.look.length > 0 ? `, ${s.look.length} mục nên kiểm tra lại` : '')

/** Why the draft cannot be submitted now, or null. The server checks again. */
export function submitBlocked(issues: readonly FieldIssue[], unsaved: boolean): string | null {
  const errors = new Set(issues.filter((i) => i.severity === 'ERROR').map((i) => i.field)).size
  if (errors > 0) return `Chưa nộp được: còn ${errors} mục bị lỗi (màu đỏ, ghi “${SEVERITY_TEXT.ERROR}”).`
  return unsaved ? 'Bạn có thay đổi chưa lưu. Bấm “Lưu bản khai báo” trước khi nộp.' : null
}

/** Moderator's notes ready to send: trimmed, empty ones left out. */
export const notesToSend = (notes: Record<string, string>) =>
  Object.entries(notes).map(([field, note]) => ({ field, note: note.trim() })).filter((n) => n.note)
