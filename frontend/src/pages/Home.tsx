import { ChevronRight } from 'lucide-react'
import { Link } from 'react-router-dom'
import { useCategories, useProducts } from '../api/hooks'
import { Carousel } from '../components/Carousel'
import { CategoryIcon } from '../components/CategoryIcon'
import { ProductCard } from '../components/ProductCard'
import { ErrorState, ProductSkeletons } from '../components/States'

function Shelf({ id, name }: { id: number; name: string }) {
  const products = useProducts({ category_id: id, page_size: 12 })
  if (products.isSuccess && products.data.items.length === 0) return null
  return (
    <section className="shelf" aria-labelledby={`shelf-${id}`}>
      <div className="shelf-head">
        <h2 id={`shelf-${id}`}>{name}</h2>
        <Link to={`/tim-kiem?danh-muc=${id}`} className="more">
          Xem tất cả <ChevronRight size={16} aria-hidden />
        </Link>
      </div>
      {products.isLoading && <ProductSkeletons count={6} row />}
      {products.isError && <ErrorState error={products.error} retry={() => products.refetch()} />}
      {products.data && (
        <div className="row">
          {products.data.items.map((p) => (
            <ProductCard key={p.product_id} item={p} />
          ))}
        </div>
      )}
    </section>
  )
}

export function Home() {
  const categories = useCategories()
  return (
    <div className="wrap">
      <Carousel />
      <section aria-label="Danh mục sản phẩm" className="tiles">
        {categories.data?.map((c) => (
          <Link key={c.category_id} to={`/tim-kiem?danh-muc=${c.category_id}`} className="tile-link">
            <span className="tile-icon">
              <CategoryIcon name={c.category_name} size={28} strokeWidth={1.75} />
            </span>
            <span>{c.category_name}</span>
          </Link>
        ))}
      </section>
      {categories.data?.map((c) => (
        <Shelf key={c.category_id} id={c.category_id} name={c.category_name} />
      ))}
    </div>
  )
}
