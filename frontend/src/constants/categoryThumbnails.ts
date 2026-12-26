/**
 * Ảnh nhỏ tròn trước mỗi mục của menu "DANH MỤC SẢN PHẨM" (CategoryMenu).
 *
 * Khóa: id mục trong catalogMenu.ts (nhóm sản phẩm là "category-<id>").
 * Giá trị: mã sản phẩm mẫu đã duyệt; ảnh là ảnh sản phẩm của nó (nguồn và giấy phép ở docs/demo-data/product_photos.json,
 * trang /nguon-anh), cắt vuông ở giữa thành WebP 96x96 trong public/img/categories/.
 *
 * Đổi ảnh: sửa một dòng ở đây rồi chạy `python -m scripts.build_category_thumbs` ở thư mục gốc.
 * Bỏ một dòng thì mục đó hiện biểu tượng lá.
 */
export const CATEGORY_THUMBNAILS: Record<string, string> = {
  vegan: 'p09', // Tương hột (Pexels)
  'vegan-all': 'p04', // Tương ớt không ngũ vị tân (Pexels)
  'vegan-strict': 'p22', // Mộc nhĩ đen khô, không ngũ vị tân (Pexels)
  'vegan-regular': 'p08', // Chao đậu hũ, có ngũ vị tân (Pexels)
  lacto: 'p32', // Cà phê sữa hòa tan 3 trong 1: có sữa, không trứng (Pexels)
  // ovo: chưa có sản phẩm đã duyệt nào có trứng mà không có sữa, nên hiện biểu tượng lá
  'ovo-lacto': 'p33', // Bánh quy bơ sữa: có trứng và sữa (Pexels)
  'category-1': 'p01', // Nước tương đậu nành lên men tự nhiên (Pexels)
  'category-2': 'p16', // Miến đậu xanh (Pexels)
  'category-3': 'p18', // Nấm rơm đóng hộp (Pexels)
  'category-4': 'p25', // Hạt điều rang muối (Pexels)
  'category-5': 'p28', // Sữa đậu nành nguyên chất (Pexels)
  'category-6': 'p34', // Bánh quy yến mạch thuần chay (Pexels)
}

export function categoryMenuId(categoryId: number): string {
  return `category-${categoryId}`
}

/** Đường dẫn ảnh của một mục menu, hoặc null khi mục đó dùng biểu tượng lá. */
export function thumbnailFor(menuId: string): string | null {
  const key = CATEGORY_THUMBNAILS[menuId]
  return key ? `/img/categories/${key}.webp` : null
}
