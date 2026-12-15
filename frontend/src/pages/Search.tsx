import { X } from 'lucide-react'
import { useEffect } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useAvoidItems, useCategories, useProducts } from '../api/hooks'
import { usePrefs } from '../auth/Prefs'
import { Pager } from '../components/Pager'
import { ProductCard } from '../components/ProductCard'
import { Empty, ErrorState, ProductSkeletons } from '../components/States'
import { SORT_LABEL } from '../lib/format'

const PAGE_SIZE = 30

export function Search() {
  const [params, setParams] = useSearchParams()
  const q = params.get('q') ?? ''
  const category = params.get('danh-muc')
  const sort = params.get('sap-xep') ?? 'relevance'
  const page = Number(params.get('trang') ?? '1') || 1
  const { diet, setDiet, avoid, toggleAvoid, clearAvoid } = usePrefs()
  const categories = useCategories()
  const avoidItems = useAvoidItems()
  const products = useProducts({ q, category_id: category ? Number(category) : undefined, sort, page, page_size: PAGE_SIZE })
  const categoryName = categories.data?.find((c) => String(c.category_id) === category)?.category_name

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

  function set(key: string, value: string | null) {
    const next = new URLSearchParams(params)
    if (value) next.set(key, value)
    else next.delete(key)
    if (key !== 'trang') next.delete('trang')
    setParams(next)
  }
  function clearAll() {
    setParams(new URLSearchParams())
    setDiet('')
    clearAvoid()
  }

  const chips: { key: string; label: string; remove: () => void }[] = []
  if (q) chips.push({ key: 'q', label: `Từ khóa: ${q}`, remove: () => set('q', null) })
  if (categoryName) chips.push({ key: 'c', label: categoryName, remove: () => set('danh-muc', null) })
  if (diet) chips.push({ key: 'd', label: diet === 'VEGAN' ? 'Thuần chay' : 'Chay', remove: () => setDiet('') })
  for (const id of avoid) chips.push({ key: `a${id}`, label: `Không ${avoidItems.data?.find((i) => i.avoid_item_id === id)?.item_name.toLowerCase() ?? '…'}`, remove: () => toggleAvoid(id) })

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
      {chips.length > 0 && (
        <div className="active-chips" aria-label="Bộ lọc đang dùng">
          {chips.map((c) => (
            <button key={c.key} type="button" className="fchip" onClick={c.remove} aria-label={`Bỏ lọc ${c.label}`}>
              {c.label}
              <X size={14} aria-hidden />
            </button>
          ))}
          <button type="button" className="btn-link" onClick={clearAll}>
            Xóa lọc
          </button>
        </div>
      )}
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
