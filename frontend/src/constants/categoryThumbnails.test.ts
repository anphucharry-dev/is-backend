import { describe, expect, it } from 'vitest'
import catalog from '../../../docs/demo-data/demo_catalog.json'
import photos from '../../../docs/demo-data/product_photos.json'
import { CATEGORY_IDS, DIET_MENU_ITEMS } from './catalogMenu'
import { CATEGORY_THUMBNAILS, categoryMenuId, thumbnailFor } from './categoryThumbnails'

// The exported pictures as data URLs (no Node types in this project), keyed like "/img/categories/p01.webp".
const files = Object.fromEntries(
  Object.entries(
    import.meta.glob<string>('../../public/img/categories/*.webp', { query: '?inline', import: 'default', eager: true }),
  ).map(([path, url]) => [path.replace('../../public', ''), url]),
)

const menuIds = [
  ...DIET_MENU_ITEMS.flatMap((item) => [item.id, ...(item.children ?? []).map((sub) => sub.id)]),
  ...CATEGORY_IDS.map(categoryMenuId),
]

interface Photo { key: string; licence?: string; pexels_id?: number }
interface Product { key: string; expected_review: string }

function bytesOf(dataUrl: string): Uint8Array {
  return Uint8Array.from(atob(dataUrl.slice(dataUrl.indexOf(',') + 1)), (c) => c.charCodeAt(0))
}

function webpSize(file: Uint8Array): { width: number; height: number } {
  const text = (from: number) => String.fromCharCode(...file.slice(from, from + 4))
  const view = new DataView(file.buffer)
  const u24 = (at: number) => file[at] | (file[at + 1] << 8) | (file[at + 2] << 16)
  expect(text(0)).toBe('RIFF')
  expect(text(8)).toBe('WEBP')
  const chunk = text(12)
  if (chunk === 'VP8 ') return { width: view.getUint16(26, true) & 0x3fff, height: view.getUint16(28, true) & 0x3fff }
  if (chunk === 'VP8X') return { width: 1 + u24(24), height: 1 + u24(27) }
  const bits = view.getUint32(21, true) // VP8L
  return { width: 1 + (bits & 0x3fff), height: 1 + ((bits >> 14) & 0x3fff) }
}

describe('category thumbnails', () => {
  it('only names menu entries that exist', () => {
    for (const id of Object.keys(CATEGORY_THUMBNAILS)) expect(menuIds).toContain(id)
  })

  it('gives every diet group and product group a picture', () => {
    expect(menuIds.filter((id) => thumbnailFor(id) === null)).toEqual([])
  })

  it('returns null (leaf icon) for an entry without a picture', () => {
    expect(thumbnailFor('no-such-entry')).toBeNull()
  })

  it('points every entry at a small square WebP', () => {
    for (const [id, { file: name }] of Object.entries(CATEGORY_THUMBNAILS)) {
      const src = thumbnailFor(id)
      expect(src).toBe(`/img/categories/${name}.webp`)
      expect(files[src as string], `${src} was not exported`).toBeTruthy()
      const file = bytesOf(files[src as string])
      expect(file.length, `${src} is over 15 KB`).toBeLessThan(15 * 1024)
      expect(webpSize(file)).toEqual({ width: 96, height: 96 })
    }
  })

  it('uses group-supplied pictures only for the three entries the group chose', () => {
    const group = Object.entries(CATEGORY_THUMBNAILS).filter(([, t]) => t.source === 'group-supplied').map(([id]) => id)
    expect(group.sort()).toEqual(['ovo', 'ovo-lacto', 'vegan-all'])
  })

  it('takes every other picture from an approved demo product with a recorded source', () => {
    for (const { file: key, source } of Object.values(CATEGORY_THUMBNAILS)) {
      if (source !== 'demo-product') continue
      expect((catalog.products as Product[]).find((p) => p.key === key)?.expected_review, key).toBe('APPROVED')
      const photo = (photos as Photo[]).find((p) => p.key === key)
      expect(photo?.pexels_id ?? photo?.licence, `${key} has no recorded source`).toBeTruthy()
    }
  })
})
