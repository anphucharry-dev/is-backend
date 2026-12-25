/** Which colour and sign a status gets in the staff area. A status that is not listed looks neutral, never green. */
export type Tone = 'ok' | 'wait' | 'bad' | 'ended'

export const SHOP_TONE: Record<string, Tone> = { ACTIVE: 'ok', TEMP_SUSPENDED: 'wait', PENDING: 'wait', NEED_MORE: 'wait', SUSPENDED: 'bad', REJECTED: 'bad' }
/** In force means that something is blocked. */
export const MEASURE_TONE: Record<string, Tone> = { PROPOSED: 'wait', ESCALATED: 'wait', APPLIED: 'bad', REJECTED: 'ended', LIFTED: 'ended' }
export const REFUND_TONE: Record<string, Tone> = { UNDER_REVIEW: 'wait', ESCALATED: 'wait', APPROVED: 'wait', COMPLETED: 'ok', REJECTED: 'ended', FAILED: 'bad' }
