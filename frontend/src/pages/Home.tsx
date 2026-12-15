import { Camera, ChevronRight, CircleSlash, Leaf, Nut } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { useCategories, useProducts, type SearchParams } from '../api/hooks'
import type { CatalogItem } from '../api/types'
import { CategoryIcon } from '../components/CategoryIcon'
import { FilterChips, useFilterChips } from '../components/FilterChips'
import { useImageSearch } from '../components/ImageSearch'
import { ProductCard } from '../components/ProductCard'
import { ProductSkeletons } from '../components/States'

const MIN_ROW = 5 // a row of badges (best sellers, new) with fewer products than this is hidden, never padded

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

function CategoryLink({ id, name }: { id: number; name: string }) {
  const products = useProducts({ category_id: id, page_size: 5 }) // same request as the category row below, so one fetch
  return (
    <li>
      <Link to={`/tim-kiem?danh-muc=${id}`}>
        <CategoryIcon name={name} size={20} strokeWidth={1.75} />
        <span className="catname">{name}</span>
        {products.data && <span className="catcount">{products.data.total}</span>}
      </Link>
    </li>
  )
}

function Banner() {
  return (
    <section className="banner" aria-labelledby="banner-title">
      <img className="banner-photo" src="/img/banner.jpg" alt="" onError={(e) => (e.currentTarget.hidden = true)} />
      <div className="banner-text">
        <h1 id="banner-title">Biết rõ trong bao bì có gì</h1>
        <p>Mỗi sản phẩm khai rõ có, có thể chứa hay không có trứng, sữa, mật ong, hành, tỏi, hẹ, kiệu; nhân viên đối chiếu với ảnh nhãn trước khi bán.</p>
      </div>
      <svg className="banner-art" viewBox="0 0 220 160" aria-hidden>
        <path d="M30 140C30 70 80 24 190 20c0 74-44 126-154 126z" fill="#FFD23F" />
        <path d="M44 140C70 98 104 66 150 44" stroke="#0B6B3A" strokeWidth="5" strokeLinecap="round" fill="none" />
        <circle cx="178" cy="124" r="22" fill="none" stroke="#fff" strokeWidth="5" />
      </svg>
    </section>
  )
}

function QuickTile({ to, onClick, icon, title, hint }: { to?: string; onClick?: () => void; icon: ReactNode; title: string; hint: string }) {
  const body = (
    <>
      <span className="quick-icon">{icon}</span>
      <span>
        <b>{title}</b>
        <small>{hint}</small>
      </span>
    </>
  )
  return to ? (
    <Link to={to} className="quick-tile">
      {body}
    </Link>
  ) : (
    <button type="button" className="quick-tile" onClick={onClick}>
      {body}
    </button>
  )
}

export function Home() {
  const categories = useCategories()
  const openCamera = useImageSearch()
  const { chips, clearAll } = useFilterChips()
  return (
    <div className="wrap">
      <section className="hero" aria-label="Danh mục và lối tắt">
        <nav className="catside" aria-label="Danh mục sản phẩm">
          <h2>Danh mục</h2>
          <ul>{categories.data?.map((c) => <CategoryLink key={c.category_id} id={c.category_id} name={c.category_name} />)}</ul>
        </nav>
        <div className="herocol">
          <Banner />
          <div className="quick">
            <QuickTile to="/tim-kiem?che-do=VEGAN" icon={<Leaf size={22} aria-hidden />} title="Thuần chay (Vegan)" hint="Không nguyên liệu động vật" />
            <QuickTile to="/tim-kiem?tranh=Hành,Tỏi,Hẹ,Kiệu" icon={<CircleSlash size={22} aria-hidden />} title="Không hành, tỏi, hẹ, kiệu" hint="Chỉ sản phẩm khai rõ là không có" />
            <QuickTile to="/tim-kiem?tranh=Đậu phộng" icon={<Nut size={22} aria-hidden />} title="Không đậu phộng" hint="Chỉ sản phẩm khai rõ là không có" />
            <QuickTile onClick={openCamera} icon={<Camera size={22} aria-hidden />} title="Tìm bằng ảnh nhãn" hint="Chụp mã vạch hoặc chữ trên bao bì" />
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
