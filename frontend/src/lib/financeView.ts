/** Dates, comparisons and bar geometry of the shop's financial report. No React here. */
export const PRESETS = [7, 30, 90]

const DAY = 86_400_000
/** Today's calendar day in Vietnam, whatever the browser's zone. */
export const todayVn = (now = new Date()) => new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Ho_Chi_Minh' }).format(now)
export const addDays = (iso: string, n: number) => new Date(Date.parse(`${iso}T00:00:00Z`) + n * DAY).toISOString().slice(0, 10)
export const lastDays = (n: number, today = todayVn()) => ({ from: addDays(today, 1 - n), to: today })

/** Why these dates cannot be shown, or null. */
export function rangeProblem(from: string, to: string, today = todayVn()): string | null {
  if (!from || !to) return 'Chọn đủ ngày bắt đầu và ngày kết thúc.'
  if (from > to) return 'Ngày bắt đầu phải trước hoặc trùng ngày kết thúc.'
  if (to > today) return 'Ngày kết thúc không được sau hôm nay.'
  if ((Date.parse(to) - Date.parse(from)) / DAY + 1 > 366) return 'Chọn tối đa 366 ngày.'
  return null
}

/** The change against the period before, in words. `points` compares two rates. */
export function change(now: number | null, before: number | null, points = false): { text: string; up: boolean | null } {
  if (now === null || before === null) return { text: 'Kỳ trước chưa có dữ liệu', up: null }
  if (now === before) return { text: 'Bằng kỳ trước', up: null }
  const sign = now > before ? '+' : '−'
  if (points) return { text: `${sign}${(Math.abs(now - before) * 100).toLocaleString('vi-VN', { maximumFractionDigits: 1 })} điểm % so với kỳ trước`, up: now > before }
  if (before <= 0) return { text: before === 0 ? 'Kỳ trước bằng 0' : 'Kỳ trước âm', up: now > before }
  return { text: `${sign}${(Math.abs(now - before) / before * 100).toLocaleString('vi-VN', { maximumFractionDigits: 1 })}% so với kỳ trước`, up: now > before }
}

/** Round axis values that hold every figure and always show 0. */
export function axis(values: number[]): number[] {
  const top = Math.max(0, ...values), low = Math.min(0, ...values)
  const raw = (top - low || 1) / 4
  const p = 10 ** Math.floor(Math.log10(raw))
  const step = Math.max(1, [1, 2, 5, 10].map((m) => m * p).find((s) => s >= raw)!)
  const ticks: number[] = []
  for (let v = Math.floor(low / step) * step; v < top + step; v += step) ticks.push(v)
  if (ticks.length === 1) ticks.push(step)
  return ticks
}

/** 1250000 -> "1,25 tr", 45000 -> "45 k": axis labels only. */
export function short(n: number): string {
  const f = (x: number) => x.toLocaleString('vi-VN', { maximumFractionDigits: 2 })
  const a = Math.abs(n)
  return a >= 1e6 ? `${f(n / 1e6)} tr` : a >= 1e3 ? `${f(n / 1e3)} k` : f(n)
}
