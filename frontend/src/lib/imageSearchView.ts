import type { CatalogItem, ImageSearchOut } from '../api/types'

/** Ask the webcam for a sharp frame: at 640x480 a barcode and small label text are unreadable.
 *  `ideal` never fails on a camera that cannot do it; the browser picks the closest size. */
export const CAMERA_CONSTRAINTS: MediaStreamConstraints = {
  video: { facingMode: 'environment', width: { ideal: 1280 }, height: { ideal: 720 } },
  audio: false,
}

export const MAX_CANDIDATES = 3

export type Candidate = { item: CatalogItem; percent: number | null }

/** VISUAL results are guesses: the closest products (at most 3), each with how alike it looks in %.
 *  Other kinds of match (barcode, label text) are exact and are shown as ordinary cards. */
export function candidatesOf(data: ImageSearchOut | undefined): Candidate[] {
  if (!data || data.matched_by !== 'VISUAL') return []
  const scores = data.scores ?? []
  return data.items.slice(0, MAX_CANDIDATES).map((item, i) => ({
    item,
    percent: typeof scores[i] === 'number' ? Math.round(Math.min(1, Math.max(0, scores[i])) * 100) : null,
  }))
}
