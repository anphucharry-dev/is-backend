import { useSearchParams } from 'react-router-dom'
import { useCategories, useProducts } from '../api/hooks'
import { usePrefs } from '../auth/Prefs'
import { Pager } from '../components/Pager'
import { ProductCard } from '../components/ProductCard'
import { Empty, ErrorState, ProductSkeletons } from '../components/States'

const SORTS = [
  { value: 'relevance', label: 'Phù hợp nhất' },
  { value: 'price_asc', label: 'Giá tăng dần' },
  { value: 'price_desc', label: 'Giá giảm dần' },
]
const PAGE_SIZE = 12

export function Search() {
  const [params, setParams] = useSearchParams()
  const q = params.get('q') ?? ''
  const category = params.get('danh-muc')
  const sort = params.get('sap-xep') ?? 'relevance'
  const page = Number(params.get('trang') ?? '1') || 1
  const { diet, avoid } = usePrefs()
  const categories = useCategories()
  const products = useProducts({ q, category_id: category ? Number(category) : undefined, sort, page, page_size: PAGE_SIZE })
  const categoryName = categories.data?.find((c) => String(c.category_id) === category)?.category_name

  function set(key: string, value: string | null) {
    const next = new URLSearchParams(params)
    if (value) next.set(key, value)
    else next.delete(key)
    if (key !== 'trang') next.delete('trang')
    setParams(next)
  }

  const filtered = diet !== '' || avoid.length > 0
  return (
    <>
      <div className="results-head">
        <div>
          <h1>{q ? `Kết quả cho “${q}”` : (categoryName ?? 'Tất cả sản phẩm')}</h1>
          {products.data && (
            <p className="muted">
              {products.data.total} sản phẩm{categoryName && q ? ` trong ${categoryName}` : ''}
              {diet === 'VEGAN' ? ' · Thuần chay' : diet === 'NON_VEGAN' ? ' · Chay' : ''}
              {avoid.length > 0 ? ` · tránh ${avoid.length} nguyên liệu` : ''}
            </p>
          )}
        </div>
        <label className="sort">
          <span className="muted">Sắp xếp</span>
          <select value={sort} onChange={(e) => set('sap-xep', e.target.value === 'relevance' ? null : e.target.value)}>
            {SORTS.map((s) => (
              <option key={s.value} value={s.value}>
                {s.label}
              </option>
            ))}
          </select>
        </label>
      </div>
      {products.isLoading && <ProductSkeletons count={PAGE_SIZE} />}
      {products.isError && <ErrorState error={products.error} retry={() => products.refetch()} />}
      {products.data && products.data.items.length === 0 && (
        <Empty title="Không có sản phẩm phù hợp">
          <span className="muted">{filtered ? 'Bộ lọc chế độ ăn đang loại bớt sản phẩm. Thử nới lỏng bộ lọc ở thanh trên.' : 'Thử từ khóa khác hoặc chọn danh mục khác.'}</span>
        </Empty>
      )}
      {products.data && products.data.items.length > 0 && (
        <div className="grid" style={{ opacity: products.isPlaceholderData ? 0.6 : 1 }}>
          {products.data.items.map((p) => (
            <ProductCard key={p.product_id} item={p} />
          ))}
        </div>
      )}
      {products.data && <Pager page={page} pageSize={PAGE_SIZE} total={products.data.total} onPage={(p) => set('trang', p > 1 ? String(p) : null)} />}
    </>
  )
}
