import { createContext, useContext } from 'react'
import type { FieldIssue, FieldNote } from '../api/types'

/** The issues and moderator's notes of the version on the page; every field shows its own (components/FieldIssues). */
export type IssueState = {
  issues: readonly FieldIssue[]
  notes: readonly FieldNote[]
  /** Puts a suggested value into the form. Without it (read-only pages) no button is offered. */
  onUse?: (field: string, value: string) => void
  /** The moderator reads: what the shop is told to do is left out. */
  review?: boolean
  /** Moderator only: the notes being written, by field. */
  drafts?: Record<string, string>
  onDraft?: (field: string, note: string | null) => void
}
export const IssueContext = createContext<IssueState>({ issues: [], notes: [] })

export function useFieldIssues(field: string | undefined) {
  const { issues, notes, ...rest } = useContext(IssueContext)
  return { ...rest, issues: issues.filter((i) => i.field === field), notes: notes.filter((n) => n.field === field) }
}
