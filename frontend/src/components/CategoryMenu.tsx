import { ChevronDown, ChevronRight, Flame, Leaf, Menu, X } from 'lucide-react'
import { useState } from 'react'
import {
  CATEGORY_DISPLAY_MAP,
  CATEGORY_IDS,
  DIET_MENU_ITEMS,
  MENU_SHORTCUTS,
  type DietSelection,
} from '../constants/catalogMenu'
import { categoryMenuId, thumbnailFor } from '../constants/categoryThumbnails'
import './CategoryMenu.css'

export interface CategoryMenuProps {
  /** Số lượng sản phẩm theo từng categoryId (tùy chọn, giữ tương thích interface). */
  productCounts?: Record<number, number>
  /** Callback khi người dùng chọn một chế độ ăn ở Tầng 1. */
  onSelectDiet: (selection: DietSelection) => void
  /** Callback khi người dùng chọn một nhóm sản phẩm (1..6) hoặc null để xem tất cả. */
  onSelectCategory: (categoryId: number | null) => void
  /** Callback khi người dùng chọn lối tắt "Món bán chạy". */
  onSelectBestSeller: () => void
  /** Nếu truyền vào, hiển thị nút X ở góc phải header (dùng cho Drawer/Modal). */
  onClose?: () => void
  className?: string
}

/** Round picture before an entry; decorative (the label names the entry). A missing or broken picture shows a leaf. */
function MenuThumb({ menuId, small = false }: { menuId: string; small?: boolean }) {
  const src = thumbnailFor(menuId)
  const [broken, setBroken] = useState(false)

  return (
    <span className={`catmenu-thumb ${small ? 'catmenu-thumb--small' : ''}`.trim()} aria-hidden>
      {src && !broken ? (
        <img src={src} alt="" width={96} height={96} loading="lazy" decoding="async" onError={() => setBroken(true)} />
      ) : (
        <Leaf size={small ? 18 : 20} strokeWidth={1.75} />
      )}
    </span>
  )
}

export function CategoryMenu({
  onSelectDiet,
  onSelectCategory,
  onSelectBestSeller,
  onClose,
  className = '',
}: CategoryMenuProps) {
  const [openGroups, setOpenGroups] = useState<Record<string, boolean>>(() =>
    Object.fromEntries(
      DIET_MENU_ITEMS.filter((item) => item.children).map((item) => [item.id, item.defaultOpen ?? true]),
    ),
  )

  const toggleGroup = (id: string) => {
    setOpenGroups((prev) => ({ ...prev, [id]: !prev[id] }))
  }

  return (
    <nav
      aria-label="Danh mục sản phẩm"
      className={`catmenu bg-white border border-gray-200 rounded-lg overflow-hidden flex flex-col ${onClose ? 'catmenu--drawer' : ''} ${className}`.trim()}
    >
      <div className="catmenu-header bg-[#008837] text-white px-4 py-3 flex items-center justify-between">
        <h2 className="catmenu-header-title font-semibold text-sm uppercase tracking-wide flex items-center gap-2.5">
          <Menu size={20} strokeWidth={2} aria-hidden />
          <span>DANH MỤC SẢN PHẨM</span>
        </h2>
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            aria-label="Đóng menu danh mục"
            className="catmenu-close text-white hover:bg-white/20 rounded-lg p-1.5"
          >
            <X size={20} aria-hidden />
          </button>
        )}
      </div>

      <div className="catmenu-body">
        {/* Tầng 1: Theo chế độ ăn */}
        <section className="catmenu-section" aria-labelledby="catmenu-diet-heading">
          <h3
            id="catmenu-diet-heading"
            className="catmenu-section-title bg-[#d3f2df] text-[#006428] text-sm font-extrabold uppercase tracking-wide px-4 py-2.5"
          >
            THEO CHẾ ĐỘ ĂN
          </h3>
          <ul className="catmenu-list">
            {DIET_MENU_ITEMS.map((item) => {
              const hasChildren = !!item.children?.length
              const isOpen = !!openGroups[item.id]

              if (hasChildren && item.children) {
                return (
                  <li key={item.id} className="catmenu-item">
                    <button
                      type="button"
                      aria-expanded={isOpen}
                      onClick={() => toggleGroup(item.id)}
                      className="catmenu-row hover:bg-green-50 w-full flex items-center justify-between text-left"
                    >
                      <span className="catmenu-row-lead">
                        <MenuThumb menuId={item.id} />
                        <span className="catmenu-row-title font-semibold uppercase text-gray-800">{item.label}</span>
                      </span>
                      <ChevronDown
                        size={16}
                        aria-hidden
                        className={`catmenu-chevron ${isOpen ? 'catmenu-chevron--open rotate-180' : ''}`}
                      />
                    </button>

                    {isOpen && (
                      <ul className="catmenu-sublist">
                        {item.children.map((sub) => (
                          <li key={sub.id} className="catmenu-subitem">
                            <button
                              type="button"
                              onClick={() =>
                                onSelectDiet({
                                  dietType: sub.dietType,
                                  ...(sub.noFivePungent !== undefined ? { noFivePungent: sub.noFivePungent } : {}),
                                })
                              }
                              className="catmenu-subrow hover:bg-green-50 w-full flex items-center justify-between text-left"
                            >
                              <span className="catmenu-row-lead">
                                <MenuThumb menuId={sub.id} small />
                                <span className="catmenu-row-text">
                                  <span className="catmenu-row-title font-semibold uppercase text-gray-700">{sub.label}</span>
                                  {sub.noFivePungent !== undefined && (
                                    <span className="catmenu-row-desc text-xs text-gray-500">{sub.description}</span>
                                  )}
                                </span>
                              </span>
                              <ChevronRight size={15} aria-hidden className="catmenu-chevron text-gray-400" />
                            </button>
                          </li>
                        ))}
                      </ul>
                    )}
                  </li>
                )
              }

              return (
                <li key={item.id} className="catmenu-item">
                  <button
                    type="button"
                    onClick={() => {
                      if (item.dietType) {
                        onSelectDiet({ dietType: item.dietType })
                      }
                    }}
                    className="catmenu-row hover:bg-green-50 w-full flex items-center justify-between text-left"
                  >
                    <span className="catmenu-row-lead">
                      <MenuThumb menuId={item.id} />
                      <span className="catmenu-row-title font-semibold uppercase text-gray-800">{item.label}</span>
                    </span>
                    <ChevronRight size={16} aria-hidden className="catmenu-chevron text-gray-400" />
                  </button>
                </li>
              )
            })}
          </ul>
        </section>

        {/* Tầng 2: Nhóm sản phẩm (categoryId 1..6) */}
        <section className="catmenu-section" aria-labelledby="catmenu-category-heading">
          <h3
            id="catmenu-category-heading"
            className="catmenu-section-title bg-[#d3f2df] text-[#006428] text-sm font-extrabold uppercase tracking-wide px-4 py-2.5"
          >
            NHÓM SẢN PHẨM
          </h3>
          <ul className="catmenu-list">
            {CATEGORY_IDS.map((categoryId) => {
              const cat = CATEGORY_DISPLAY_MAP[categoryId]

              return (
                <li key={cat.id} className="catmenu-item">
                  <button
                    type="button"
                    onClick={() => onSelectCategory(cat.id)}
                    title={cat.description}
                    className="catmenu-row hover:bg-green-50 w-full flex items-center justify-between text-left"
                  >
                    <span className="catmenu-row-lead">
                      <MenuThumb menuId={categoryMenuId(cat.id)} />
                      <span className="catmenu-row-title font-semibold uppercase text-gray-800">{cat.label}</span>
                    </span>
                    <ChevronRight size={16} aria-hidden className="catmenu-chevron text-gray-400" />
                  </button>
                </li>
              )
            })}
          </ul>
        </section>

        {/* Lối tắt cuối menu */}
        <section className="catmenu-section catmenu-shortcuts" aria-label="Lối tắt sản phẩm">
          <ul className="catmenu-list">
            <li className="catmenu-item">
              <button
                type="button"
                onClick={onSelectBestSeller}
                className="catmenu-row hover:bg-green-50 w-full flex items-center justify-between text-left"
              >
                <span className="catmenu-row-title-line">
                  <Flame size={16} aria-hidden color="#e11d48" />
                  <span className="catmenu-row-title font-semibold uppercase text-gray-800">{MENU_SHORTCUTS.bestSeller.label}</span>
                </span>
                <ChevronRight size={16} aria-hidden className="catmenu-chevron text-gray-400" />
              </button>
            </li>
            <li className="catmenu-item">
              <button
                type="button"
                onClick={() => onSelectCategory(null)}
                className="catmenu-row hover:bg-green-50 w-full flex items-center justify-between text-left"
              >
                <span className="catmenu-row-title font-semibold uppercase text-gray-800">{MENU_SHORTCUTS.allProducts.label}</span>
                <ChevronRight size={16} aria-hidden className="catmenu-chevron text-gray-400" />
              </button>
            </li>
          </ul>
        </section>
      </div>
    </nav>
  )
}
