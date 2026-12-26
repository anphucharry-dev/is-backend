/**
 * Ảnh nhỏ tròn trước mỗi mục của menu "DANH MỤC SẢN PHẨM" (CategoryMenu).
 *
 * Khóa: id mục trong catalogMenu.ts (nhóm sản phẩm là "category-<id>").
 * - source 'demo-product': file = mã sản phẩm mẫu đã duyệt; ảnh là ảnh sản phẩm của nó (nguồn và giấy phép ở
 *   docs/demo-data/product_photos.json, trang /nguon-anh).
 * - source 'group-supplied': ảnh do nhóm tự cung cấp (làm bằng công cụ tạo ảnh AI, đã cắt bỏ dấu sparkle ở góc), không
 *   phải ảnh sản phẩm. Bản gốc ở thư mục branding-assets cạnh repo, không đưa vào repo.
 * Mỗi ảnh được cắt vuông ở giữa thành WebP 96x96 trong public/img/categories/<file>.webp.
 *
 * Đổi ảnh: sửa một dòng ở đây rồi chạy `python -m scripts.build_category_thumbs` ở thư mục gốc.
 * Bỏ một dòng thì mục đó hiện biểu tượng lá.
 */
export type ThumbnailSource = 'demo-product' | 'group-supplied'

export interface CategoryThumbnail {
  file: string
  source: ThumbnailSource
}

export const CATEGORY_THUMBNAILS: Record<string, CategoryThumbnail> = {
  vegan: { file: 'p09', source: 'demo-product' }, // Tương hột (Pexels)
  'vegan-all': { file: 'cat-tat-ca-thuan-chay', source: 'group-supplied' }, // mâm rau, đậu hũ, hạt
  'vegan-strict': { file: 'p22', source: 'demo-product' }, // Mộc nhĩ đen khô, không ngũ vị tân (Pexels)
  'vegan-regular': { file: 'p08', source: 'demo-product' }, // Chao đậu hũ, có ngũ vị tân (Pexels)
  lacto: { file: 'p32', source: 'demo-product' }, // Cà phê sữa hòa tan 3 trong 1: có sữa, không trứng (Pexels)
  ovo: { file: 'cat-ovo', source: 'group-supplied' }, // trứng luộc
  'ovo-lacto': { file: 'cat-ovo-lacto', source: 'group-supplied' }, // trứng và bình sữa
  'category-1': { file: 'p01', source: 'demo-product' }, // Nước tương đậu nành lên men tự nhiên (Pexels)
  'category-2': { file: 'p16', source: 'demo-product' }, // Miến đậu xanh (Pexels)
  'category-3': { file: 'p18', source: 'demo-product' }, // Nấm rơm đóng hộp (Pexels)
  'category-4': { file: 'p25', source: 'demo-product' }, // Hạt điều rang muối (Pexels)
  'category-5': { file: 'p28', source: 'demo-product' }, // Sữa đậu nành nguyên chất (Pexels)
  'category-6': { file: 'p34', source: 'demo-product' }, // Bánh quy yến mạch thuần chay (Pexels)
}

export function categoryMenuId(categoryId: number): string {
  return `category-${categoryId}`
}

/** Đường dẫn ảnh của một mục menu, hoặc null khi mục đó dùng biểu tượng lá. */
export function thumbnailFor(menuId: string): string | null {
  const thumb = CATEGORY_THUMBNAILS[menuId]
  return thumb ? `/img/categories/${thumb.file}.webp` : null
}
