import { describe, expect, it } from 'vitest'
import type { BlogPostOut } from '../api/types'
import fixture from './recipePost.fixture.md?raw'
import { filterTags, parseRecipe } from './recipePost'

// recipePost.fixture.md is exactly what GET /blog/posts serves for the first demo recipe
// (tests/integration/test_demo_loader.py checks that), so this test follows the loader's format.
const post = (content: string, extra: Partial<BlogPostOut> = {}): BlogPostOut => ({
  post_id: 1, slug: 'dau-hu-sot-ca-chua', title: 'Đậu hũ sốt cà chua', summary: 'Tóm tắt', content, category: 'RECIPE',
  cover_image_url: '/blogs/dau-hu-sot-ca-chua.jpg', author_staff_id: 1, status: 'PUBLISHED',
  published_at: '2026-12-22T10:00:00+07:00', created_at: '2026-12-22T10:00:00+07:00', updated_at: '2026-12-22T10:00:00+07:00',
  ...extra,
})

describe('parseRecipe', () => {
  const r = parseRecipe(post(fixture))

  it('reads the facts block under the subtitle', () => {
    expect(r.subtitle).toBe('Món chay “nhập môn” ai cũng nấu được')
    expect([r.cookTime, r.difficulty, r.servings]).toEqual(['20 phút', 'Dễ', '2 người'])
    expect(r.tags).toEqual(['Dễ cho người mới', 'Món khô', 'Nhanh gọn'])
    expect(r.isRecipe).toBe(true)
  })

  it('reads on-platform ingredients with their barcode, and the fresh ones', () => {
    expect(r.onPlatform).toEqual([
      { productName: 'Nước tương đậu nành lên men tự nhiên', quantity: '1 thìa canh', barcode: '2000000000015', buy: 1 },
      { productName: 'Bột nêm nấm hương', quantity: '1/2 thìa cà phê', barcode: '2000000000060', buy: 1 },
    ])
    expect(r.fresh[0]).toBe('3 bìa đậu hũ trắng (khoảng 450 g)')
    expect(r.fresh).toHaveLength(4)
  })

  it('reads prep, steps, tips, result, storage, note and source', () => {
    expect(r.prep).toHaveLength(3)
    expect(r.steps.map((s) => s.title)).toEqual(['Chiên đậu hũ', 'Xào cà chua làm sốt', 'Nêm gia vị cho sốt', 'Rim đậu với sốt', 'Hoàn thành và trình bày'])
    expect(r.steps[0].detail).toMatch(/^Đặt chảo lên bếp/)
    expect(r.tips).toHaveLength(3)
    expect(r.result).toMatch(/^Đậu hũ vàng ruộm/)
    expect(r.storage).toMatch(/^Để nguội/)
    expect(r.note).toMatch(/có hành và tỏi/)
    expect(r.whyBeginner).toMatch(/^Không cần kỹ thuật khó/)
    expect(r.source).toEqual({ name: 'Điện Máy Xanh — Vào Bếp', url: expect.stringMatching(/^https:\/\/www\.dienmayxanh\.com\//) })
  })

  it('accepts Windows line endings', () => {
    expect(parseRecipe(post(fixture.replace(/\n/g, '\r\n')))).toEqual(r)
  })

  it('keeps a plain post (no recipe parts) as paragraphs', () => {
    const plain = parseRecipe(post('Đoạn một.\n\nĐoạn hai\nvẫn đoạn hai.', { category: 'GUIDE' }))
    expect(plain.isRecipe).toBe(false)
    expect(plain.paragraphs).toEqual(['Đoạn một.', 'Đoạn hai\nvẫn đoạn hai.'])
    expect(plain.onPlatform).toEqual([])
  })
})

describe('filterTags', () => {
  it('starts with "Tất cả", keeps the known order, then any other tag once', () => {
    const a = parseRecipe(post(fixture))
    const b = { ...a, tags: ['Món nước', 'Món mới'] }
    expect(filterTags([a, b])).toEqual(['Tất cả', 'Dễ cho người mới', 'Món nước', 'Món khô', 'Nhanh gọn', 'Món mới'])
  })
})
