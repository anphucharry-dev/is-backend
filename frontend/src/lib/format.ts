const money = new Intl.NumberFormat('vi-VN')
export const vnd = (amount: number) => `${money.format(amount)} ₫`

const dateTime = new Intl.DateTimeFormat('vi-VN', {
  timeZone: 'Asia/Ho_Chi_Minh', day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit',
})
const dateOnly = new Intl.DateTimeFormat('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh', day: '2-digit', month: '2-digit', year: 'numeric' })

/** Times from the API carry +07:00; they are shown in Vietnam time whatever the browser's zone. */
export const when = (iso: string) => dateTime.format(new Date(iso))
export const day = (iso: string) => (/^\d{4}-\d{2}-\d{2}$/.test(iso) ? dateOnly.format(new Date(`${iso}T00:00:00+07:00`)) : dateOnly.format(new Date(iso)))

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
