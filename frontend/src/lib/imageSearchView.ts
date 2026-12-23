import type { CatalogItem, ImageSearchOut } from '../api/types'

/** Ask the webcam for a sharp frame: at 640x480 a barcode and small label text are unreadable.
 *  `ideal` never fails on a camera that cannot do it; the browser picks the closest size. */
export const CAMERA_CONSTRAINTS: MediaStreamConstraints = {
  video: { facingMode: 'environment', width: { ideal: 1280 }, height: { ideal: 720 } },
  audio: false,
}

export const MAX_SIMILAR = 8
export const NOTHING_FOUND = 'Không tìm thấy sản phẩm tương tự'

export type Similar = { item: CatalogItem; percent: number }
export type ImageSearchView = { exact: CatalogItem[]; similar: Similar[]; empty: boolean }

/** What the photo search shows: the exact product(s) first ("Đúng sản phẩm này", barcode or label text), then up to
 *  8 look-alike products ("Sản phẩm tương tự") with their similarity in %, never repeating an exact one. */
export function viewOf(data: ImageSearchOut | undefined): ImageSearchView {
  const exact = data?.items ?? []
  const shown = new Set(exact.map((i) => i.product_id))
  const similar = (data?.similar ?? [])
    .filter((s) => !shown.has(s.item.product_id))
    .slice(0, MAX_SIMILAR)
    .map((s) => ({ item: s.item, percent: Math.round(Math.min(1, Math.max(0, s.similarity)) * 100) }))
  return { exact, similar, empty: exact.length === 0 && similar.length === 0 }
}
