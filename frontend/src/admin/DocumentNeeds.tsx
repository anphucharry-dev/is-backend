import type { DocumentNeed } from '../api/types'
import { NEED_TEXT } from '../lib/reviewView'

/** The mandatory papers that still block approval: which case each one is, and the next step. */
export function DocumentNeeds({ needs }: { needs: DocumentNeed[] }) {
  if (needs.length === 0) return null
  return (
    <div className="flag flag-warn" role="status">
      <b>Giấy tờ bắt buộc chưa đạt:</b>
      <ul className="plain">
        {needs.map((n) => (
          <li key={n.doc_type_id}>
            {n.type_name}: <b>{NEED_TEXT[n.state].label}</b>. {NEED_TEXT[n.state].next}
          </li>
        ))}
      </ul>
    </div>
  )
}
