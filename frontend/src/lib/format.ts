const money = new Intl.NumberFormat('vi-VN')
/** 32000 -> "32.000đ" */
export const vnd = (amount: number) => `${money.format(amount)}đ`

const parts = new Intl.DateTimeFormat('en-GB', {
  timeZone: 'Asia/Ho_Chi_Minh', day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
})
function pick(date: Date) {
  const p = Object.fromEntries(parts.formatToParts(date).map((x) => [x.type, x.value]))
  return { d: `${p.day}/${p.month}/${p.year}`, t: `${p.hour}:${p.minute}` }
}

/** Times from the API carry +07:00; they are shown as dd/MM/yyyy HH:mm in Vietnam time whatever the browser's zone. */
export const when = (iso: string) => {
  const { d, t } = pick(new Date(iso))
  return `${d} ${t}`
}
/** dd/MM/yyyy; a bare date (no time) is read as a Vietnam calendar day. */
export const day = (iso: string) => pick(/^\d{4}-\d{2}-\d{2}$/.test(iso) ? new Date(`${iso}T00:00:00+07:00`) : new Date(iso)).d

/** A real calendar day (yyyy-MM-dd) of a year somebody can mean; a half typed year such as 0002 is not. */
export const plausibleDay = (iso: string) => /^(20\d{2}|2100)-\d{2}-\d{2}$/.test(iso) && new Date(`${iso}T00:00:00Z`).toJSON()?.slice(0, 10) === iso

/** A bare date before today in Vietnam (a paper that has expired). */
export const isPast = (iso: string | null | undefined) => !!iso && Date.parse(`${iso}T23:59:59+07:00`) < Date.now()

/** Text with accents and case removed, to match item names such as "Hành" whatever the keyboard produced. */
export const fold = (text: string) => text.toLowerCase().normalize('NFD').replace(/\p{Diacritic}/gu, '').replace(/đ/g, 'd').trim()

export const DIET_LABEL: Record<string, string> = {
  VEGAN: 'Thuần chay',
  VEGETARIAN: 'Chay (có trứng/sữa/mật ong)',
}

export const STATUS_LABEL: Record<string, string> = {
  ABSENT: 'Không có',
  MAY_CONTAIN: 'Có thể chứa',
  PRESENT: 'Có',
  UNKNOWN: 'Chưa rõ',
}

export const SORT_LABEL = (hasQuery: boolean): { value: string; label: string }[] => [
  { value: 'relevance', label: hasQuery ? 'Phù hợp nhất' : 'Mới nhất' },
  { value: 'price_asc', label: 'Giá thấp → cao' },
  { value: 'price_desc', label: 'Giá cao → thấp' },
  { value: 'best_selling', label: 'Bán chạy' },
]
