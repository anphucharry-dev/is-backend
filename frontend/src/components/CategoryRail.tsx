import { NavLink, useSearchParams } from 'react-router-dom'
import { useCategories } from '../api/hooks'

export function CategoryRail() {
  const categories = useCategories()
  const [params] = useSearchParams()
  const current = params.get('danh-muc')
  return (
    <nav className="rail" aria-label="Danh mục">
      <h2 className="rail-title">Danh mục</h2>
      <div className="rail-list">
        <NavLink to="/tim-kiem" className={() => (!current ? 'on' : '')}>
          Tất cả sản phẩm
        </NavLink>
        {categories.data?.map((c) => (
          <NavLink key={c.category_id} to={`/tim-kiem?danh-muc=${c.category_id}`} className={() => (current === String(c.category_id) ? 'on' : '')}>
            {c.category_name}
          </NavLink>
        ))}
        {categories.isLoading && <span className="muted">Đang tải…</span>}
      </div>
    </nav>
  )
}
