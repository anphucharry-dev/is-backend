import { badgeText } from '../lib/badge'

/** The number on a tab: how many items need action now. Nothing at 0; `what` completes the sentence for screen readers. */
export function Badge({ count, what }: { count: number | null | undefined; what: string }) {
  if (!count) return null
  return (
    <span className="badge">
      <span aria-hidden>{badgeText(count)}</span>
      <span className="sr-only">{` (${count} ${what})`}</span>
    </span>
  )
}
