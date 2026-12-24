import { Ban, CheckCircle2, CircleSlash, Clock } from 'lucide-react'
import { measureState, refundStatus, shopStatus } from '../lib/labels'
import { MEASURE_TONE, REFUND_TONE, SHOP_TONE, type Tone } from '../lib/statusTone'

const LOOK = { ok: [CheckCircle2, ''], wait: [Clock, 'status-wait'], bad: [Ban, 'status-cancelled'], ended: [CircleSlash, 'status-ended'] } as const

/** A status in words, colour and sign, so it can be told without seeing the colour. */
function Mark({ tone = 'ended', label }: { tone?: Tone; label: string }) {
  const [Icon, look] = LOOK[tone]
  return <span className={`status status-mark ${look}`}><Icon size={16} aria-hidden /> {label}</span>
}

export const ShopStatus = ({ status }: { status: string }) => <Mark tone={SHOP_TONE[status]} label={shopStatus(status)} />
export const MeasureStatus = ({ status }: { status: string }) => <Mark tone={MEASURE_TONE[status]} label={measureState(status)} />
export const RefundStatus = ({ status }: { status: string }) => <Mark tone={REFUND_TONE[status]} label={refundStatus(status)} />
