import { typed, type Limit } from './limits'

/** Another choice was made. The common reasons of the old one go, so words meant for colleagues never slip into a text the
 *  buyer or the shop reads; what the person typed stays. */
export function withoutCommon(text: string, common: readonly string[]): string {
  let left = text.trim()
  for (;;) {
    const last = common.find((r) => left === r || (left.endsWith(` ${r}`) && /[.!?…]$/.test(left.slice(0, -r.length).trimEnd())))
    if (!last) return left === text.trim() ? text : left
    left = left.slice(0, -last.length).trimEnd()
  }
}

/** A common reason was clicked. It replaces an empty box or another common reason; words the person typed stay, and the
 *  reason is added after them while it fits. */
export function pickReason(current: string, chosen: string, common: readonly string[], limit: Limit): string {
  const text = current.trim()
  if (!text || common.includes(text)) return chosen
  if (text.includes(chosen)) return current
  const both = `${text}${/[.!?…]$/.test(text) ? '' : '.'} ${chosen}`
  return typed(both) <= limit.max ? both : current
}
