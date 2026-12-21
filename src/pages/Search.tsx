import { useEffect } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useAvoidIds, useCategories, useProducts } from '../api/hooks'
import { usePrefs } from '../auth/Prefs'
import { DietBar } from '../components/DietBar'
import { FilterChips, useFilterChips, type Chip } from '../components/FilterChips'
import { Pager } from '../components/Pager'
import { ProductCard } from '../components/ProductCard'
import { Empty, ErrorState, ProductSkeletons } from '../components/States'
import { CATEGORY_DISPLAY_MAP, getCategoryDisplayName } from '../constants/catalogMenu'
import { SORT_LABEL } from '../lib/format'

const PAGE_SIZE = 30

export function Search() {
  const [params, setParams] = useSearchParams()
  const q = params.get('q') ?? ''
  const category = params.get('danh-muc')
  const sort = params.get('sap-xep') ?? 'relevance'
  const page = Number(params.get('trang') ?? '1') || 1
  const { setDiet, setAvoid } = usePrefs()
  const categories = useCategories()
  const products = useProducts({ q, category_id: category ? Number(category) : undefined, sort, page, page_size: PAGE_SIZE })
  const matchedCategory = categories.data?.find((c) => String(c.category_id) === category)
  const categoryName = matchedCategory
    ? getCategoryDisplayName(matchedCategory.category_id, matchedCategory.category_name)
    : category
      ? CATEGORY_DISPLAY_MAP[Number(category)]?.label
      : undefined

  // Links from the home page carousel pick the dietary mode with ?che-do=
  const mode = params.get('che-do')
  useEffect(() => {
    if (mode === 'VEGAN' || mode === 'NON_VEGAN') {
      setDiet(mode)
      const next = new URLSearchParams(params)
      next.delete('che-do')
      setParams(next, { replace: true })
    }
  }, [mode, params, setDiet, setParams])

  // ...and so do ?tranh=Hành,Tỏi: ingredient names are matched to avoid items once they are loaded.
  const avoidNames = params.get('tranh')
  const avoidIds = useAvoidIds(avoidNames ? avoidNames.split(',') : [])
  useEffect(() => {
    if (avoidNames && avoidIds) {
      setAvoid(avoidIds)
      const next = new URLSearchParams(params)
      next.delete('tranh')
      setParams(next, { replace: true })
    }
  }, [avoidNames, avoidIds, params, setAvoid, setParams])

  function set(key: string, value: string | null) {
    const next = new URLSearchParams(params)
    if (value) next.set(key, value)
    else next.delete(key)
    if (key !== 'trang') next.delete('trang')
    setParams(next)
  }
  const extra: Chip[] = []
  if (q) extra.push({ key: 'q', label: `Từ khóa: ${q}`, remove: () => set('q', null) })
  if (categoryName) extra.push({ key: 'c', label: categoryName, remove: () => set('danh-muc', null) })
  const { chips, clearAll: clearPrefs } = useFilterChips(extra)
  function clearAll() {
    setParams(new URLSearchParams())
    clearPrefs()
  }

  return (
    <div className="wrap">
      <nav className="crumbs" aria-label="Đường dẫn">
        <Link to="/">Trang chủ</Link>
        <span aria-hidden>/</span>
        {categoryName ? (
          <>
            <Link to="/tim-kiem">Sản phẩm</Link>
            <span aria-hidden>/</span>
            <span aria-current="page">{categoryName}</span>
          </>
        ) : (
          <span aria-current="page">{q ? 'Kết quả tìm kiếm' : 'Tất cả sản phẩm'}</span>
        )}
      </nav>
      <div className="results-head">
        <div>
          <h1>{q ? `Kết quả cho "${q}"` : (categoryName ?? 'Tất cả sản phẩm')}</h1>
          {products.data && <p className="muted">{products.data.total} sản phẩm</p>}
        </div>
        <label className="sort">
          <span className="muted">Sắp xếp</span>
          <select value={sort} onChange={(e) => set('sap-xep', e.target.value === 'relevance' ? null : e.target.value)}>
            {SORT_LABEL(!!q).map((s) => (
              <option key={s.value} value={s.value}>
                {s.label}
              </option>
            ))}
          </select>
        </label>
      </div>
      <DietBar />
      <FilterChips chips={chips} onClear={clearAll} />
      {products.isLoading && <ProductSkeletons count={12} />}
      {products.isError && <ErrorState error={products.error} retry={() => products.refetch()} />}
      {products.data && products.data.items.length === 0 && (
        <Empty title="Không có sản phẩm phù hợp">
          <span className="muted">{chips.length > 0 ? 'Thử bỏ bớt bộ lọc hoặc đổi từ khóa.' : 'Chưa có sản phẩm nào được bán.'}</span>
          {chips.length > 0 && (
            <button type="button" className="btn btn-ghost" onClick={clearAll}>
              Xóa lọc
            </button>
          )}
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
    </div>
  )
}
