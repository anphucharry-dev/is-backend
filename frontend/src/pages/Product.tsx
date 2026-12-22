import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { imageUrl } from '../api/client'
import { useProduct, useReviews } from '../api/hooks'
import type { AvoidStatus, CatalogDetail } from '../api/types'
import { AddControl } from '../components/AddControl'
import { Declaration } from '../components/ProductCard'
import { Stars } from '../components/Stars'
import { Empty, ErrorState, Loading } from '../components/States'
import { day, STATUS_LABEL, vnd, when } from '../lib/format'

const FACE: Record<string, string> = { FRONT: 'Mặt trước', INGREDIENTS: 'Thành phần', BARCODE: 'Mã vạch', OTHER: 'Ảnh sản phẩm' }
// Product photo first, then the front label, then the other labels (the server's order otherwise).
const RANK: Record<string, number> = { OTHER: 0, FRONT: 1 }

function Gallery({ product }: { product: CatalogDetail }) {
  const ordered = [...product.images].sort((a, b) => (RANK[a.face] ?? 2) - (RANK[b.face] ?? 2))
  const [current, setCurrent] = useState(0)
  if (ordered.length === 0)
    return (
      <div className="gallery">
        <div className="pimg large tile" style={{ background: '#DCEFD9' }}>
          <b>{product.category.category_name}</b>
          <span>{product.pack_size}</span>
        </div>
      </div>
    )
  const shown = ordered[Math.min(current, ordered.length - 1)]
  return (
    <div className="gallery">
      <img className="pimg large" src={imageUrl(shown.image_id)} alt={`${product.product_name}, ${FACE[shown.face] ?? shown.face}`} />
      {ordered.length > 1 && (
        <div className="thumbs">
          {ordered.map((img, i) => (
            <button key={img.image_id} type="button" className={i === current ? 'on' : ''} onClick={() => setCurrent(i)} aria-label={FACE[img.face] ?? img.face}>
              <img src={imageUrl(img.image_id)} alt="" />
              <span>{FACE[img.face] ?? img.face}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

function Buy({ product }: { product: CatalogDetail }) {
  if (product.available_quantity <= 0) return <p className="warn-box">Sản phẩm tạm hết hàng.</p>
  return (
    <div className="buy">
      <AddControl productId={product.product_id} max={product.available_quantity} label="Thêm vào giỏ" />
    </div>
  )
}

function Reviews({ id }: { id: number }) {
  const [page, setPage] = useState(1)
  const reviews = useReviews(id, page)
  if (reviews.isLoading) return <Loading />
  if (reviews.isError) return <ErrorState error={reviews.error} retry={() => reviews.refetch()} />
  const data = reviews.data!
  return (
    <>
      {data.count > 0 && (
        <p className="review-sum">
          <strong>{data.average === null ? '–' : data.average.toFixed(1)}</strong> <Stars value={data.average} /> <span className="muted">{data.count} đánh giá</span>
        </p>
      )}
      {data.items.length === 0 && <Empty title="Chưa có đánh giá">Đánh giá chỉ đến từ người đã nhận hàng.</Empty>}
      <ul className="reviews">
        {data.items.map((r) => (
          <li key={r.review_id}>
            <div>
              <strong>{r.reviewer}</strong> <Stars value={r.rating} />
            </div>
            {r.comment && <p>{r.comment}</p>}
            <time className="muted" dateTime={r.created_at}>
              {when(r.created_at)}
            </time>
          </li>
        ))}
      </ul>
      {data.count > data.page_size && (
        <div className="pager">
          <button type="button" className="btn btn-ghost" disabled={page <= 1} onClick={() => setPage(page - 1)}>
            Trước
          </button>
          <button type="button" className="btn btn-ghost" disabled={page * data.page_size >= data.count} onClick={() => setPage(page + 1)}>
            Sau
          </button>
        </div>
      )}
    </>
  )
}

export function ProductPage() {
  const id = Number(useParams().id)
  const product = useProduct(id)
  if (!Number.isFinite(id)) return <Empty title="Không tìm thấy sản phẩm" />
  if (product.isLoading) return <Loading />
  if (product.isError) {
    const gone = (product.error as { status?: number }).status === 404
    return gone ? (
      <Empty title="Sản phẩm không còn bán">
        <Link to="/tim-kiem">Xem sản phẩm khác</Link>
      </Empty>
    ) : (
      <ErrorState error={product.error} retry={() => product.refetch()} />
    )
  }
  const p = product.data!
  const statuses = [...p.avoid_statuses].sort((a, b) => Number(b.is_animal_product) - Number(a.is_animal_product) || a.item_name.localeCompare(b.item_name, 'vi'))
  return (
    <article className="detail wrap">
      <nav className="crumbs" aria-label="Đường dẫn">
        <Link to="/">Trang chủ</Link>
        <span aria-hidden>/</span>
        <Link to={`/tim-kiem?danh-muc=${p.category.category_id}`}>{p.category.category_name}</Link>
        <span aria-hidden>/</span>
        <span aria-current="page">{p.product_name}</span>
      </nav>
      <div className="detail-top">
        <Gallery product={p} />
        <div className="detail-info">
          <div className="badges">
            <Declaration item={p} />
          </div>
          <h1>{p.product_name}</h1>
          <p className="muted">{[p.brand, p.pack_size].filter(Boolean).join(' · ')}</p>
          <p className="detail-price">{vnd(p.current_price)}</p>
          <p>
            Bán bởi <strong>{p.shop.shop_name}</strong>
          </p>
          <Buy product={p} />
          <dl className="facts">
            <dt>Còn lại</dt>
            <dd>{p.available_quantity} sản phẩm</dd>
            {p.sold_count > 0 && (
              <>
                <dt>Đã bán</dt>
                <dd>{p.sold_count}</dd>
              </>
            )}
            <dt>Hạn dùng gần nhất</dt>
            <dd>{day(p.earliest_expiry_date)}</dd>
            <dt>Đánh giá</dt>
            <dd>
              <Stars value={p.review_average} /> <span className="muted">({p.review_count})</span>
            </dd>
          </dl>
        </div>
      </div>

      <section className="panel" aria-labelledby="decl">
        <h2 id="decl">Bảng khai báo nguyên liệu</h2>
        <p className="muted">Do cửa hàng khai và được kiểm duyệt đối chiếu với ảnh nhãn.</p>
        <div className="table-wrap">
          <table className="decl">
            <thead>
              <tr>
                <th scope="col">Nguyên liệu</th>
                <th scope="col">Khai báo</th>
              </tr>
            </thead>
            <tbody>
              {statuses.map((s) => (
                <tr key={s.avoid_item_id}>
                  <th scope="row">
                    {s.item_name} {s.is_animal_product && <span className="muted">(động vật)</span>}
                  </th>
                  <td>
                    <span className={`chip chip-${s.status.toLowerCase()}`}>{STATUS_LABEL[s.status as AvoidStatus] ?? s.status}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="panel" aria-labelledby="ing">
        <h2 id="ing">Thành phần và lưu ý</h2>
        <p>{p.ingredients_text}</p>
        {p.warnings_text && <p className="warn-box">{p.warnings_text}</p>}
        <dl className="facts wide">
          <dt>Bảo quản</dt>
          <dd>{p.storage_instructions}</dd>
          <dt>Nhà sản xuất</dt>
          <dd>{p.manufacturer}</dd>
          <dt>Xuất xứ</dt>
          <dd>{p.origin}</dd>
          {p.barcode && (
            <>
              <dt>Mã vạch</dt>
              <dd>{p.barcode}</dd>
            </>
          )}
        </dl>
      </section>

      {p.verified_documents.length > 0 && (
        <section className="panel" aria-labelledby="docs">
          <h2 id="docs">Giấy tờ đã được xác minh</h2>
          <ul className="docs">
            {p.verified_documents.map((d, i) => (
              <li key={i}>
                <strong>{d.type_name}</strong>
                <span className="muted">
                  {d.issuer}
                  {d.expiry_date ? ` · hết hạn ${day(d.expiry_date)}` : ''} · kiểm tra {when(d.checked_at)}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="panel" aria-labelledby="rev">
        <h2 id="rev">Đánh giá</h2>
        <Reviews id={p.product_id} />
      </section>
    </article>
  )
}
