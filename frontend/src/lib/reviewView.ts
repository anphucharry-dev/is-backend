import type { ApplicationDetailOut, DocumentNeed } from '../api/types'
import { LIMITS, tooShort } from './limits'

/** Why a mandatory paper blocks approval, and what the moderator does next. */
export const NEED_TEXT: Record<DocumentNeed['state'], { label: string; next: string }> = {
  UNCHECKED: { label: 'chưa kiểm tra', next: 'Mở tệp, đối chiếu rồi chọn Hợp lệ hoặc Không hợp lệ ở mục giấy tờ.' },
  INVALID: { label: 'không hợp lệ', next: 'Chọn Yêu cầu bổ sung để người bán nộp giấy khác.' },
  EXPIRED: { label: 'hết hạn', next: 'Chọn Yêu cầu bổ sung để người bán nộp giấy còn hạn.' },
  NOT_SUBMITTED: { label: 'chưa nộp', next: 'Chọn Yêu cầu bổ sung để người bán nộp giấy này.' },
}

export type ScopeChoice = 'GRANTED' | 'REFUSED'

/** Why "Duyệt" cannot be chosen now; null when it can. */
export function applicationBlocked(a: Pick<ApplicationDetailOut, 'document_needs' | 'tax_code_owner'>): string | null {
  const papers = approveBlocked(a.document_needs)
  if (!a.tax_code_owner) return papers
  return `Chưa duyệt được: mã số thuế đã thuộc về cửa hàng ${a.tax_code_owner.shop_name}.${papers ? papers.replace('Chưa duyệt được:', ' Giấy tờ:') : ''}`
}

export function approveBlocked(needs: DocumentNeed[]): string | null {
  if (needs.length === 0) return null
  return `Chưa duyệt được: ${needs.map((n) => `${n.type_name} (${NEED_TEXT[n.state].label})`).join('; ')}.`
}

/** Where the result of a check stands on the page. */
export const paperId = (document_id: number) => `paper-${document_id}`

type Paper = Pick<ApplicationDetailOut['documents'][number], 'application_id' | 'doc_type_id' | 'check_status'>
/** The papers of a later round: those it brought first, then older ones that nobody has checked or that still block the approval; the rest can stay closed. */
export function papersOf<T extends Paper>(documents: T[], application: number, needs: Pick<DocumentNeed, 'doc_type_id'>[]): { shown: T[]; older: T[] } {
  const fresh = documents.filter((d) => d.application_id === application)
  const open = (d: T) => d.check_status === 'UNCHECKED' || (needs.some((n) => n.doc_type_id === d.doc_type_id) && !fresh.some((f) => f.doc_type_id === d.doc_type_id))
  const before = documents.filter((d) => d.application_id !== application)
  return { shown: [...fresh, ...before.filter(open)], older: before.filter((d) => !open(d)) }
}

type Decision = 'APPROVE' | 'REQUEST_MORE' | 'REJECT'
export type Choices = Record<number, { status?: ScopeChoice; reason: string }>
type Named = { category_id: number; category_name: string }

/** The categories this round really asks for: what the shop already sells in needs no decision. */
export const asked = (a: Pick<ApplicationDetailOut, 'scopes' | 'held_categories'>): Named[] =>
  a.scopes.filter((s) => !a.held_categories.some((h) => h.category_id === s.category_id))

/** What still has to be filled in before the decision can be sent; null when it can. The server checks the same rules. */
export function decisionProblem(decision: Decision, categories: Named[], chosen: Choices, holds: boolean, note: string): string | null {
  const refused = categories.filter((c) => chosen[c.category_id]?.status === 'REFUSED')
  if (decision === 'APPROVE') {
    const open = categories.filter((c) => !chosen[c.category_id]?.status).length
    if (open > 0) return `Còn ${open} nhóm hàng chưa chọn Cấp hoặc Chưa cấp.`
    if (!holds && refused.length === categories.length) return 'Duyệt hồ sơ cần cấp ít nhất một nhóm hàng. Nếu không cấp nhóm nào, hãy chọn Yêu cầu bổ sung hoặc Từ chối.'
  }
  for (const c of refused) {
    const short = tooShort(chosen[c.category_id].reason, LIMITS.staff_reason, `Lý do chưa cấp ${c.category_name}`)
    if (short) return short
  }
  if (!note.trim()) return decision === 'APPROVE' || refused.length > 0 ? null : 'Nhập ghi chú gửi người bán, hoặc chọn Chưa cấp và ghi lý do ở ít nhất một nhóm hàng.'
  return tooShort(note, LIMITS.staff_reason, 'Ghi chú chung gửi người bán')
}

const HEAD: Record<Decision, string> = { APPROVE: 'Duyệt hồ sơ', REQUEST_MORE: 'Yêu cầu bổ sung hồ sơ', REJECT: 'Từ chối hồ sơ' }
/** The result in one sentence, the same as app/modules/sellers/decision_text.py stores when there is no general note. */
export function decisionSentence(decision: Decision, granted: string[], refused: string[], kept: string[]): string {
  const all: [string, string[]][] = decision === 'APPROVE' ? [['cấp', granted], ['chưa cấp', refused], ['giữ nguyên', kept]] : [['chưa cấp', refused]]
  const parts = all.filter(([, names]) => names.length > 0)
  const text = `${HEAD[decision]}${parts.length ? `: ${parts.map(([verb, names]) => `${verb} ${names.join(', ')}`).join('; ')}` : ''}.`
  return text.length <= 500 ? text : `${HEAD[decision]}: ${parts.map(([verb, names]) => `${verb} ${names.length} nhóm hàng`).join('; ')}.`
}

/** The moderator's table: what the label photos say about one avoid item, from the same reading as the seller's messages. */
export function labelReading(a: { label_reading: string; label_words: string[] }): string {
  const words = a.label_words.map((w) => `“${w}”`).join(', ')
  if (a.label_reading === 'SEEN') return `Nhãn có ghi ${words}`
  if (a.label_reading === 'MAY_CONTAIN') return `Nhãn ghi có thể chứa ${words}`
  return a.label_reading === 'UNREAD' ? 'Không đọc được nhãn' : 'Không thấy trên nhãn'
}
