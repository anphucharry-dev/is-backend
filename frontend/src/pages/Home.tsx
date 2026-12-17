import { ChevronRight, FileCheck2, SearchCheck, ShieldCheck } from 'lucide-react'
import { Link } from 'react-router-dom'
import { useCategories, useProducts, type SearchParams } from '../api/hooks'
import type { CatalogItem } from '../api/types'
import { CategoryMenu } from '../components/CategoryMenu'
import { FilterChips, useFilterChips } from '../components/FilterChips'
import { HeroBanner } from '../components/HeroBanner'
import { ProductCard } from '../components/ProductCard'
import { ProductSkeletons } from '../components/States'
import { useCatalogMenuActions } from '../lib/useCatalogMenuActions'

const MIN_ROW = 5 // a row of badges (best sellers, new) with fewer products than this is hidden, never padded

const COMMITMENTS = [
  {
    id: 'verified-sellers',
    title: 'Nhà bán đã kiểm duyệt',
    description: 'Hồ sơ pháp lý & giấy tờ ATTP được xác minh',
    icon: ShieldCheck,
    toneClass: 'commitment-icon--shield',
  },
  {
    id: 'transparent-ingredients',
    title: 'Minh bạch nguyên liệu',
    description: 'Bắt buộc khai báo rõ thành phần',
    icon: FileCheck2,
    toneClass: 'commitment-icon--leaf',
  },
  {
    id: 'quality-assurance',
    title: 'Đảm bảo chất lượng',
    description: 'Kiểm tra lô hàng, hạn dùng và ảnh nhãn bao bì',
    icon: SearchCheck,
    toneClass: 'commitment-icon--check',
  },
] as const

/** One row of products with a title and "Xem tất cả". `keep` narrows the page to products that earn the row. */
function Row({ id, title, to, query, keep, hideBelow = 1 }: { id: string; title: string; to: string; query: SearchParams; keep?: (item: CatalogItem) => boolean; hideBelow?: number }) {
  const products = useProducts(query)
  const items = (products.data?.items ?? []).filter(keep ?? (() => true))
  if (products.isSuccess && items.length < hideBelow) return null
  return (
    <section className="shelf" aria-labelledby={id}>
      <div className="shelf-head">
        <h2 id={id}>{title}</h2>
        <Link to={to} className="more">
          Xem tất cả <ChevronRight size={16} aria-hidden />
        </Link>
      </div>
      {products.isLoading && <ProductSkeletons count={5} row />}
      {products.isError && (
        <p className="row-error" role="alert">
          Không tải được mục này.{' '}
          <button type="button" className="linklike" onClick={() => products.refetch()}>
            Thử lại
          </button>
        </p>
      )}
      {products.data && (
        <div className="row">
          {items.map((p) => (
            <ProductCard key={p.product_id} item={p} />
          ))}
        </div>
      )}
    </section>
  )
}

function CommitmentsBar() {
  return (
    <section className="commitments bg-white" aria-label="Cam kết của Sàn Chay">
      {COMMITMENTS.map(({ id, title, description, icon: Icon, toneClass }) => (
        <div key={id} className="commitment-item">
          <span className={`commitment-icon ${toneClass}`} aria-hidden>
            <Icon size={24} strokeWidth={2} />
          </span>
          <div className="commitment-text">
            <b>{title}</b>
            <small>{description}</small>
          </div>
        </div>
      ))}
    </section>
  )
}

export function Home() {
  const categories = useCategories()
  const { chips, clearAll } = useFilterChips()
  const { handleSelectDiet, handleSelectCategory, handleSelectBestSeller } = useCatalogMenuActions()
  return (
    <div className="wrap">
      <section className="hero" aria-label="Danh mục và banner nổi bật">
        <div className="catside-wrap">
          <CategoryMenu
            onSelectDiet={handleSelectDiet}
            onSelectCategory={handleSelectCategory}
            onSelectBestSeller={handleSelectBestSeller}
          />
        </div>
        <div className="herocol">
          <div className="hero-showcase">
            <HeroBanner />
            <CommitmentsBar />
          </div>
        </div>
      </section>
      <FilterChips chips={chips} onClear={clearAll} />
      <Row id="best" title="Bán chạy" to="/tim-kiem?sap-xep=best_selling" query={{ sort: 'best_selling', page_size: 10 }} keep={(p) => p.sold_count > 0} hideBelow={MIN_ROW} />
      <Row id="new" title="Mới lên sàn" to="/tim-kiem" query={{ page_size: 10 }} hideBelow={MIN_ROW} />
      {categories.data?.map((c) => (
        <Row key={c.category_id} id={`cat-${c.category_id}`} title={c.category_name} to={`/tim-kiem?danh-muc=${c.category_id}`} query={{ category_id: c.category_id, page_size: 5 }} />
      ))}
    </div>
  )
}
