import type { DocumentNeed } from '../api/types'

/** Why a mandatory paper blocks approval, and what the moderator does next. */
export const NEED_TEXT: Record<DocumentNeed['state'], { label: string; next: string }> = {
  UNCHECKED: { label: 'chưa kiểm tra', next: 'Mở tệp, đối chiếu rồi chọn Hợp lệ hoặc Không hợp lệ ở mục giấy tờ.' },
  INVALID: { label: 'không hợp lệ', next: 'Chọn Yêu cầu bổ sung để người bán nộp giấy khác.' },
  EXPIRED: { label: 'hết hạn', next: 'Chọn Yêu cầu bổ sung để người bán nộp giấy còn hạn.' },
  NOT_SUBMITTED: { label: 'chưa nộp', next: 'Chọn Yêu cầu bổ sung để người bán nộp giấy này.' },
}

export type ScopeChoice = 'GRANTED' | 'REFUSED'

/** Why "Duyệt" cannot be chosen now; null when it can. */
export function approveBlocked(needs: DocumentNeed[]): string | null {
  if (needs.length === 0) return null
  return `Chưa duyệt được: ${needs.map((n) => `${n.type_name} (${NEED_TEXT[n.state].label})`).join('; ')}.`
}

/** What is still wrong with the choice of categories; null when the decision can be sent. */
export function scopesProblem(ids: number[], chosen: Record<number, ScopeChoice | undefined>): string | null {
  const open = ids.filter((id) => !chosen[id]).length
  if (open > 0) return `Còn ${open} nhóm hàng chưa chọn Cấp hoặc Từ chối.`
  if (!ids.some((id) => chosen[id] === 'GRANTED')) return 'Duyệt hồ sơ cần cấp ít nhất một nhóm hàng. Nếu không cấp nhóm nào, hãy chọn Từ chối hồ sơ.'
  return null
}

/** The moderator's table: what the label photos say about one avoid item, from the same reading as the seller's messages. */
export function labelReading(a: { label_reading: string; label_words: string[] }): string {
  const words = a.label_words.map((w) => `“${w}”`).join(', ')
  if (a.label_reading === 'SEEN') return `Nhãn có ghi ${words}`
  if (a.label_reading === 'MAY_CONTAIN') return `Nhãn ghi có thể chứa ${words}`
  return a.label_reading === 'UNREAD' ? 'Không đọc được nhãn' : 'Không thấy trên nhãn'
}
