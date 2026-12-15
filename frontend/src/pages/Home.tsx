import { Link } from 'react-router-dom'
import { useCategories, useProducts } from '../api/hooks'
import { ProductCard } from '../components/ProductCard'
import { Empty, ErrorState, ProductSkeletons } from '../components/States'

function Shelf({ id, name }: { id: number; name: string }) {
  const products = useProducts({ category_id: id, page_size: 4 })
  if (products.isSuccess && products.data.items.length === 0) return null
  return (
    <section className="shelf" aria-labelledby={`shelf-${id}`}>
      <div className="shelf-head">
        <h2 id={`shelf-${id}`}>{name}</h2>
        <Link to={`/tim-kiem?danh-muc=${id}`}>Xem tất cả</Link>
      </div>
      {products.isLoading && <ProductSkeletons count={4} />}
      {products.isError && <ErrorState error={products.error} retry={() => products.refetch()} />}
      {products.data && (
        <div className="grid">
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
  const latest = useProducts({ page_size: 8 })
  return (
    <>
      <section className="hero">
        <h1>Ăn chay dễ hơn khi nhãn được kiểm tra</h1>
        <p>Mỗi sản phẩm đều qua kiểm duyệt nhãn và giấy tờ. Chọn chế độ ăn ở thanh trên, bảng khai báo nguyên liệu nằm ngay trên trang sản phẩm.</p>
        <div className="hero-actions">
          <Link to="/tim-kiem" className="btn btn-accent">
            Xem tất cả sản phẩm
          </Link>
        </div>
      </section>
      <section className="shelf" aria-labelledby="newest">
        <div className="shelf-head">
          <h2 id="newest">Mới được duyệt</h2>
          <Link to="/tim-kiem">Xem tất cả</Link>
        </div>
        {latest.isLoading && <ProductSkeletons />}
        {latest.isError && <ErrorState error={latest.error} retry={() => latest.refetch()} />}
        {latest.data && latest.data.items.length === 0 && (
          <Empty title="Chưa có sản phẩm phù hợp">
            <span className="muted">Thử đổi chế độ ăn hoặc bỏ bớt nguyên liệu cần tránh.</span>
          </Empty>
        )}
        {latest.data && (
          <div className="grid">
            {latest.data.items.map((p) => (
              <ProductCard key={p.product_id} item={p} />
            ))}
          </div>
        )}
      </section>
      {categories.data?.map((c) => (
        <Shelf key={c.category_id} id={c.category_id} name={c.category_name} />
      ))}
    </>
  )
}
