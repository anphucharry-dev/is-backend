/** Shortest and longest texts; the same numbers as app/shared/limits.py (a backend test compares the two files). */
export const LIMITS = {
  complaint: { min: 10, max: 1000 },
  explanation: { min: 10, max: 1000 },
  resolution: { min: 10, max: 1000 },
  order_reason: { min: 3, max: 255 },
  staff_reason: { min: 3, max: 500 },
  refund_reason: { min: 3, max: 255 },
  password: { min: 8, max: 72 },
  pickup_code: { min: 4, max: 40 },
} as const

export type Limit = { min: number; max: number }

/** Characters as the server counts them: without the spaces around the text, an emoji as one. */
export const typed = (value: string) => [...value.trim()].length

/** What is written under the box, from before the first key. */
export function counter(value: string, limit: Limit, count = typed(value), optional = false): string {
  return count < limit.min && !(optional && count === 0) ? `Tối thiểu ${limit.min} ký tự · đã nhập ${count}` : `Đã nhập ${count}/${limit.max} ký tự`
}

/** Why the button is closed because of this box, or null when the text is long enough. */
export function tooShort(value: string, limit: Limit, what: string, count = typed(value)): string | null {
  const left = limit.min - count
  return left > 0 ? `Còn thiếu ${left} ký tự ở ô "${what}".` : null
}
