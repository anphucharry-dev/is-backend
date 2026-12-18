export type CatalogDietType = 'VEGAN' | 'LACTO' | 'OVO' | 'OVO_LACTO'

export interface DietSelection {
  dietType: CatalogDietType
  noFivePungent?: boolean
}

export interface DietSubMenuItem {
  id: string
  label: string
  description: string
  dietType: CatalogDietType
  noFivePungent?: boolean
}

export interface DietMenuItem {
  id: string
  label: string
  description: string
  dietType?: CatalogDietType
  noFivePungent?: boolean
  defaultOpen?: boolean
  children?: DietSubMenuItem[]
}

export interface CategoryDisplayInfo {
  id: number
  label: string
  description: string
}

/** Tầng 1: Lọc theo chế độ ăn chay. */
export const DIET_MENU_ITEMS: DietMenuItem[] = [
  {
    id: 'vegan',
    label: 'Thuần chay (Vegan)',
    description: 'Không nguyên liệu từ động vật',
    defaultOpen: true,
    children: [
      {
        id: 'vegan-all',
        label: 'Tất cả thuần chay',
        description: 'Toàn bộ sản phẩm thuần thực vật',
        dietType: 'VEGAN',
      },
      {
        id: 'vegan-strict',
        label: 'Chay trường (Không ngũ vị tân)',
        description: 'Không Hành, Tỏi, Hẹ, Kiệu',
        dietType: 'VEGAN',
        noFivePungent: true,
      },
      {
        id: 'vegan-regular',
        label: 'Thuần chay thông thường',
        description: 'Thuần thực vật, có thể gồm ngũ vị tân',
        dietType: 'VEGAN',
        noFivePungent: false,
      },
    ],
  },
  {
    id: 'lacto',
    label: 'Chay có sữa (Lacto)',
    description: 'Thuần thực vật kèm sữa & chế phẩm sữa',
    dietType: 'LACTO',
  },
  {
    id: 'ovo',
    label: 'Chay có trứng (Ovo)',
    description: 'Thuần thực vật kèm trứng',
    dietType: 'OVO',
  },
  {
    id: 'ovo-lacto',
    label: 'Chay có trứng & sữa (Ovo-Lacto)',
    description: 'Chay linh hoạt gồm trứng và sữa',
    dietType: 'OVO_LACTO',
  },
]

/** Tầng 2: Nhóm sản phẩm khớp nguyên categoryId 1..6 đã seed ở backend. */
export const CATEGORY_DISPLAY_MAP: Record<number, CategoryDisplayInfo> = {
  1: {
    id: 1,
    label: 'Nước chấm & Gia vị',
    description: 'Nước tương, hạt nêm nấm, sa tế, dầu thực vật',
  },
  2: {
    id: 2,
    label: 'Mì, cháo & Đồ ăn liền',
    description: 'Mì chay, cháo, miến, phở ăn liền',
  },
  3: {
    id: 3,
    label: 'Đồ hộp chay',
    description: 'Pate chay, thịt/cá chay đóng hộp, rau củ hộp',
  },
  4: {
    id: 4,
    label: 'Đồ khô & Đạm thực vật',
    description: 'Chả chay khô, sườn non chay, mì căn, tàu hũ ky, nấm khô',
  },
  5: {
    id: 5,
    label: 'Sữa hạt & Đồ uống',
    description: 'Sữa hạt, trà thảo mộc, cà phê, nước ép',
  },
  6: {
    id: 6,
    label: 'Bánh kẹo & Ăn vặt',
    description: 'Bánh quy chay, rong biển, hạt dinh dưỡng, trái cây sấy',
  },
}

export const CATEGORY_IDS = [1, 2, 3, 4, 5, 6] as const

export function getCategoryDisplayName(categoryId: number, fallbackName = ''): string {
  return CATEGORY_DISPLAY_MAP[categoryId]?.label ?? fallbackName
}

export const MENU_SHORTCUTS = {
  bestSeller: {
    label: 'Món bán chạy',
    description: 'Những sản phẩm được mua nhiều nhất',
  },
  allProducts: {
    label: 'Xem tất cả sản phẩm',
    description: 'Khám phá toàn bộ gian hàng chay',
  },
} as const
