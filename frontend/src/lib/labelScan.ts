import type { LabelScanOut } from '../api/types'
import type { VersionValues } from '../seller/VersionForm'

/** Text fields a scan can fill, with the label shown to the seller. */
export const SCAN_FIELDS = {
  product_name: 'Tên sản phẩm', brand: 'Thương hiệu', manufacturer: 'Nhà sản xuất', origin: 'Xuất xứ', pack_size: 'Quy cách đóng gói', barcode: 'Mã vạch',
  diet_type: 'Loại chay', ingredients_text: 'Thành phần', warnings_text: 'Cảnh báo', storage_instructions: 'Hướng dẫn bảo quản',
} as const
export type ScanField = keyof typeof SCAN_FIELDS
export const fieldKey = (k: ScanField): string => k
export const avoidKey = (id: number): string => `avoid-${id}`

/** A value read from the label that differs from what the seller already entered: the seller chooses. */
export type Conflict = { key: string; label: string; current: string; scanned: string }
export type ScanResult = { values: VersionValues; suggested: string[]; conflicts: Conflict[]; unread: string[] }

const same = (a: string, b: string) => a.trim().replace(/\s+/g, ' ').toLocaleLowerCase('vi') === b.trim().replace(/\s+/g, ' ').toLocaleLowerCase('vi')

/** Put the scan into the form. Only fields the seller has not touched are filled; anything else that differs becomes a conflict. */
export function applyScan(values: VersionValues, touched: ReadonlySet<string>, scan: LabelScanOut): ScanResult {
  const next: VersionValues = { ...values, avoid_statuses: [...values.avoid_statuses] }
  const suggested: string[] = []
  const conflicts: Conflict[] = []
  for (const key of Object.keys(SCAN_FIELDS) as ScanField[]) {
    const scanned = scan.fields[key]?.value
    if (!scanned) continue
    const current = values[key]
    if (same(current, scanned)) continue
    // The diet select always has a value, so only a choice made by the seller counts as an answer.
    const free = key === 'diet_type' ? !touched.has(key) : current.trim() === ''
    if (!free) conflicts.push({ key, label: SCAN_FIELDS[key], current, scanned })
    else if (key === 'diet_type') next.diet_type = scanned === 'VEGAN' ? 'VEGAN' : 'VEGETARIAN'
    else next[key] = scanned
    if (free) suggested.push(key)
  }
  for (const a of scan.avoid_items) {
    if (a.status === 'UNKNOWN') continue
    const key = avoidKey(a.avoid_item_id)
    const current = values.avoid_statuses.find((x) => x.avoid_item_id === a.avoid_item_id)?.status ?? 'UNKNOWN'
    if (current === a.status) continue
    if (current !== 'UNKNOWN' || touched.has(key)) conflicts.push({ key, label: a.item_name, current, scanned: a.status })
    else {
      next.avoid_statuses = [...next.avoid_statuses.filter((x) => x.avoid_item_id !== a.avoid_item_id), { avoid_item_id: a.avoid_item_id, status: a.status }]
      suggested.push(key)
    }
  }
  const unread = scan.unread.filter((k): k is ScanField => k in SCAN_FIELDS && !(k !== 'diet_type' && values[k as ScanField].trim())).map((k) => SCAN_FIELDS[k])
  return { values: next, suggested, conflicts, unread }
}

/** The seller chose the label's value for one conflict. */
export function takeScanned(values: VersionValues, c: Conflict): VersionValues {
  if (c.key.startsWith('avoid-')) {
    const id = Number(c.key.slice('avoid-'.length))
    return { ...values, avoid_statuses: [...values.avoid_statuses.filter((x) => x.avoid_item_id !== id), { avoid_item_id: id, status: c.scanned }] }
  }
  return { ...values, [c.key]: c.scanned }
}
